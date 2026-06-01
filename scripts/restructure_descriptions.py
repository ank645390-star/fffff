"""
Restructure product descriptions for all imported products.

After import from reference, every product has the FULL description
crammed into description.problem.intro_html (one long HTML blob with
Склад / Дозування / Сумісність / Характеристика / Переваги all mixed).

This is wrong by design — the inner product page expects:
  • description.problem.intro_html → SHORT intro (1-2 paragraphs near tree)
  • description.solution.intro_html → "Рішення" panel (already populated)
  • composition.items[]   → bullet list of ingredients
  • dosage.items[]        → bullet list of usage doses
  • compatibility.intro / .items → mixing notes
  • specs.items[]         → storage / form / pH / etc

This script parses the existing HTML by section markers
(Склад, Переваги, Сумісність, Дозування, …) and redistributes content
into the correct schema blocks.

Idempotent — running twice gives the same result.

Run:  python /app/scripts/restructure_descriptions.py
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
log = logging.getLogger("restructure")

# ---------- Section markers (Ukrainian) ----------
SECTION_PATTERNS = [
    ("composition", re.compile(r"^(склад|до\s+складу|діюча\s+речовина|діючі\s+речовини|основні\s+компоненти)", re.IGNORECASE)),
    ("benefits",    re.compile(r"^(переваг(и|а)\s|основні\s+переваги|корисні\s+властивості|ефект|механізм\s+дії|особлив(ос(ті|ть)|ос(ті)?\s+ді[її])|чому\s+варто)", re.IGNORECASE)),
    ("dosage",      re.compile(r"^(дозуван(ня|ь)|спосіб\s+(обробки|застосуван|внесення|використан)|норма(\s+витрат(и|и\b)|и)?|регламент\s+застосуван|строки\s+обробки|кратність)", re.IGNORECASE)),
    ("compat",      re.compile(r"^(сумісність|особлив(ост(і|ь)|ос(ті)?)\s+(застосуван|сумісн)|бакова\s+сум|не\s+сумісн)", re.IGNORECASE)),
    ("specs",       re.compile(r"^(характеристик(а|и)|форма\s+випуску|термін\s+(придатност|зберіган)|умови\s+зберіган|температур|фасуван|сертифікац|pH\s)", re.IGNORECASE)),
]


def split_paragraphs(html: str) -> list[str]:
    """Extract text inside <p>…</p>. Falls back to plain-text split by newlines."""
    if not html:
        return []
    parts = re.findall(r"<p[^>]*>(.*?)</p>", html, flags=re.IGNORECASE | re.DOTALL)
    if parts:
        return [p.strip() for p in parts if p.strip()]
    # Fallback: split by blank lines
    return [s.strip() for s in re.split(r"\n\s*\n", html) if s.strip()]


def strip_inner_html(p: str) -> str:
    """Remove inner HTML tags for matching the section header, leave rest as-is."""
    return re.sub(r"<[^>]+>", "", p).strip()


def first_word(p: str) -> str:
    """Lower-cased first significant token (for header sniffing)."""
    txt = strip_inner_html(p).lstrip("●•▪·*-—–").lstrip()
    return txt[:80]


def classify(par_text: str) -> str | None:
    """Returns one of: composition, benefits, dosage, compat, specs — or None for intro."""
    head = first_word(par_text)
    if not head:
        return None
    # Short header lines like "Склад:" should match.
    for key, pattern in SECTION_PATTERNS:
        if pattern.search(head):
            return key
    return None


def is_short_header(p: str) -> bool:
    """A line like '<p>Склад:</p>' that ends with colon."""
    txt = strip_inner_html(p).strip().rstrip(":").strip()
    return len(txt) <= 40 and any(pat.search(txt) for _, pat in SECTION_PATTERNS)


def html_to_bullet(par_text: str) -> str:
    """Convert a single paragraph (HTML) into a bullet item text.

    Strips leading list-markers ●•— so they don't double up on the
    rendered page (the bullet UI adds its own visual marker)."""
    txt = par_text.strip()
    # Strip outer tag if it's a single <p>
    txt = re.sub(r"^<p[^>]*>", "", txt, flags=re.IGNORECASE)
    txt = re.sub(r"</p>$", "", txt, flags=re.IGNORECASE)
    txt = txt.lstrip().lstrip("●•▪·*-—–").lstrip()
    return txt.strip()


def restructure(description: dict) -> dict:
    """Return a NEW description object with content redistributed.

    Inputs (current state):
      description.problem.intro_html  — huge HTML blob to be split
      description.solution.intro_html — short summary (keep)

    Outputs:
      description.problem.intro_html  — first 1-2 intro paragraphs (around tree)
      description.problem.outro_html  — emptied (was duplicated table)
      description.solution.outro_html — list of "Переваги" bullets joined as <ul>
      dosage / composition / compatibility / specs (returned separately)
    """
    desc = dict(description or {})
    problem = dict(desc.get("problem") or {})
    blob = problem.get("intro_html") or ""
    if not blob:
        return {"description": desc}

    paragraphs = split_paragraphs(blob)
    if not paragraphs:
        return {"description": desc}

    intro_paras: list[str] = []
    bucket: dict[str, list[str]] = {
        "composition": [],
        "benefits": [],
        "dosage": [],
        "compat": [],
        "specs": [],
    }

    current_section: str | None = None
    for p in paragraphs:
        # Header detection takes priority — if it's a header line, switch section.
        # Examples: "<p>Склад:</p>", "<p>Переваги препарату FLORES:</p>"
        if is_short_header(p):
            current_section = classify(p)
            continue
        # Some paragraphs START with the section keyword without a separate header.
        cls = classify(p)
        if cls and current_section != cls:
            current_section = cls
        if current_section:
            bucket[current_section].append(p)
        else:
            intro_paras.append(p)

    # Build the new INTRO (around the tree): keep at most 2 paragraphs
    # and cap total visible text at ~600 chars to fit the design.
    intro_keep: list[str] = []
    total = 0
    for p in intro_paras:
        plain = strip_inner_html(p)
        if total + len(plain) > 700 and intro_keep:
            break
        intro_keep.append(p)
        total += len(plain)
        if len(intro_keep) >= 3:
            break
    new_intro = "".join(f"<p>{strip_inner_html(p)}</p>" for p in intro_keep) if intro_keep else ""

    # If intro is empty (rare) — try to use the first 2 paragraphs of solution.
    if not new_intro:
        sol_html = (desc.get("solution") or {}).get("intro_html") or ""
        new_intro = sol_html[:600]

    problem["intro_html"] = new_intro
    problem["outro_html"] = ""
    desc["problem"] = problem

    # Append benefits as a stylish <ul> in solution.outro_html
    if bucket["benefits"]:
        bullets = [html_to_bullet(b) for b in bucket["benefits"]]
        bullets = [b for b in bullets if b and len(b) > 3]
        if bullets:
            ul = (
                "<p><b>Переваги:</b></p><ul>"
                + "".join(f"<li>{strip_inner_html(b)}</li>" for b in bullets)
                + "</ul>"
            )
            solution = dict(desc.get("solution") or {})
            existing = solution.get("outro_html") or ""
            # Avoid double-appending on repeated runs
            if "<b>Переваги:</b>" not in existing:
                solution["outro_html"] = (existing + ul).strip()
            desc["solution"] = solution

    # Build TabBlock structures for the dedicated tabs
    def to_tab(title: str, items: list[str], intro: str = "", note: str = "") -> dict:
        item_objs = []
        for it in items:
            txt = html_to_bullet(it)
            if txt and len(txt) > 2:
                # Cap item length at 300 chars to keep card height predictable
                if len(strip_inner_html(txt)) > 300:
                    txt = strip_inner_html(txt)[:297] + "…"
                item_objs.append({"text": txt})
        return {
            "title": title,
            "intro": intro,
            "items": item_objs,
            "note": note,
        }

    out = {
        "description": desc,
        "_tabs": {
            "composition": to_tab("Склад", bucket["composition"]),
            "dosage":      to_tab("Дозування", bucket["dosage"]),
            "compatibility": to_tab("Сумісність", bucket["compat"]),
            "specs":       to_tab("Характеристика", bucket["specs"]),
        },
    }
    return out


async def main():
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]
    cursor = db.products.find({}, {"_id": 0})
    total = 0
    updated = 0
    async for doc in cursor:
        total += 1
        result = restructure(doc.get("description") or {})
        new_desc = result["description"]
        tabs = result.get("_tabs", {})

        # Only update tabs whose existing items[] is empty — preserve manual edits.
        set_payload: dict = {
            "description": new_desc,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        for tab_name in ("composition", "dosage", "compatibility", "specs"):
            existing_block = doc.get(tab_name) or {}
            existing_items = existing_block.get("items") or []
            new_block = tabs.get(tab_name)
            if new_block and not existing_items and new_block["items"]:
                # Carry over the existing title/intro/note if present
                merged = {
                    "title": existing_block.get("title") or new_block["title"],
                    "intro": existing_block.get("intro") or new_block.get("intro", ""),
                    "items": new_block["items"],
                    "note":  existing_block.get("note")  or new_block.get("note", ""),
                }
                set_payload[tab_name] = merged

        await db.products.update_one({"id": doc["id"]}, {"$set": set_payload})
        updated += 1
        log.info(
            f"  ✓ {doc['slug']:40s}  intro={len(new_desc.get('problem',{}).get('intro_html',''))}c  "
            f"composition={len(set_payload.get('composition',{}).get('items',[]))}  "
            f"dosage={len(set_payload.get('dosage',{}).get('items',[]))}  "
            f"compat={len(set_payload.get('compatibility',{}).get('items',[]))}  "
            f"specs={len(set_payload.get('specs',{}).get('items',[]))}"
        )

    log.info(f"\nDone: processed {total} products ({updated} updated).")
    client.close()


if __name__ == "__main__":
    asyncio.run(main())
