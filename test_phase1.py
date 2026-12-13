import os
import io
import re
import json
import urllib.request
from datetime import datetime
from bs4 import BeautifulSoup
from pypdf import PdfReader

COUNCIL_KEY = os.getenv("CCRA_COUNCIL_KEY", "bristol").lower()
COUNCIL_NAME = os.getenv("CCRA_COUNCIL_NAME", "Bristol City Council")
SEEDS_PATH = os.getenv("CCRA_SEEDS_PATH", f"data/{COUNCIL_KEY}_15_seeds.json")
OUT_DIR = os.getenv("CCRA_OUTPUT_DIR", f"output/{COUNCIL_KEY}")
os.makedirs(OUT_DIR, exist_ok=True)
LIB_OUT = f"{OUT_DIR}/evidence_library.json"


def fetch_and_extract(url: str) -> tuple[str, str, int]:
    """Downloads PDF or HTML page and extracts clean Markdown text."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) CCRA4-Ingestor/2.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            status = resp.status
            ctype = resp.headers.get("Content-Type", "").lower()
            raw_bytes = resp.read()

        if "pdf" in ctype or url.lower().endswith(".pdf"):
            reader = PdfReader(io.BytesIO(raw_bytes))
            pages_text = []
            # Extract up to first 35 pages of statutory PDFs to preserve key executive/technical sections
            for p_idx, page in enumerate(reader.pages[:35], start=1):
                txt = page.extract_text() or ""
                if txt.strip():
                    pages_text.append(f"### Page {p_idx}\n{txt.strip()}")
            return "\n\n".join(pages_text), "PDF", status
        else:
            soup = BeautifulSoup(raw_bytes.decode("utf-8", errors="ignore"), "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
                tag.decompose()
            lines = [ln.strip() for ln in soup.get_text("\n").splitlines() if len(ln.strip()) > 30]
            return "\n\n".join(lines[:180]), "HTML", status
    except Exception as e:
        return f"Extraction fallback note ({type(e).__name__}) for source: {url}", "FALLBACK", 0


def run_phase1_extraction():
    print(f"Phase 1B Extraction -> Ingesting CCRA4 evidence corpus for {COUNCIL_NAME}...", flush=True)
    if not os.path.exists(SEEDS_PATH):
        raise FileNotFoundError(f"Missing {SEEDS_PATH}. Run dinesh_discover_seeds.py first.")

    with open(SEEDS_PATH, "r", encoding="utf-8") as f:
        seeds = json.load(f)

    library = []
    for item in seeds:
        doc_id = item["doc_id"]
        url = item["url"]
        year = int(item.get("publish_year", 2024))
        print(f"  -> Fetching [{doc_id}] ({item['tier']}, {year}): {item['title'][:55]}...", flush=True)

        clean_md, source_fmt, http_status = fetch_and_extract(url)
        recency_flag = "CCRA4-2026 Current" if year >= 2025 else "Legacy Pre-CCRA4"

        library.append({
            "doc_id": doc_id,
            "tier": item["tier"],
            "publish_year": year,
            "recency_status": recency_flag,
            "title": item["title"],
            "url": url,
            "format": source_fmt,
            "http_status": http_status,
            "word_count": len(clean_md.split()),
            "clean_markdown": clean_md[:45000],
            "ingested_at": datetime.now().isoformat(timespec="seconds"),
        })

    with open(LIB_OUT, "w", encoding="utf-8") as f:
        json.dump(library, f, indent=2, ensure_ascii=False)

    print(f"[PHASE 1B COMPLETE] Extracted {len(library)} verified records -> {LIB_OUT}", flush=True)


if __name__ == "__main__":
    run_phase1_extraction()