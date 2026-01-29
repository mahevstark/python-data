import requests
from bs4 import BeautifulSoup
import json
import os
import re
from urllib.parse import urljoin, urlparse
from datetime import datetime

# ============================================
# YAHAN APNA WEBSITE URL DAALEN
# ============================================
WEBSITE_URL = ""  # Example: "https://example.com"

def extract_price(text):
    """
    Text se price extract karta hai (Rs, $, etc.)
    """
    # Price patterns: Rs 394, $10.99, 394, etc.
    price_patterns = [
        r'Rs\s*\.?\s*(\d+(?:[.,]\d+)?)',
        r'\$\s*(\d+(?:[.,]\d+)?)',
        r'(\d+(?:[.,]\d+)?)\s*Rs',
        r'PKR\s*(\d+(?:[.,]\d+)?)',
    ]
    
    for pattern in price_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1).replace(',', '')
    return None

def scrape_products(soup, url):
    """
    E-commerce website se products extract karta hai - jalalsons.com.pk ke liye optimized
    """
    products = []
    products_dict = {}  # Product URL se map karega (duplicates avoid karne ke liye)
    
    # Method 1: Product links se start karte hain (most reliable for jalalsons)
    product_links = soup.find_all('a', href=re.compile(r'/product/'))
    
    print(f"Found {len(product_links)} product links")
    
    for link in product_links:
        product_url = urljoin(url, link.get('href', ''))
        if '/product/' not in product_url:
            continue
        
        # Skip duplicates
        if product_url in products_dict:
            continue
            
        # Product name link text se
        product_name = link.get_text(strip=True)
        
        # Agar name nahi mila, to parent container se try karte hain
        if not product_name or product_name in ['ORDER NOW', '']:
            parent = link.find_parent(['div', 'article', 'li', 'section'])
            if parent:
                # Try to find name in nearby elements
                for tag in ['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'span', 'div']:
                    name_elem = parent.find(tag, class_=lambda x: x and ('name' in x.lower() or 'title' in x.lower()) if x else False)
                    if name_elem:
                        product_name = name_elem.get_text(strip=True)
                        if product_name:
                            break
                
                # Agar abhi bhi nahi mila, to parent ka text lete hain
                if not product_name:
                    all_text = parent.get_text(strip=True)
                    # First meaningful line lete hain
                    lines = [line.strip() for line in all_text.split('\n') if line.strip() and 'ORDER NOW' not in line.upper()]
                    if lines:
                        product_name = lines[0]
        
        if not product_name or product_name in ['ORDER NOW', '']:
            continue
        
        # Product container find karte hain
        container = link.find_parent(['div', 'article', 'li', 'section'])
        if not container:
            container = link.parent
        
        product = {
            'name': product_name,
            'price': '',
            'price_value': None,
            'image_url': '',
            'product_url': product_url,
            'description': ''
        }
        
        # Price extract karte hain - container mein search karte hain
        if container:
            # Price ke liye multiple patterns try karte hain
            price_elements = container.find_all(['span', 'div', 'p', 'strong', 'b', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'])
            for price_elem in price_elements:
                price_text = price_elem.get_text(strip=True)
                # Check if it looks like a price (Rs followed by numbers)
                if re.search(r'Rs\s*[\d,]+', price_text, re.IGNORECASE):
                    product['price'] = price_text.strip()
                    price_value = extract_price(price_text)
                    if price_value:
                        try:
                            product['price_value'] = float(price_value)
                        except:
                            pass
                    break
            
            # Image extract karte hain - container mein ya link ke andar
            img = container.find('img')
            if not img:
                # Link ke andar image check karte hain
                img = link.find('img')
            
            if img:
                img_src = img.get('src') or img.get('data-src') or img.get('data-lazy-src') or img.get('data-original')
                if img_src:
                    product['image_url'] = urljoin(url, img_src)
                product['image_alt'] = img.get('alt', '')
        
        # Product ko store karte hain
        products_dict[product_url] = product
    
    # Method 2: Agar products nahi mile, to images se try karte hain
    if not products_dict:
        print("Trying alternative method: extracting from images...")
        all_images = soup.find_all('img', alt=True)
        
        for img in all_images:
            img_alt = img.get('alt', '').strip()
            if not img_alt or len(img_alt) < 5:
                continue
            
            # Skip logos, icons, etc.
            if any(skip in img_alt.lower() for skip in ['logo', 'icon', 'banner', 'header', 'footer', 'cart', 'menu']):
                continue
            
            container = img.find_parent(['div', 'article', 'li', 'section', 'a'])
            if not container:
                container = img.parent
            
            if container:
                product_name = img_alt
                
                # Product link find karte hain
                product_url = ''
                link = container.find('a', href=re.compile(r'/product/'))
                if link:
                    product_url = urljoin(url, link.get('href', ''))
                
                # Price find karte hain
                price = ''
                price_value = None
                price_elements = container.find_all(['span', 'div', 'p', 'strong', 'b'])
                for price_elem in price_elements:
                    price_text = price_elem.get_text(strip=True)
                    if re.search(r'Rs\s*[\d,]+', price_text, re.IGNORECASE):
                        price = price_text.strip()
                        price_value = extract_price(price_text)
                        if price_value:
                            try:
                                price_value = float(price_value)
                            except:
                                pass
                        break
                
                # Image URL
                img_src = img.get('src') or img.get('data-src') or img.get('data-lazy-src') or img.get('data-original')
                image_url = urljoin(url, img_src) if img_src else ''
                
                # Only add if we have name and (price or image)
                if product_name and (price or image_url):
                    if product_url:
                        if product_url not in products_dict:
                            products_dict[product_url] = {
                                'name': product_name,
                                'price': price,
                                'price_value': price_value,
                                'image_url': image_url,
                                'product_url': product_url,
                                'description': ''
                            }
                    else:
                        # Unique key banate hain
                        unique_key = f"img_{len(products_dict)}"
                        products_dict[unique_key] = {
                            'name': product_name,
                            'price': price,
                            'price_value': price_value,
                            'image_url': image_url,
                            'product_url': '',
                            'description': ''
                        }
    
    # Convert dict to list with IDs
    products = []
    for idx, (key, product) in enumerate(products_dict.items(), 1):
        product['product_id'] = idx
        products.append(product)
    
    print(f"Total {len(products)} unique products extracted")
    return products

def scrape_website(url):
    """
    E-commerce website se product data scrape karta hai aur JSON format mein return karta hai
    """
    try:
        # Headers add karte hain taake website hamen bot na samjhe
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        
        # Website se data fetch karte hain
        print(f"Website se data fetch kar raha hoon: {url}")
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()  # Error check
        
        # HTML parse karte hain
        soup = BeautifulSoup(response.content, 'html.parser')
        
        # Products extract karte hain
        products = scrape_products(soup, url)
        
        # Data structure
        scraped_data = {
            'url': url,
            'scraped_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'website_title': soup.title.string if soup.title else 'N/A',
            'total_products': len(products),
            'products': products
        }
        
        print(f"Total {len(products)} products successfully extract kiye gaye!")
        return scraped_data
        
    except requests.exceptions.RequestException as e:
        print(f"Error: Website se data fetch nahi kar paya - {str(e)}")
        return None
    except Exception as e:
        print(f"Error: {str(e)}")
        import traceback
        traceback.print_exc()
        return None

def save_to_json(data, filename=None):
    """
    Data ko JSON file mein save karta hai
    """
    if data is None:
        print("Koi data save nahi kiya ja sakta!")
        return
    
    # Default filename generate karte hain agar provide nahi kiya gaya
    if filename is None:
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        parsed_url = urlparse(data['url'])
        domain = parsed_url.netloc.replace('.', '_')
        filename = f"scraped_data_{domain}_{timestamp}.json"
    
    # JSON file mein save karte hain
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
        print(f"Data successfully JSON file mein save ho gaya: {filename}")
    except Exception as e:
        print(f"Error: File save nahi kar paya - {str(e)}")

def main():
    """
    Main function - URL code se ya user input se leta hai aur scraping karta hai
    """
    print("=" * 60)
    print("Website Data Scraper")
    print("=" * 60)
    print()
    
    # Pehle code mein define kiye gaye URL ko check karte hain
    url = WEBSITE_URL.strip()
    
    # Agar code mein URL nahi diya gaya to user se input lete hain
    if not url:
        url = input("Website ka URL enter karein: ").strip()
        if not url:
            print("Error: URL enter karein!")
            return
    
    # URL validation
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
        print(f"URL ko automatically fix kiya: {url}")
    
    # Website scrape karte hain
    data = scrape_website(url)
    
    # JSON mein save karte hain
    if data:
        save_to_json(data)
        print()
        print()
        print("=" * 60)
        print("Summary:")
        print(f"Website: {data['website_title']}")
        print(f"Total Products Found: {data['total_products']}")
        if data['total_products'] > 0:
            print("\nFirst few products:")
            for i, product in enumerate(data['products'][:5], 1):
                print(f"  {i}. {product.get('name', 'N/A')} - {product.get('price', 'N/A')}")
        print("=" * 60)

if __name__ == "__main__":
    main()
