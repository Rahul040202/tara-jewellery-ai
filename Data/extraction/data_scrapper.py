"""Scrapes jewellery listing pages, enriches each product with details from its product page,
downloads its image, and writes results to CSV/JSON as JewelleryProduct records.
"""

import logging
import os
import random
import re
import time
from typing import Optional,List
from urllib.parse import urljoin, urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup
from data_scrapper_settings import get_settings
from pydantic import BaseModel, Field, ValidationError

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("jewellery_scraper")


class JewelleryProduct(BaseModel):
    id: str
    name: str
    category: str
    target_gender: Optional[str] = None
    metal: Optional[str] = None
    metal_purity: Optional[str] = None
    gemstones: List[str] = Field(default_factory=list)
    styles: List[str] = Field(default_factory=list)
    occasion: List[str] = Field(default_factory=list)
    price: float
    size: Optional[str] = None
    weight_grams: Optional[float] = None
    image_path: str
    product_url: str
    description: str


settings = get_settings()
categories = [(category.label, category.url) for category in settings.categories]

PRICE_RE = re.compile(r"₹\s?([\d,]+)")
SKU_RE = re.compile(r"/product/[^/]*-([A-Za-z0-9]+)\.html", re.IGNORECASE)
SKU_ID_RE = re.compile(r"SKU ID\s*:\s*([A-Za-z0-9]+)", re.IGNORECASE)
SECTION_HEADING_RE = re.compile(r"^([A-Z][A-Z ]+?)\s+DETAILS$")
WEIGHT_RE = re.compile(r"([\d.]+)\s*g")


def polite_sleep():
    time.sleep(random.uniform(settings.min_delay_seconds, settings.max_delay_seconds))


def fetch(session: requests.Session, url: str) -> Optional[str]:
    try:
        resp = session.get(url, headers=settings.request_headers, timeout=settings.request_timeout_seconds)
        if resp.status_code != 200:
            log.warning("Request blocked or failed (%s) for %s", resp.status_code, url)
            return None
        return resp.text
    except requests.RequestException as e:
        log.warning("Request failed for %s: %s", url, e)
        return None


def add_pagination_params(url: str, start: int, sz: int) -> str:
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}start={start}&sz={sz}"


# --- Phase 1: listing pages -> id, name, product_url, image_path, price ---

class ListingEntry:
    def __init__(self, sku, name, product_url, image_path, price):
        self.sku, self.name, self.product_url = sku, name, product_url
        self.image_path, self.price = image_path, price


def parse_listing_page(html: str) -> list[ListingEntry]:
    soup = BeautifulSoup(html, "html.parser")
    entries: dict = {}

    anchors = soup.find_all("a", href=re.compile(r"/product/[^/]+\.html"))
    for a in anchors:
        href = urljoin(settings.base_url, a.get("href", ""))
        sku_match = SKU_RE.search(href)
        if not sku_match:
            continue
        sku = sku_match.group(1)
        if sku in entries:
            continue

        img = a.find("img")
        name = (img.get("alt").strip() if img and img.get("alt") else None) or \
            a.get_text(strip=True) or a.get("title", "").strip()
        image_path = urljoin(settings.base_url, img["src"]) if img and img.get("src") else None

        # Price sits in the surrounding tile, not the anchor itself.
        container = a
        for _ in range(4):
            if container.parent is None:
                break
            container = container.parent
        tile_text = container.get_text(" ", strip=True)
        prices = [float(p.replace(",", "")) for p in PRICE_RE.findall(tile_text)]
        price = prices[0] if prices else None

        if name and image_path and price is not None:
            entries[sku] = ListingEntry(sku, name, href, image_path, price)

    return list(entries.values())


def scrape_category_listing(session: requests.Session, url: str) -> list[ListingEntry]:
    """Paginate until MAX_PRODUCTS_PER_CATEGORY is hit - capped mid-page, so
    a cap of 5 yields 5 entries rather than a full page (24, 48, ...)."""
    all_entries: dict = {}
    start = 0
    cap_reached = False

    for page_num in range(settings.max_pages_per_category):
        html = fetch(session, add_pagination_params(url, start, settings.page_size))
        if not html:
            break

        new_count = 0
        for e in parse_listing_page(html):
            if e.sku in all_entries:
                continue
            if settings.max_products_per_category and len(all_entries) >= settings.max_products_per_category:
                cap_reached = True
                break
            all_entries[e.sku] = e
            new_count += 1

        log.info("Page %d: %d new entries (total %d)", page_num + 1, new_count, len(all_entries))

        if cap_reached or new_count == 0:
            break

        start += settings.page_size
        polite_sleep()

    return list(all_entries.values())


# --- Phase 2: product page -> metal/gemstone/size/weight/description etc. ---

def _flat_lines(soup: BeautifulSoup) -> list[str]:
    """Page text as ordered, stripped lines - preserves the value/label
    adjacency the details block relies on."""
    return [line.strip() for line in soup.get_text("\n").splitlines() if line.strip()]


def _pairs_from_flat_text(lines: list[str]):
    """Split on '<NAME> DETAILS' / 'DESCRIPTION' headings and pair up each
    section's body as (value, label) two lines at a time."""
    section_starts = [i for i, line in enumerate(lines)
                       if SECTION_HEADING_RE.match(line) or line.upper() == "DESCRIPTION"]

    sections: dict = {}
    description = ""

    for idx, start in enumerate(section_starts):
        heading = lines[start].upper()
        end = section_starts[idx + 1] if idx + 1 < len(section_starts) else len(lines)
        body = lines[start + 1:end]

        if heading == "DESCRIPTION":
            stop_markers = ("SKU ID", "FIND IN STORE", "OFFERS", "SMARTER ALTERNATIVES")
            desc_lines = []
            for line in body:
                if any(line.upper().startswith(m) for m in stop_markers):
                    break
                desc_lines.append(line)
            description = " ".join(desc_lines).strip()
            continue

        sections[heading] = list(zip(body[::2], body[1::2]))

    return sections, description


def parse_product_detail_sections(html: str):
    soup = BeautifulSoup(html, "html.parser")

    def meta(prop):
        tag = soup.find("meta", property=prop) or soup.find("meta", attrs={"name": prop})
        return tag["content"].strip() if tag and tag.get("content") else None

    og_title, og_image = meta("og:title"), meta("og:image")
    h1 = soup.find("h1")
    name = (h1.get_text(strip=True) if h1 else None) or og_title

    sku_match = SKU_ID_RE.search(soup.get_text(" "))
    sku_id = sku_match.group(1) if sku_match else None

    sections, description = _pairs_from_flat_text(_flat_lines(soup))

    def lookup(section_heading: str, label_wanted: str) -> Optional[str]:
        for value, label in sections.get(section_heading, []):
            if label.strip().lower() == label_wanted.lower():
                return value.strip()
        return None

    weight_str = lookup("METAL DETAILS", "Gross Weight")
    weight_match = WEIGHT_RE.search(weight_str or "")
    weight_grams = float(weight_match.group(1)) if weight_match else None

    occasion_val = lookup("GENERAL DETAILS", "Occasion")
    collection = lookup("GENERAL DETAILS", "Collection")

    # Any "<X> DETAILS" section other than METAL/GENERAL names a stone type
    # present in the piece (Diamond, Gemstone, Pearl, Polki...).
    gemstones = [match.group(1).title() for heading in sections
                 if (match := SECTION_HEADING_RE.match(heading)) and heading not in ("METAL DETAILS", "GENERAL DETAILS")]

    return {
        "id": sku_id,
        "name": name,
        "target_gender": lookup("GENERAL DETAILS", "Gender"),
        "metal": lookup("METAL DETAILS", "Metal"),
        "metal_purity": lookup("METAL DETAILS", "Karatage"),
        "gemstones": gemstones,
        "styles": [collection] if collection else [],
        "occasion": [occasion_val] if occasion_val else [],
        "size": lookup("METAL DETAILS", "Size"),
        "weight_grams": weight_grams,
        "image_path": og_image,
        "description": description,
    }


# --- Phase 3: image download ---

def _image_filename(product_id: str, image_url: str) -> str:
    ext = os.path.splitext(urlparse(image_url).path)[1].lower()
    return f"{product_id}{ext if ext and len(ext) <= 5 else '.jpg'}"


def download_image(session: requests.Session, image_url: str, dest_path: str) -> bool:
    """Streams image to disk; returns False on failure so callers can fall
    back to the remote URL."""
    try:
        resp = session.get(image_url, headers=settings.request_headers,
                           timeout=settings.image_download_timeout_seconds, stream=True)
        if resp.status_code != 200:
            log.warning("Non-200 (%s) fetching image %s", resp.status_code, image_url)
            return False
        with open(dest_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
        return True
    except (requests.RequestException, OSError) as e:
        log.warning("Image download failed for %s: %s", image_url, e)
        return False


# --- Orchestration ---

def build_products_for_category(session: requests.Session, category_label: str, category_url: str) -> list[JewelleryProduct]:
    listing_entries = scrape_category_listing(session, category_url)
    log.info("Category '%s': %d listing entries", category_label, len(listing_entries))

    products: list[JewelleryProduct] = []
    total_products = len(listing_entries)

    for index, entry in enumerate(listing_entries, start=1):
        html = fetch(session, entry.product_url)
        if not html:
            continue

        detail = parse_product_detail_sections(html)
        product_id = detail.get("id") or entry.sku
        remote_image_url = detail.get("image_path") or entry.image_path

        image_path = remote_image_url
        if settings.download_images and remote_image_url:
            local_path = os.path.join(settings.images_dir, category_label.lower(), _image_filename(product_id, remote_image_url))
            os.makedirs(os.path.dirname(local_path), exist_ok=True)
            polite_sleep()
            if download_image(session, remote_image_url, local_path):
                image_path = local_path

        try:
            products.append(JewelleryProduct(
                id=product_id,
                name=detail.get("name") or entry.name,
                category=category_label,
                target_gender=detail.get("target_gender"),
                metal=detail.get("metal"),
                metal_purity=detail.get("metal_purity"),
                gemstones=detail.get("gemstones", []),
                styles=detail.get("styles", []),
                occasion=detail.get("occasion", []),
                price=entry.price,
                size=detail.get("size"),
                weight_grams=detail.get("weight_grams"),
                image_path=image_path,
                product_url=entry.product_url,
                description=detail.get("description", ""),
            ))
            log.info("Product %d/%d - COMPLETED", index, total_products)

        except ValidationError as e:
            log.warning("Skipping SKU %s - validation failed: %s", entry.sku, e)

        polite_sleep()

    return products


def main():
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    if settings.download_images:
        settings.images_dir.mkdir(parents=True, exist_ok=True)

    session = requests.Session()
    all_products = []

    for category_label, category_url in categories:
        products = build_products_for_category(session, category_label, category_url)
        log.info("Category '%s' -> %d products", category_label, len(products))
        all_products.extend(products)
        polite_sleep()

    if not all_products:
        log.warning("No products scraped - inspect a saved response to debug selectors.")
        return

    df = pd.DataFrame([p.model_dump() for p in all_products])
    category_prefix = "_".join(label for label, _ in categories)
    csv_path = settings.output_dir / f"{category_prefix}_{settings.csv_path.name}"
    json_path = settings.output_dir / f"{category_prefix}_{settings.json_path.name}"
    df.to_csv(csv_path, index=False)
    df.to_json(json_path, orient="records", indent=2, force_ascii=False)
    log.info("Saved %d products to %s / %s", len(df), csv_path, json_path)


if __name__ == "__main__":
    main()
