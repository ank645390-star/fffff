"""
Normalize short_desc for all products:

Goals:
  • Always two COMPLETE sentences (no trailing ellipsis).
  • Length 110-200 characters (sweet spot ~160).
  • If existing short_desc ends with "…" (truncated) or is too short,
    fill it from description.problem.intro_html / description.solution.intro_html.

Idempotent.

Run:  python /app/scripts/normalize_short_desc.py
"""
import os
import re
import asyncio
import logging
from datetime import datetime, timezone

from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

ROOT = "/app/backend"
load_dotenv(f"{ROOT}/.env")
MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger("normalize")

TARGET_MIN = 120
TARGET_MAX = 240    # сприятиме завжди 2 повних речення (~160-220 знаків)
HARD_MAX = 260      # абсолютна стеля


def strip_html(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def split_sentences(text: str) -> list[str]:
    """Split into sentences keeping the terminator. Treats . ! ? as enders.
    Falls back to chunks separated by ' ' if no terminators found."""
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    # Lookbehind keeps the punctuation attached to the sentence.
    parts = re.split(r"(?<=[\.!?])\s+", text)
    return [p.strip() for p in parts if p.strip()]


def build_two_sentences(source_text: str) -> str:
    """Pick the first 1-2 sentences that fit into TARGET_MAX.

    Strategy:
      1. Try first 2 sentences if total ≤ TARGET_MAX.
      2. If 2 sentences too long → keep first sentence only (if it fits).
      3. If first sentence > HARD_MAX → hard-cut at HARD_MAX on word boundary
         and append "." (we accept a single sentence ending here).
    """
    text = strip_html(source_text)
    if not text:
        return ""
    # Remove leading bold-label patterns that look like "FLORES (ФЛОРЕС) -" repetition
    sents = split_sentences(text)
    if not sents:
        return ""
    # Strip trailing "…" garbage we inherited from the old site
    sents = [re.sub(r"[…\.]{2,}\s*$", "", s).strip() for s in sents]
    sents = [s for s in sents if len(s) >= 5]
    if not sents:
        return ""

    # 1) try 2 sentences
    if len(sents) >= 2:
        two = (sents[0] + " " + sents[1]).strip()
        # Ensure final punctuation
        if not re.search(r"[\.!?]$", two):
            two += "."
        if len(two) <= TARGET_MAX:
            return two

    # 2) just the first sentence
    one = sents[0]
    if not re.search(r"[\.!?]$", one):
        one += "."
    if len(one) <= HARD_MAX:
        return one

    # 3) hard-cut to word boundary at TARGET_MAX (keep sentence semantics)
    cut = one[:TARGET_MAX]
    sp = cut.rfind(" ")
    if sp > 80:
        cut = cut[:sp]
    cut = cut.rstrip(",;:- ").rstrip()
    if not re.search(r"[\.!?]$", cut):
        cut += "."
    return cut


def needs_rewrite(current: str) -> bool:
    """Whether the existing short_desc should be regenerated.

    Re-runs are friendly: if the desc is shorter than ~150 chars or has
    fewer than 2 sentences we will try to expand it from intro_html.
    """
    if not current:
        return True
    c = current.strip()
    # Truncated with ellipsis
    if c.endswith("…") or c.endswith("..."):
        return True
    # Too short or too long
    if len(c) < 60 or len(c) > HARD_MAX:
        return True
    # Force 2-sentence target when source has more than one sentence
    sents = split_sentences(c)
    if len(sents) < 2 and len(c) < 170:
        return True
    return False


def best_source(doc: dict) -> str:
    """Choose the richest source of intro text for the short_desc."""
    desc = doc.get("description") or {}
    candidates: list[str] = []
    # Prefer solution.intro_html (it's already a polished short summary)
    sol = (desc.get("solution") or {}).get("intro_html") or ""
    if sol:
        candidates.append(sol)
    # Then problem.intro_html (already trimmed by previous migration)
    prob = (desc.get("problem") or {}).get("intro_html") or ""
    if prob:
        candidates.append(prob)
    # Legacy description_html
    legacy = doc.get("description_html") or ""
    if legacy:
        candidates.append(legacy)
    # As a last resort use the (broken) short_desc itself
    if doc.get("short_desc"):
        candidates.append(doc["short_desc"])
    return next((c for c in candidates if strip_html(c)), "")


async def main():
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]
    cursor = db.products.find({}, {"_id": 0})
    fixed = 0
    skipped = 0
    total = 0
    async for doc in cursor:
        total += 1
        current = doc.get("short_desc") or ""
        if not needs_rewrite(current):
            skipped += 1
            log.info(f"  · {doc['slug']:40s} OK ({len(current)}c) — {current[:70]}")
            continue
        src = best_source(doc)
        new = build_two_sentences(src)
        if not new:
            # Last resort: keep the existing short_desc minus the ellipsis
            new = current.replace("…", "").rstrip(" .") + "."
        if not new or len(new) < 30:
            log.info(f"  ! {doc['slug']:40s} could not rewrite, leaving as-is")
            skipped += 1
            continue
        await db.products.update_one(
            {"id": doc["id"]},
            {"$set": {"short_desc": new, "updated_at": datetime.now(timezone.utc).isoformat()}},
        )
        fixed += 1
        log.info(f"  ✓ {doc['slug']:40s} → ({len(new)}c) {new[:90]}")
    log.info(f"\nDone: {total} products | fixed {fixed} | left intact {skipped}")
    client.close()


if __name__ == "__main__":
    asyncio.run(main())
