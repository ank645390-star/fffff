"""
Export all important MongoDB collections to JSON files in /app/backend/db_seed/.

Run:  python /app/scripts/export_db_seed.py

The resulting JSON files are committed to git so a fresh deployment can
auto-import them via backend/db_seed/seeder.py.
"""
import os
import json
import asyncio
from pathlib import Path
from datetime import datetime
from bson import ObjectId

from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

ROOT = Path("/app/backend")
load_dotenv(ROOT / ".env")
MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]

OUT_DIR = ROOT / "db_seed" / "data"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Collections that hold "content" (products, reviews, posts, configs).
# We DO NOT export ephemeral / per-user collections (users, sessions,
# orders, carts, addresses, callbacks etc.).
COLLECTIONS = [
    "products",
    "product_categories",
    "reviews",
    "blog_posts",
    "cultures",
    "faq_items",
    "trusted_partners",
    "contact_info",
    "site_policies",
    "inside_tabs",
    "inside_meta",
    "admin_settings",
    "discount_rules",
    "upsell_rules",
]


def _default(o):
    if isinstance(o, ObjectId):
        return str(o)
    if isinstance(o, datetime):
        return o.isoformat()
    raise TypeError(f"Type {type(o)} not serializable")


async def main():
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]
    total_docs = 0
    for col in COLLECTIONS:
        docs = await db[col].find({}, {"_id": 0}).to_list(length=None)
        out_path = OUT_DIR / f"{col}.json"
        with out_path.open("w", encoding="utf-8") as f:
            json.dump(docs, f, ensure_ascii=False, indent=2, default=_default)
        total_docs += len(docs)
        print(f"  ✓ {col:24s} → {len(docs):4d} docs  ({out_path.stat().st_size // 1024} KB)")
    print(f"\nExported {total_docs} documents across {len(COLLECTIONS)} collections → {OUT_DIR}")
    client.close()


if __name__ == "__main__":
    asyncio.run(main())
