"""
The main responsibility of this script is to discover every product page on the e-commerce website, retrieve its HTML
and produce structured product records,using the Gemini extraction service. 
"""

# ================================================================================================================
# 0. Python standard library modules
# ================================================================================================================

import hashlib
# Provides cryptographic hashing algorithms, converting HTML into a SHA-256 hexadecimal fingerprint.

import threading
# Provides a way to run multiple threads concurrently, allowing for parallel processing of product pages.

from concurrent.futures import ThreadPoolExecutor
# Provides a high-level API for executing operations concurrently.

import uuid
# Provides a way to generate universally unique identifiers (UUIDs), which can be used to uniquely identify product records.

import time
import re


from datetime import datetime, timezone
import requests

import llm_extract
# Provides a way to extract structured data from HTML using the Gemini extraction service.


# ================================================================================================================
# 1.Configuration constants and global variables
# ================================================================================================================

START_URL = "https://webscraper.io/test-sites/e-commerce/static"
# The starting point for the web scraping process, which is the homepage of the e-commerce website.

USER_AGENT = (
    "DataMarocBootcamps-Capstone-Scraper/2.0 "
    "(+https://www.datamarocbootcamps.com; educational use)"
)
# A custom user agent string that identifies the scraper to the web server.

REQUEST_DELAY = 0.5
# The delay between requests to avoid overwhelming the server.

REQUEST_TIMEOUT = 20
# Without a timeout, your application could remain waiting for a very long time.

MAX_WORKERS = 8
# The maximum number of threads that can be used to process product pages concurrently.

_rate_lock = threading.Lock()
# A lock to ensure that only one thread can access the rate-limiting logic at a time, preventing race conditions.
# Its purpose is to ensure that only one thread at a time can execute a particular critical section.

_next_request_at = 0.0
# A global variable that keeps track of the next time a request can be made, based on the rate-limiting logic.


_NOISE_RE = re.compile(r"<(script|style|svg|noscript)\b.*?</\1>|<!--.*?-->", re.DOTALL | re.IGNORECASE)
# A regular expression pattern that matches HTML elements and comments that are considered "noise" 
# and should be removed from the HTML before processing.


# ================================================================================================================
# 2. Understanding Wait turning and rate limiting
# ================================================================================================================

def _wait_turn() -> None:
    """ This function schedules request starts."""

    global _next_request_at

    with _rate_lock:

        now = time.monotonic()
        # Calculate the time to wait until the next request can be made.

        wait = _next_request_at - now

        _next_request_at = max(
            now,
            _next_request_at
        ) + REQUEST_DELAY

    if wait > 0:
        time.sleep(wait)


# ================================================================================================================
# 3. HTML noise removal
# ================================================================================================================

def _get_html(session: requests.Session, url: str) -> str:
    _wait_turn()
    resp = session.get(url, timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    return _NOISE_RE.sub("", resp.text)

# ================================================================================================================
# 4. HTTP session management
# ================================================================================================================


def _make_session() -> requests.Session:
    """ Creates a new HTTP session with the custom user agent. """
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    return session



_thread_local = threading.local()
# A thread-local storage object that allows each thread to have its own instance of a requests.Session,
# ensuring that session data is not shared between threads.


def _thread_session() -> requests.Session:
    """ Returns a thread-local HTTP session. """

    if not hasattr(_thread_local, "session"):
        _thread_local.session = _make_session()

    return _thread_local.session


# ================================================================================================================
# 5. The product-processing function:
# ================================================================================================================

def parse_product_page(
    session: requests.Session,
    url: str,
    category: str,
    subcategory: str,
    known_row: dict | None
) -> dict:
    """ Processes a single product page, extracting structured data and computing a content hash. """

    html = _get_html(session, url)
    extracted = llm_extract.extract_product(html)

    # Compute a SHA-256 hash of the HTML content to detect changes.
    content_hash = hashlib.sha256(html.encode("utf-8")).hexdigest()

    # Determine if the product has changed since the last known state.
    has_changed = known_row is None or known_row.get("content_hash") != content_hash

    now = datetime.now(timezone.utc).isoformat()

    if known_row and known_row.get("content_hash") == content_hash:
        # If the product has not changed, we can reuse the known row and just update the last_seen_at timestamp.
        row = dict(known_row)
        row["last_seen_at"] = now
        return row

    extracted = llm_extract.extract_product(html)

    return {
        "id": known_row["id"] if known_row else str(uuid.uuid4()),
        "source_url": url,
        "content_hash": content_hash,
        "scraped_at": known_row["scraped_at"] if known_row else now,
        "last_seen_at": now,
        "category": category,
        "subcategory": subcategory,
        **extracted,
    }

    # ================================================================================================================
    # 6. The main orchestration function
    # ================================================================================================================

def scrape_shop(
max_subcategories: int | None = None,
max_pages: int | None = None,
known_state: dict[str, dict] | None = None) -> list[dict]:
    """ Scrapes the e-commerce website, returning a list of structured product records. """

    session = _make_session()
    known_state = known_state or {}

    # ---------------------------------------------------------------------------------------------------------------
    # Phase 1: Website navigation
    # ---------------------------------------------------------------------------------------------------------------

    homepage_html = _get_html(session, START_URL)

    subcategories: list[tuple[str, str, str]] = [] 
    # This creates a list containing tuples of three strings.


    for cat in llm_extract.find_category_urls(homepage_html):
        # Discovering top-level categories and  subcategories.
        cat_html = _get_html(session, cat["url"])
        for sub in llm_extract.find_subcategory_urls(cat_html, cat["name"]):
            subcategories.append((cat["name"], sub["name"], sub["url"]))

    if max_subcategories:
        subcategories = subcategories[:max_subcategories]

    targets: dict[str, tuple[str, str]] = {}

    for category, subcategory, url in subcategories:
        page_url, pages_seen = url, 0
        while page_url and (not max_pages or pages_seen < max_pages):
            page_html = _get_html(session, page_url)
            product_urls, next_page_url = llm_extract.find_product_urls(page_html)
            for product_url in product_urls:
                targets.setdefault(product_url, (category, subcategory))
            pages_seen += 1
            # Guard against an LLM loop (pointing "next" back at the same page).
            page_url = next_page_url if next_page_url != page_url else None
        
        print(f"  {category} / {subcategory}: {pages_seen} page(s), {len(targets)} products so far")


    # ---------------------------------------------------------------------------------------------------------------
    # Phase 2: Parallel product processing
    # ---------------------------------------------------------------------------------------------------------------

        
    def _work(item: tuple[str, tuple[str, str]]) -> dict | None:
        """ Worker function to process a single product page. """
        product_url, (category, subcategory) = item
        try:
            return parse_product_page(_thread_session(), product_url, category, subcategory, known_state.get(product_url))
        
        except (requests.RequestException, ValueError, KeyError) as exc:
            print(f"  [warn] failed to parse {product_url}: {exc}")
            return None

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            rows = [r for r in pool.map(_work, targets.items()) if r is not None]

    return rows

# ===============================================================================================================
# 7. The standalone execution block
# ===============================================================================================================

if __name__ == "__main__":

    import json, csv, sys

    from dotenv import load_dotenv
    load_dotenv()

    results = scrape_shop(
    max_subcategories=1,
    max_pages=1
    )

    print(f"Scraped {len(results)} products.")

    if results:
        fieldnames = list(results[0].keys())
        with open("shop_products.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in results:
                r = dict(r)
                r["storage_options"] = json.dumps(r.get("storage_options") or [])
                writer.writerow(r)
        print("Wrote shop_products.csv")
