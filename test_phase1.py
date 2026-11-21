import os
import json
import re
from urllib.parse import urljoin
import httpx
from bs4 import BeautifulSoup
import pymupdf

SEEDS_PATH = os.getenv("CCRA_SEEDS_PATH", "data/bristol_15_seeds.json")
OUT_DIR = os.getenv("CCRA_OUTPUT_DIR", "output/bristol")
CURRENT_YEAR = 2026


def classify_recency(pub_year: int) -> str:
    age = CURRENT_YEAR - pub_year
    if age <= 5:
        return "1-5 yrs"
    elif age <= 10:
        return "5-10 yrs"
    return ">10 yrs"


def extract_pdf_bytes(pdf_bytes: bytes) -> tuple[str, int]:
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    pages_text = [page.get_text("text").strip() for page in doc if page.get_text("text").strip()]
    doc.close()
    full_text = "\n\n".join(pages_text)
    return full_text, len(pages_text)


def extract_clean_html(html_text: str, base_url: str, client: httpx.Client) -> tuple[str, str, int]:
    soup = BeautifulSoup(html_text, "html.parser")

    # Strip GOV.UK cookie banners, navigation headers, footers, and scripts
    for noise in soup.select(
        ".govuk-cookie-banner, #global-cookie-message, header, footer, nav, script, style, .gem-c-cookie-banner"
    ):
        noise.decompose()

    # Target the main article body so sidebar clutter is excluded
    main_body = soup.find("main") or soup.find("article") or soup.body or soup

    # If this is a GOV.UK publication landing page with an embedded PDF attachment, fetch the actual PDF
    pdf_link = None
    for a in main_body.find_all("a", href=True):
        href = a["href"]
        if href.lower().endswith(".pdf") or "assets.publishing.service.gov.uk" in href.lower():
            pdf_link = urljoin(base_url, href)
            break

    if pdf_link:
        try:
            pdf_resp = client.get(pdf_link, follow_redirects=True, timeout=25.0)
            if pdf_resp.status_code == 200 and pdf_resp.content[:4] == b"%PDF":
                pdf_text, page_count = extract_pdf_bytes(pdf_resp.content)
                if len(pdf_text) > 500:
                    return pdf_text, "Linked PDF (Extracted)", page_count
        except Exception:
            pass  # Fall back to cleaned HTML body if attachment download fails

    blocks = []
    for tag in main_body.find_all(["h1", "h2", "h3", "p", "li"]):
        txt = re.sub(r"\s+", " ", tag.get_text(" ", strip=True))
        if len(txt) > 25 and "essential cookies" not in txt.lower():
            blocks.append(txt)

    clean_text = "\n\n".join(dict.fromkeys(blocks))  # Deduplicate repeated lines while preserving order
    return clean_text, "Web Portal (Clean HTML)", 1


def main():
    if not os.path.exists(SEEDS_PATH):
        raise FileNotFoundError(f"Missing seeds file: {SEEDS_PATH}. Run 'py dinesh_build_seeds.py' first.")

    with open(SEEDS_PATH, "r", encoding="utf-8") as f:
        seeds = json.load(f)

    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0"}
    evidence_records = []

    print(f"Zainuddin's Phase 1 Extractor — Processing {len(seeds)} sources from {SEEDS_PATH}...")

    with httpx.Client(headers=headers, follow_redirects=True, timeout=25.0) as client:
        for src in seeds:
            doc_id = src["doc_id"]
            url = src["url"]
            print(f"  -> Fetching {doc_id}: {src['title']}...")

            try:
                resp = client.get(url)
                resp.raise_for_status()
                content_type = resp.headers.get("content-type", "").lower()

                if "application/pdf" in content_type or resp.content[:4] == b"%PDF":
                    text, page_count = extract_pdf_bytes(resp.content)
                    fmt = "Direct PDF"
                else:
                    text, fmt, page_count = extract_clean_html(resp.text, str(resp.url), client)

                char_count = len(text)
                needs_ocr = char_count < 500

                evidence_records.append({
                    "doc_id": doc_id,
                    "tier": src["tier"],
                    "doc_type": src["doc_type"],
                    "title": src["title"],
                    "source_url": str(resp.url),
                    "publish_year": src["publish_year"],
                    "recency_bucket": classify_recency(src["publish_year"]),
                    "format": fmt,
                    "page_count": page_count,
                    "char_count": char_count,
                    "needs_ocr": needs_ocr,
                    "extracted_tables": [],
                    "clean_markdown": text,
                })
                status_tag = "NEEDS OCR" if needs_ocr else f"{char_count:,} chars ({fmt})"
                print(f"     [OK] {status_tag}")

            except Exception as e:
                print(f"     [WARN] Failed to extract {doc_id}: {e}")

    os.makedirs(OUT_DIR, exist_ok=True)
    out_json = f"{OUT_DIR}/evidence_library.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(evidence_records, f, indent=2)

    print(f"\nSaved {len(evidence_records)} clean records to: {out_json}")


if __name__ == "__main__":
    main()