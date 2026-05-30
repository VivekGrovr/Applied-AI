!pip install requests beautifulsoup4 selenium bs4 selenium webdriver-manager

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import time
import csv

URL = "https://www.yelp.ca/biz/pai-northern-thai-kitchen-toronto-5?osq=Restaurants"

def scrape_yelp_selenium():
    options = Options()
    options.add_argument("--start-maximized")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option('useAutomationExtension', False)
    
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
    
    try:
        print("Opening Yelp page...")
        driver.get(URL)
        wait = WebDriverWait(driver, 15)
        time.sleep(6)
        
        # Close popups
        print("Handling popups...")
        try:
            close_btns = driver.find_elements(By.CSS_SELECTOR, "button[aria-label*='Close'], button[class*='close'], .modal-close")
            for btn in close_btns:
                if btn.is_displayed():
                    btn.click()
                    time.sleep(2)
        except:
            pass
        
        # Restaurant Name
        try:
            name = wait.until(EC.presence_of_element_located((By.TAG_NAME, "h1"))).text.strip()
        except:
            name = "Not found"
        
        # Total Reviews
        total_reviews = "Not found"
        try:
            review_elements = driver.find_elements(By.XPATH, 
                "//a[contains(@href, '#reviews')] | //span[contains(text(), 'review') and contains(text(), '(')]")
            for elem in review_elements:
                text = elem.text.strip()
                if any(char.isdigit() for char in text):
                    total_reviews = text
                    break
        except:
            pass
        
        print("Restaurant:", name)
        print("Total Reviews:", total_reviews)
        
        # Scroll to load reviews
        print("\nScrolling to load reviews...")
        for _ in range(12):
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(3)
        
        # Extract reviews
        review_cards = driver.find_elements(By.CSS_SELECTOR, 
            'li[class*="y-css"], div[class*="review"], article')
        
        print("Found", len(review_cards), "potential review elements.")
        
        reviews = []
        for card in review_cards[:30]:
            try:
                # Reviewer Name
                reviewer = "Anonymous"
                reviewer_selectors = [
                    'div[class*="user-passport-info"] span',
                    'a[href*="/user_details"]',
                    'span[class*="username"]',
                    'div[class*="user"] strong',
                    'div[class*="fs-block"]'
                ]
                
                for sel in reviewer_selectors:
                    elems = card.find_elements(By.CSS_SELECTOR, sel)
                    if elems:
                        text = elems[0].text.strip()
                        if text and len(text) > 1:
                            reviewer = text
                            break
                
                if reviewer == "Anonymous":
                    all_spans = card.find_elements(By.TAG_NAME, "span")
                    for span in all_spans[:6]:
                        text = span.text.strip()
                        if text and len(text) > 2 and not any(word in text.lower() for word in ["star", "review", "ago"]):
                            reviewer = text
                            break
                
                # Rating
                rating = "Not found"
                rating_elems = card.find_elements(By.CSS_SELECTOR, 'div[role="img"], span[aria-label*="star"]')
                if rating_elems:
                    rating = rating_elems[0].get_attribute("aria-label")
                
                # Click Read more
                try:
                    read_more = card.find_element(By.XPATH, ".//button[contains(text(), 'Read more')]")
                    driver.execute_script("arguments[0].click();", read_more)
                    time.sleep(0.8)
                except:
                    pass
                
                # Review Text
                text_elems = card.find_elements(By.CSS_SELECTOR, 'p[lang], p[class*="comment"], span[class*="comment"]')
                review_text = text_elems[0].text.strip() if text_elems else ""
                
                if review_text and len(review_text) > 40:
                    reviews.append({
                        "reviewer": reviewer,
                        "rating": rating,
                        "review_text": review_text
                    })
            except:
                continue
        
        print("Successfully extracted", len(reviews), "reviews.")
        
        # Save to CSV
        csv_filename = "pai_yelp_reviews.csv"
        with open(csv_filename, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            
            writer.writerow(["Restaurant Name", name])
            writer.writerow(["Total Reviews", total_reviews])
            writer.writerow([])  
            writer.writerow(["Reviewer", "Rating", "Review Text"])
            
            for review in reviews:
                writer.writerow([review["reviewer"], review["rating"], review["review_text"]])
        
        print("\nData saved to", csv_filename)
        
    except Exception as e:
        print("Error:", str(e))
    finally:
        input("\nPress Enter to close browser...")
        driver.quit()

if __name__ == "__main__":
    scrape_yelp_selenium()
