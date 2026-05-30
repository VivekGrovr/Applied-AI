import argparse
import json
import random
import time
import pandas as pd
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

def human_scroll(page, duration=20):
    end_time = time.time() + duration
    while time.time() < end_time:
        height = page.evaluate('document.body.scrollHeight')
        current = page.evaluate('window.scrollY')
        delta = random.randint(300, 700)
        target = min(current + delta, height - 1)
        page.evaluate('window.scrollTo(0, %s)' % target)
        time.sleep(random.uniform(0.6, 1.4))
        if random.random() < 0.2:
            small_back = random.randint(-120, -40)
            page.evaluate('window.scrollBy(0, %s)' % small_back)
            time.sleep(random.uniform(0.3, 0.7))
    page.evaluate('window.scrollTo(0, 0)')
    time.sleep(random.uniform(0.4, 0.8))
    page.evaluate('window.scrollTo(0, document.body.scrollHeight)')
    time.sleep(random.uniform(0.8, 1.5))


def fetch_page_content(url):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False, slow_mo=50)
        context = browser.new_context(
            user_agent=(
                'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
                'AppleWebKit/537.36 (KHTML, like Gecko) '
                'Chrome/114.0.0.0 Safari/537.36'
            ),
            viewport={'width': 1280, 'height': 800},
            locale='en-US',
            java_script_enabled=True,
            ignore_https_errors=True,
        )
        page = context.new_page()
        page.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => false});"
        )
        page.goto(url, wait_until='networkidle', timeout=60000)
        time.sleep(random.uniform(2.0, 4.0))
        human_scroll(page, duration=18)
        time.sleep(random.uniform(2.0, 3.0))
        content = page.content()
        browser.close()
    return content


def parse_reviews(html):
    soup = BeautifulSoup(html, 'html.parser')
    restaurant_name = ''
    total_reviews = ''
    review_data = []
    for script in soup.find_all('script', type='application/ld+json'):
        try:
            data = json.loads(script.string)
        except Exception:
            continue
        if isinstance(data, dict) and data.get('@type') == 'Restaurant':
            restaurant_name = data.get('name', '')
            aggregate = data.get('aggregateRating', {})
            total_reviews = aggregate.get('reviewCount', '')
            reviews = data.get('review', [])
            if isinstance(reviews, dict):
                reviews = [reviews]
            for review in reviews:
                author = review.get('author', {})
                reviewer = author.get('name', '') if isinstance(author, dict) else ''
                review_rating = review.get('reviewRating', {})
                rating = review_rating.get('ratingValue', '') if isinstance(review_rating, dict) else ''
                review_text = review.get('reviewBody', '')
                review_data.append({
                    'Restaurant_Name': restaurant_name,
                    'Total_Reviews': total_reviews,
                    'Reviewer': reviewer.strip(),
                    'Rating': rating,
                    'Review_Text': review_text.replace('', ' ').strip(),
                })
    return restaurant_name, review_data


def main():
    parser = argparse.ArgumentParser(description='Scrape Yelp Reviews with human-like scrolling')
    parser.add_argument(
        'url',
        nargs='?',
        default='https://www.yelp.ca/biz/pai-northern-thai-kitchen-toronto-5?osq=Restaurants',
        help='URL of the Yelp restaurant page',
    )
    args = parser.parse_args()
    html = fetch_page_content(args.url)
    restaurant_name, review_data = parse_reviews(html)
    if review_data:
        df = pd.DataFrame(review_data)
        df.to_csv('pai_northern_thai_reviews.csv', index=False, encoding='utf-8')
        print('CSV file created successfully.')
        print(f'Restaurant: {restaurant_name}')
        print(f'Reviews extracted: {len(df)}')
        print('Output file: pai_northern_thai_reviews.csv')
    else:
        print('No reviews found. The page may still be blocked or the content structure changed.')


if __name__ == '__main__':
    main()
