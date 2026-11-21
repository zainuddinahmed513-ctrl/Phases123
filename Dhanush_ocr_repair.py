import os
import json
import httpx
import pymupdf  # Replaces deprecated 'fitz' import

OUT_DIR = os.getenv("CCRA_OUTPUT_DIR", "output/bristol")
LIBRARY_PATH = f"{OUT_DIR}/evidence_library.json"

# Fallback if Phase 1 saved to the root output/ folder during standalone testing
if not os.path.exists(LIBRARY_PATH) and os.path.exists("output/evidence_library.json"):
    LIBRARY_PATH = "output/evidence_library.json"

if not os.path.exists(LIBRARY_PATH):
    raise FileNotFoundError(f"Missing {LIBRARY_PATH}. Run 'py dinesh_build_seeds.py' and 'py test_phase1.py' first.")
with open(LIBRARY_PATH, "r", encoding="utf-8") as f:
    records = json.load(f)

os.makedirs("data/raw_pdfs", exist_ok=True)
headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0"}
repaired_count = 0

print(f"Dhanush's PDF & Table Audit — Inspecting {len(records)} records in {LIBRARY_PATH}...")

for doc in records:
    is_pdf_url = doc.get("source_url", "").lower().endswith(".pdf") or "/file" in doc.get("source_url", "").lower()
    if doc.get("needs_ocr") or doc.get("char_count", 0) < 500 or is_pdf_url:
        doc_id = doc["doc_id"]
        print(f"  -> Deep-parsing {doc_id}: {doc['title']}...")

        try:
            resp = httpx.get(doc["source_url"], headers=headers, follow_redirects=True, timeout=30.0)
            if resp.content[:4] != b"%PDF":
                print("     [SKIP] URL returned HTML rather than raw PDF bytes.")
                continue

            pdf_file = f"data/raw_pdfs/{doc_id}.pdf"
            with open(pdf_file, "wb") as pf:
                pf.write(resp.content)

            pdf_doc = fitz.open(pdf_file)
            text_parts = []
            tables_md = []

            for page_num, page in enumerate(pdf_doc, start=1):
                # 1. Extract structured tables as Markdown using PyMuPDF's built-in table finder
                page_tables = page.find_tables()
                for t_idx, tab in enumerate(page_tables.tables, start=1):
                    md_table = tab.to_markdown()
                    if md_table.strip():
                        tables_md.append(md_table)
                        text_parts.append(f"\n[TABLE - Page {page_num}.{t_idx}]\n{md_table}\n")

                # 2. Extract clean reading-order text
                page_text = page.get_text("text").strip()
                if page_text:
                    text_parts.append(page_text)

            pdf_doc.close()
            repaired_text = "\n\n".join(text_parts).strip()

            if len(repaired_text) > doc.get("char_count", 0):
                doc["clean_markdown"] = repaired_text
                doc["char_count"] = len(repaired_text)
                doc["extracted_tables"] = tables_md
                doc["format"] = "PDF (Deep Parsed)"
                doc["needs_ocr"] = False
                repaired_count += 1
                print(f"     [OK] Extracted {len(repaired_text):,} chars & {len(tables_md)} structured tables.")
            else:
                print(f"     [INFO] Existing text ({doc.get('char_count', 0):,} chars) already complete.")

        except Exception as e:
            print(f"     [WARN] Could not parse PDF for {doc_id}: {e}")

with open(LIBRARY_PATH, "w", encoding="utf-8") as f:
    json.dump(records, f, indent=2)

print(f"\nPDF & Table Repair Complete: Updated {repaired_count} documents in {LIBRARY_PATH}")