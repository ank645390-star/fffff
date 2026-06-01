"""
One-shot importer: pulls live data from the working reference deployment
(repo-deploy-63) via its public API and seeds them into our local MongoDB
1-to-1, replacing the default mock seed.

Collections covered:
  - products + product_categories
  - reviews
  - blog_posts
  - cultures
  - faq_items
  - trusted_partners
  - contact_info
  - site_policies

Idempotent: safe to re-run; each collection is wiped & re-inserted.

Run:  python /app/scripts/import_from_reference.py
"""
import os
import asyncio
from datetime import datetime, timezone

import requests
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

ROOT = "/app/backend"
load_dotenv(f"{ROOT}/.env")

REF_BASE = "https://repo-deploy-63.preview.emergentagent.com/api"
MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]

UA = {"User-Agent": "tamis-importer/1.0"}


def fetch(path: str, **params):
    url = f"{REF_BASE}{path}"
    r = requests.get(url, params=params, headers=UA, timeout=30)
    r.raise_for_status()
    return r.json()


def now_iso():
    return datetime.now(timezone.utc).isoformat()


async def import_products(db):
    print("[products] fetching from reference...")
    # We've seen that the paginated endpoint with offset=0 returns the full 68.
    data = fetch("/products", limit=100, offset=0)
    items = data.get("items", []) if isinstance(data, dict) else data
    print(f"[products] got {len(items)} items")
    # Wipe
    await db.products.delete_many({})
    if items:
        # Strip _id field if present (we use our own `id`)
        for it in items:
            it.pop("_id", None)
            it.setdefault("created_at", now_iso())
            it.setdefault("updated_at", now_iso())
        await db.products.insert_many(items)
    print(f"[products] inserted {len(items)}")
    return len(items)


async def import_categories(db):
    print("[categories] fetching...")
    data = fetch("/products/categories")
    items = data.get("items", []) if isinstance(data, dict) else data
    print(f"[categories] got {len(items)}")
    await db.product_categories.delete_many({})
    if items:
        for it in items:
            it.pop("_id", None)
            it.pop("count", None)  # count is computed, not stored
        await db.product_categories.insert_many(items)
    print(f"[categories] inserted {len(items)}")
    return len(items)


async def import_reviews(db):
    print("[reviews] fetching...")
    data = fetch("/reviews")
    items = data if isinstance(data, list) else data.get("items", [])
    print(f"[reviews] got {len(items)}")
    await db.reviews.delete_many({})
    if items:
        for it in items:
            it.pop("_id", None)
        await db.reviews.insert_many(items)
    print(f"[reviews] inserted {len(items)}")
    return len(items)


async def import_blog(db):
    print("[blog] fetching...")
    data = fetch("/blog/posts", limit=100)
    items = data.get("items", []) if isinstance(data, dict) else data
    print(f"[blog] got {len(items)}")
    await db.blog_posts.delete_many({})
    if items:
        for it in items:
            it.pop("_id", None)
        await db.blog_posts.insert_many(items)
    print(f"[blog] inserted {len(items)}")
    return len(items)


async def import_cultures(db):
    print("[cultures] fetching...")
    data = fetch("/cultures")
    items = data if isinstance(data, list) else data.get("items", [])
    print(f"[cultures] got {len(items)}")
    await db.cultures.delete_many({})
    if items:
        for it in items:
            it.pop("_id", None)
        await db.cultures.insert_many(items)
    print(f"[cultures] inserted {len(items)}")
    return len(items)


async def import_faq(db):
    print("[faq] fetching...")
    data = fetch("/faq")
    items = data if isinstance(data, list) else data.get("items", [])
    print(f"[faq] got {len(items)}")
    await db.faq_items.delete_many({})
    if items:
        for it in items:
            it.pop("_id", None)
        await db.faq_items.insert_many(items)
    print(f"[faq] inserted {len(items)}")
    return len(items)


async def import_partners(db):
    print("[partners] fetching...")
    data = fetch("/trusted-partners")
    items = data if isinstance(data, list) else data.get("items", [])
    print(f"[partners] got {len(items)}")
    await db.trusted_partners.delete_many({})
    if items:
        for it in items:
            it.pop("_id", None)
        await db.trusted_partners.insert_many(items)
    print(f"[partners] inserted {len(items)}")
    return len(items)


async def import_contact_info(db):
    print("[contact_info] fetching...")
    try:
        data = fetch("/contact-info")
    except Exception as e:
        print(f"[contact_info] skipped: {e}")
        return 0
    data.pop("_id", None)
    await db.contact_info.delete_many({})
    await db.contact_info.insert_one(data)
    print("[contact_info] inserted 1")
    return 1


async def import_policies(db):
    print("[policies] fetching...")
    items = []
    for slug in ("cookie", "privacy", "terms"):
        try:
            d = fetch(f"/policies/{slug}")
            d.pop("_id", None)
            items.append(d)
        except Exception as e:
            print(f"[policies] {slug} skipped: {e}")
    await db.site_policies.delete_many({})
    if items:
        await db.site_policies.insert_many(items)
    print(f"[policies] inserted {len(items)}")
    return len(items)


async def import_inside(db):
    print("[inside_tabs] fetching...")
    try:
        data = fetch("/inside/tabs")
        items = data if isinstance(data, list) else data.get("items", [])
    except Exception as e:
        print(f"[inside_tabs] skipped: {e}")
        return 0
    await db.inside_tabs.delete_many({})
    if items:
        for it in items:
            it.pop("_id", None)
        await db.inside_tabs.insert_many(items)
    print(f"[inside_tabs] inserted {len(items)}")
    return len(items)


async def main():
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]
    print(f"\n=== Importing from {REF_BASE} → {DB_NAME} ===\n")

    totals = {}
    totals["categories"] = await import_categories(db)
    totals["products"] = await import_products(db)
    totals["reviews"] = await import_reviews(db)
    totals["blog"] = await import_blog(db)
    totals["cultures"] = await import_cultures(db)
    totals["faq"] = await import_faq(db)
    totals["partners"] = await import_partners(db)
    totals["contact_info"] = await import_contact_info(db)
    totals["policies"] = await import_policies(db)
    totals["inside_tabs"] = await import_inside(db)

    print("\n=== SUMMARY ===")
    for k, v in totals.items():
        print(f"  {k}: {v}")
    client.close()


if __name__ == "__main__":
    asyncio.run(main())
