"""
This module provides functions to extract structured data from e-commerce websites using the Gemini model. It includes 
functions to find category URLs, subcategory URLs, product URLs, and to extract detailed product information 
from product detail pages.
"""

# ================================================================================================================
# Imported modules and dependencies
# ================================================================================================================

import json , os

from google import genai
# Create clients and communicate with Gemini models
from google.genai import types



# ================================================================================================================
# Model configuration and API key management
# ================================================================================================================

MODEL = os.environ.get(
    "GEMINI_MODEL",
    "gemini-3.6-flash"
)

SITE_ROOT = "https://webscraper.io"


# ================================================================================================================
# Understanding the Gemini client
# ================================================================================================================

_client_instance: genai.Client | None = None


def _client() -> genai.Client:
    """Returns a singleton instance of the Gemini client."""

    global _client_instance

    if _client_instance is None:
        _client_instance = genai.Client(
            api_key=os.environ["GOOGLE_API_KEY"]
        )

    return _client_instance


# ================================================================================================================
# The central function: Interacting with the Gemini model 
# ================================================================================================================

def _ask(prompt: str, schema: dict) -> dict:
    """Sends a prompt to the Gemini model and returns the structured response. """
    response = _client().models.generate_content(
        model=MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            # This tells Gemini that the response should be generated in JSON format.
            response_schema=schema,
            # This provides a schema describing the expected response structure.
            temperature=0.0,
            # Lower temperature: more predictable outputs, Higher temperature: more variation in outputs.
        ),
    )
    return json.loads(response.text)

# ================================================================================================================
# Understanding LINKS SCHEMA which defines the expected structure of navigation responses.
# ================================================================================================================

_LINKS_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "links": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "name": {"type": "STRING"},
                    "url": {"type": "STRING"},
                },
                "required": ["name", "url"],
            },
        },
    },
    "required": ["links"],
}

# ================================================================================================================
# Discovering top-level categories and subcategories from the homepage HTML using the Gemini model.
# ================================================================================================================


def find_category_urls(homepage_html: str) -> list[dict]:
    """The shop's homepage has a left sidebar with the top-level product
    categories. Returns [{"name": "Computers", "url": ...}, ...]."""
    
    prompt = f"""
    Here is the HTML of the home page of a test e-commerce shop.
    It has a sidebar menu listing the TOP-LEVEL product categories of the shop (e.g. "Computers", "Phones").
    List every top-level category: its display name and its absolute URL (starting with {SITE_ROOT}).
    Ignore "Home", and ignore every link that belongs to the website's own navigation (pricing, blog, documentation, login...).

    HTML:
    {homepage_html}
    """
    return _ask(prompt, _LINKS_SCHEMA)["links"]


def find_subcategory_urls(category_html: str, category_name: str) -> list[dict]:
    """A category page expands the sidebar to show its sub-categories
    (Computers -> Laptops, Tablets). Returns [{"name", "url"}, ...]."""
    
    prompt = f"""
    Here is the HTML of the "{category_name}" category page of a test e-commerce shop.
    The sidebar menu now shows the SUB-categories of "{category_name}" (indented under it).
    List ONLY the sub-categories of "{category_name}": display name and absolute URL (starting with {SITE_ROOT}).
    Do not include "{category_name}" itself, other top-level categories, or "Home".

    HTML:
    {category_html}
    
    """

    return _ask(prompt, _LINKS_SCHEMA)["links"]



def find_product_urls(listing_html: str) -> tuple[list[str], str | None]:
    """Returns (product detail URLs on this listing page, URL of the next
    page of results if there is one, else None)."""

    # This fct has it's own Schema Because not every listing page has a subsequent page.
    schema = {
        "type": "OBJECT",
        "properties": {
            "product_urls": {
                "type": "ARRAY",
                "items": {"type": "STRING"},
            },
            "next_page_url": {
                "type": "STRING",
                "nullable": True,
            },
        },
        "required": ["product_urls"],
    }
    prompt = f"""
    Here is the HTML of a product listing page of a test e-commerce shop.
    1. List the absolute URLs (starting with {SITE_ROOT}) of EVERY product shown on this page (links to a product detail page).
    2. If the page has pagination and a NEXT page exists after the current (active) page, give its absolute URL in next_page_url,
    otherwise null. The next page is the one right after the active page number, not the last page.

    HTML:
    {listing_html}
    """
    result = _ask(prompt, schema)

    return result["product_urls"], result.get("next_page_url")

# ===============================================================================================================
# Product extraction Schema & Prompt: Extracting product details from a product detail page using the Gemini model.
# ===============================================================================================================


PRODUCT_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "title": {
            "type": "STRING",
            "description": "Product name exactly as displayed",
        },
        "description": {
            "type": "STRING",
            "description": "The product's spec/description line, verbatim",
        },
        "price": {
            "type": "STRING",
            "description": "Price exactly as displayed, e.g. '$416.99'",
        },
        "currency": {
            "type": "STRING",
            "description": "ISO 4217 code, e.g. USD",
        },
        "review_count": {
            "type": "INTEGER",
        },
        "rating": {
            "type": "INTEGER",
            "description": "Number of star icons shown in the rating block, 0 to 5",
        },
        "storage_options": {
            "type": "ARRAY",
            "items": {"type": "STRING"},
            "description": "Values of the selectable storage/HDD option buttons that are NOT disabled; empty list if none",
        },
        "brand": {
            "type": "STRING",
            "nullable": True,
            "description": "Manufacturer company (not the product line), e.g. Asus, Lenovo, Acer, Apple, Samsung",
        },
        "screen_size_inches": {
            "type": "NUMBER",
            "nullable": True,
        },
        "cpu": {
            "type": "STRING",
            "nullable": True,
            "description": "Processor as written in the description",
        },
        "ram_gb": {
            "type": "INTEGER",
            "nullable": True,
        },
        "storage_gb": {
            "type": "INTEGER",
            "nullable": True,
            "description": "Main storage in GB, 1TB = 1000",
        },
        "storage_type": {
            "type": "STRING",
            "enum": ["HDD", "SSD", "eMMC", "unknown"],
        },
        "operating_system": {
            "type": "STRING",
            "nullable": True,
        },
        "color": {
            "type": "STRING",
            "nullable": True,
        },
    },
    "required": [
        "title",
        "description",
        "price",
        "currency",
        "review_count",
        "rating",
        "storage_options",
        "storage_type",
    ],
}


EXTRACT_PROMPT = """You extract structured data from ONE product detail page of an e-commerce shop, given its HTML.
Ignore everything outside the product itself (site menus, footer, cookie banners, ads for the website's own services).

Strict rules:
- Invent NOTHING. If a value is not on the page, return null (empty list for storage_options).
- price: copy it exactly as displayed, with its currency symbol.
- rating: count the star icons in the product's rating block.
- The spec fields (screen_size_inches, cpu, ram_gb, storage_gb, storage_type, operating_system, color) come ONLY from
  the product description line. Example: '15.6", AMD E2-3800 1.3GHz, 4GB, 500GB, Windows 8.1' ->
  screen_size_inches=15.6, cpu='AMD E2-3800 1.3GHz', ram_gb=4, storage_gb=500, storage_type='unknown', operating_system='Windows 8.1'.
- storage_type: 'SSD' / 'HDD' / 'eMMC' only if that word appears in the description, else 'unknown'.
- brand: the manufacturer COMPANY, not the product line. Use your general knowledge of product lines:
  'ThinkPad T540p' -> 'Lenovo', 'Aspire E1-510' -> 'Acer', 'Galaxy Tab 3' -> 'Samsung', 'iPad Mini' -> 'Apple'.
  Normalise the case ('ASUS' -> 'Asus'). null if you genuinely cannot tell.

Product page HTML:
{content_html}
"""

# ===============================================================================================================
# The final extraction function : Extracting product details from a product detail page using the Gemini model.
# ===============================================================================================================



def extract_product(detail_page_html: str) -> dict:
    """Calls Gemini with structured output -- returns a dict matching
    PRODUCT_SCHEMA exactly (guaranteed valid JSON, no parsing fragility)."""
    return _ask(EXTRACT_PROMPT.format(content_html=detail_page_html), PRODUCT_SCHEMA)