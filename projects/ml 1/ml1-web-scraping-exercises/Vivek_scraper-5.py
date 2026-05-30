import argparse
import csv
import json
from typing import Dict, List, Tuple
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

DEFAULT_URL = "https://www.yelp.ca/biz/pai-northern-thai-kitchen-toronto-5?osq=Restaurants"
OUT_FILE = "pai_northern_thai_reviews.csv"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Connection": "keep-alive",
}


def bootstrap_session(url: str, cookie_header: str = "") -> Tuple[requests.Session, str]:
    session = requests.Session()
    session.headers.update(HEADERS)
    if cookie_header:
        session.headers["Cookie"] = cookie_header
    root = urlsplit(url)
    origin = f"{root.scheme}://{root.netloc}"
    session.headers["Referer"] = origin
    resp = session.get(url, timeout=30)
    if resp.status_code == 403:
        raise requests.HTTPError(
            "403 from Yelp (DataDome). Pass a browser cookie with --cookie after "
            "opening the page manually in your browser.",
            response=resp,
        )
    resp.raise_for_status()
    return session, resp.text


def parse_jsonld(html: str) -> Tuple[str, str, List[Dict[str, str]]]:
    soup = BeautifulSoup(html, "html.parser")
    for script in soup.find_all("script", type="application/ld+json"):
        if not script.string:
            continue
        try:
            data = json.loads(script.string)
        except Exception:
            continue
        if isinstance(data, dict) and data.get("@type") == "Restaurant":
            restaurant_name = data.get("name", "")
            total_reviews = str(data.get("aggregateRating", {}).get("reviewCount", ""))
            raw_reviews = data.get("review", [])
            if isinstance(raw_reviews, dict):
                raw_reviews = [raw_reviews]
            rows: List[Dict[str, str]] = []
            for review in raw_reviews:
                author = review.get("author", {})
                review_rating = review.get("reviewRating", {})
                rows.append(
                    {
                        "Restaurant_Name": restaurant_name,
                        "Total_Reviews": total_reviews,
                        "Reviewer": author.get("name", "").strip()
                        if isinstance(author, dict)
                        else "",
                        "Rating": str(review_rating.get("ratingValue", ""))
                        if isinstance(review_rating, dict)
                        else "",
                        "Review_Text": review.get("reviewBody", "").strip(),
                    }
                )
            return restaurant_name, total_reviews, rows
    return "", "", []


def parse_review_feed(html: str, restaurant_name: str, total_reviews: str) -> List[Dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    out: List[Dict[str, str]] = []
    cards = soup.select("li.y-css, li[data-testid='review'], article")
    for card in cards:
        reviewer = ""
        rating = ""
        review_text = ""

        reviewer_el = card.select_one("a[href*='/user_details'], span[class*='username'], h3 span")
        if reviewer_el:
            reviewer = reviewer_el.get_text(" ", strip=True)

        rating_el = card.select_one("div[role='img'][aria-label*='star'], span[aria-label*='star']")
        if rating_el:
            rating = (rating_el.get("aria-label") or "").strip()

        text_el = card.select_one("p[lang], span[lang], p[class*='comment']")
        if text_el:
            review_text = text_el.get_text(" ", strip=True)

        if review_text:
            out.append(
                {
                    "Restaurant_Name": restaurant_name,
                    "Total_Reviews": total_reviews,
                    "Reviewer": reviewer,
                    "Rating": rating,
                    "Review_Text": review_text,
                }
            )
    return out


def fetch_review_pages(session: requests.Session, base_url: str, pages: int, page_size: int = 10) -> List[str]:
    fragments: List[str] = []
    split = urlsplit(base_url)
    origin = f"{split.scheme}://{split.netloc}"
    for i in range(1, pages + 1):
        start = i * page_size
        feed_path = f"{split.path}/review_feed"
        feed_url = urljoin(origin, feed_path)
        params = {"start": start, "sort_by": "relevance_desc"}
        resp = session.get(feed_url, params=params, timeout=30)
        if resp.status_code != 200:
            continue
        try:
            data = resp.json()
        except Exception:
            continue
        html = data.get("review_feed", "")
        if html:
            fragments.append(html)
    return fragments


def dedupe_rows(rows: List[Dict[str, str]]) -> List[Dict[str, str]]:
    seen = set()
    unique: List[Dict[str, str]] = []
    for row in rows:
        key = (row["Reviewer"], row["Rating"], row["Review_Text"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)
    return unique


def save_csv(rows: List[Dict[str, str]], out_file: str) -> None:
    if not rows:
        return
    fieldnames = ["Restaurant_Name", "Total_Reviews", "Reviewer", "Rating", "Review_Text"]
    with open(out_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Yelp scraper without browser automation")
    parser.add_argument("url", nargs="?", default=DEFAULT_URL, help="Yelp business URL")
    parser.add_argument("--pages", type=int, default=4, help="Additional review feed pages to pull")
    parser.add_argument(
        "--cookie",
        default="",
        help="Raw Cookie header copied from browser after visiting Yelp (handshake session)",
    )
    args = parser.parse_args()

    try:
        session, html = bootstrap_session(args.url, cookie_header=args.cookie)
        restaurant_name, total_reviews, rows = parse_jsonld(html)
        extra_fragments = fetch_review_pages(session, args.url, pages=max(args.pages, 0))
        for frag in extra_fragments:
            rows.extend(parse_review_feed(frag, restaurant_name, total_reviews))
        rows = dedupe_rows(rows)
        save_csv(rows, OUT_FILE)

        if rows:
            print("CSV file created successfully.")
            print(f"Restaurant: {restaurant_name}")
            print(f"Reviews extracted: {len(rows)}")
            print(f"Output file: {OUT_FILE}")
        else:
            print("No reviews found. Yelp may have blocked the request or changed page structure.")
    except requests.HTTPError as exc:
        print(str(exc))
        print(
            "Workflow: open the Yelp URL in your browser, pass Cloudflare/DataDome, "
            "copy request Cookie header from DevTools, then run with --cookie."
        )


if __name__ == "__main__":
    main()
