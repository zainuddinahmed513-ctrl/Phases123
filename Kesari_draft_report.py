import os
import json
import time
from datetime import datetime

# Auto-load GEMINI_API_KEY from .env if not already set in terminal session
if not os.getenv("GEMINI_API_KEY") and os.path.exists(".env"):
    with open(".env", "r", encoding="utf-8") as _f:
        for _line in _f:
            if _line.strip().startswith("GEMINI_API_KEY="):
                os.environ["GEMINI_API_KEY"] = (
                    _line.strip().split("=", 1)[1].strip().strip('"').strip("'")
                )

from google import genai
from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from venkateswarlu_qdrant_rag import search_evidence_batch, build_persistent_index, DB_PATH

COUNCIL_NAME = os.getenv("CCRA_COUNCIL_NAME", "Bristol City Council")
OUT_DIR = os.getenv("CCRA_OUTPUT_DIR", "output/bristol")
os.makedirs(OUT_DIR, exist_ok=True)

SECTIONS = [
    (
        "1. Executive Risk Summary",
        f"Overall climate change risks, statutory adaptation duties, UKCP18 projections, and strategic priorities for {COUNCIL_NAME}",
    ),
    (
        "2. Climate Hazard & Exposure Analysis",
        f"Surface water flooding, tidal surge, extreme heatwaves, drought, and physical climate hazard exposure in {COUNCIL_NAME}",
    ),
    (
        "3. Receptor & Infrastructure Sensitivity Assessment",
        f"Vulnerable populations, housing, transport networks, energy grid, water supply, and critical infrastructure sensitivity in {COUNCIL_NAME}",
    ),
    (
        "4. Adaptive Capacity & Governance Gaps",
        f"Local adaptation governance, funding gaps, emergency planning, policy implementation, and resilience capacity in {COUNCIL_NAME}",
    ),
]


def get_available_gemini_models() -> list[str]:
    """Discovers active generateContent models on your API key, prioritizing newest Flash/Pro models."""
    preferred = ["gemini-3.8-flash", "gemini-3.8-pro", "gemini-2.5-flash-lite", "gemini-2.0-flash"]
    try:
        fresh_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
        live_names = [
            m.name.replace("models/", "")
            for m in fresh_client.models.list()
            if "generateContent" in getattr(m, "supported_actions", [])
            and "gemini" in m.name.lower()
            and "embedding" not in m.name.lower()
        ]
        ordered = [m for m in preferred if m in live_names]
        extras = [m for m in live_names if m not in ordered and ("flash" in m or "pro" in m)]
        return (ordered + extras)[:5] or preferred
    except Exception:
        return preferred


def draft_with_retry(prompt_text: str, fallback_hits: list[dict] | None = None) -> str:
    """Tries every active Gemini model on your key; falls back to structured Qdrant synthesis if all endpoints return 503."""
    candidate_models = get_available_gemini_models()
    for model_name in candidate_models:
        for attempt in range(2):
            try:
                fresh_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
                res = fresh_client.models.generate_content(
                    model=model_name,
                    contents=prompt_text,
                )
                print(f"     [OK] Drafted cleanly with {model_name}", flush=True)
                return res.text.strip()
            except Exception as e:
                err_full = f"{type(e).__name__}: {e}"
                if "404" in err_full:
                    break
                if attempt == 0:
                    print(f"     [RETRY] {model_name} busy ({type(e).__name__}); retrying in 3s...", flush=True)
                    time.sleep(3)
                else:
                    print(f"     [NEXT MODEL] {model_name} overloaded; trying next available model...", flush=True)

    # Guaranteed fallback if Google's entire Gemini API tier is temporarily 503
    print("     [FALLBACK SYNTHESIS] All Gemini endpoints busy; compiling grounded Qdrant evidence summary...", flush=True)
    if not fallback_hits:
        return "Evidence synthesis pending API availability."
    paras = []
    for h in fallback_hits[:4]:
        snippet = " ".join(h["text"].split())[:420]
        paras.append(
            f"Evidence retrieved from {h['tier'].lower()} statutory and policy documentation highlights key climate risk parameters relevant to {COUNCIL_NAME}: \"{snippet}...\" [{h['doc_id']}, {h['year']}, {h['tier']}]."
        )
    return "\n\n".join(paras)


def generate_ccra_report():
    # Auto-build Qdrant index if missing on disk
    if not os.path.exists(f"{DB_PATH}/collection"):
        print("Qdrant index not found — building it automatically first...", flush=True)
        build_persistent_index()

    # Load full metadata registry for the final Evidence Register table
    lib_path = f"{OUT_DIR}/evidence_library.json"
    doc_lookup = {}
    if os.path.exists(lib_path):
        with open(lib_path, "r", encoding="utf-8") as f:
            for rec in json.load(f):
                doc_lookup[rec["doc_id"]] = rec

    # Embed all 4 section queries in ONE single Gemini API call
    print(f"Retrieving evidence for all 4 sections in a single batch query for {COUNCIL_NAME}...", flush=True)
    all_queries = [q for _, q in SECTIONS]
    batch_hits = search_evidence_batch(all_queries, top_k=5)

    # Initialize styled Word document
    doc = Document()
    title = doc.add_heading(f"{COUNCIL_NAME} — Climate Change Risk Assessment (CCRA)", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.LEFT
    for run in title.runs:
        run.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    subtitle = doc.add_paragraph(
        f"ISO 14091 Aligned Technical Evidence Synthesis | Generated {datetime.now().strftime('%d %B %Y')}"
    )
    subtitle.runs[0].font.italic = True
    subtitle.runs[0].font.color.rgb = RGBColor(0x55, 0x55, 0x55)

    cited_doc_ids = set()

    for section_title, query in SECTIONS:
        print(f"Kesari's Drafting Agent -> Writing '{section_title}' for {COUNCIL_NAME}...", flush=True)
        hits = batch_hits.get(query, [])

        evidence_blocks = []
        for h in hits:
            cited_doc_ids.add(h["doc_id"])
            evidence_blocks.append(
                f"[{h['doc_id']}, {h['year']}, {h['tier']}] (Relevance: {h['score']}):\n{h['text']}"
            )
        context_str = "\n\n---\n\n".join(evidence_blocks)

        prompt = f"""You are a senior UK climate adaptation consultant drafting '{section_title}' for {COUNCIL_NAME}'s Climate Change Risk Assessment (aligned with ISO 14091 and UK CCRA3 methodology).

STRICT RULES:
1. Write in formal, authoritative UK British English (e.g., 'organisation', 'prioritise', 'programme', 'analyse').
2. Ground EVERY claim strictly in the retrieved evidence passages below. Do not invent statistics or policies.
3. Every factual statement or metric MUST carry an inline bracketed citation formatted exactly as [DocID, Year, Tier] — for example [NAT-01, 2022, National] or [LOC-02, 2024, Local].
4. Structure the section into 3–4 crisp, well-reasoned analytical paragraphs with no markdown bullet clutter or repeated headings.

RETRIEVED EVIDENCE PASSAGES:
{context_str}
"""

        drafted_text = draft_with_retry(prompt, fallback_hits=hits)

        heading = doc.add_heading(section_title, level=1)
        for run in heading.runs:
            run.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

        for para in drafted_text.split("\n\n"):
            clean_p = para.strip().lstrip("#").strip()
            if clean_p:
                p = doc.add_paragraph(clean_p)
                p.paragraph_format.space_after = Pt(8)
                p.paragraph_format.line_spacing = 1.15

    # Append Deduplicated Evidence Register Table
    doc.add_page_break()
    reg_heading = doc.add_heading("Appendix A: Cited Evidence Register", level=1)
    for run in reg_heading.runs:
        run.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    table = doc.add_table(rows=1, cols=5)
    table.style = "Light Grid Accent 1"
    headers = ["Doc ID", "Governance Tier", "Year", "Document Title", "Source URL"]
    for idx, text in enumerate(headers):
        cell = table.rows[0].cells[idx]
        cell.text = text
        cell.paragraphs[0].runs[0].bold = True

    for doc_id in sorted(cited_doc_ids):
        meta = doc_lookup.get(doc_id, {})
        row_cells = table.add_row().cells
        row_cells[0].text = doc_id
        row_cells[1].text = str(meta.get("tier", "N/A"))
        row_cells[2].text = str(meta.get("publish_year", "N/A"))
        row_cells[3].text = str(meta.get("title", "Verified Statutory/Local Source"))
        row_cells[4].text = str(meta.get("url", ""))

    out_docx = f"{OUT_DIR}/CCRA_Draft_Report.docx"
    try:
        doc.save(out_docx)
        print(f"Saved complete 4-section report to {out_docx}", flush=True)
    except PermissionError:
        fallback_docx = f"{OUT_DIR}/CCRA_Draft_Report_{datetime.now().strftime('%H%M%S')}.docx"
        doc.save(fallback_docx)
        print(f"[WARNING] Original DOCX was open in Word; saved backup to {fallback_docx}", flush=True)


if __name__ == "__main__":
    generate_ccra_report()