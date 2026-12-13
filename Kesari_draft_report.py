import os
import re
import json
import time

if not os.getenv("GEMINI_API_KEY") and os.path.exists(".env"):
    with open(".env", "r", encoding="utf-8") as _f:
        for _line in _f:
            clean_line = _line.lstrip("\ufeff").strip()
            if clean_line.startswith("GEMINI_API_KEY="):
                os.environ["GEMINI_API_KEY"] = clean_line.split("=", 1)[1].strip().strip('"').strip("'")

from google import genai
from qdrant_client import QdrantClient
from docx import Document
from docx.shared import Pt, RGBColor

COUNCIL_KEY = os.getenv("CCRA_COUNCIL_KEY", "bristol").lower()
COUNCIL_NAME = os.getenv("CCRA_COUNCIL_NAME", "Bristol City Council")
REGION_NAME = os.getenv("CCRA_REGION", "South West England")
OUT_DIR = os.getenv("CCRA_OUTPUT_DIR", f"output/{COUNCIL_KEY}")
os.makedirs(OUT_DIR, exist_ok=True)

LIB_PATH = f"{OUT_DIR}/evidence_library.json"
QDRANT_PATH = f"data/qdrant_db_{COUNCIL_KEY}"
COLLECTION_NAME = f"ccra4_{COUNCIL_KEY}_evidence"
DOCX_OUT = f"{OUT_DIR}/CCRA_Draft_Report.docx"

REPORT_SECTIONS = [
    (
        "1. Executive Summary & CCRA4-IA Statutory Context",
        f"Summarise {COUNCIL_NAME} climate risk exposure under the May 2026 UK CCRA4-IA Technical Report (41 risks, 2 opportunities), near-term 2030s and 2050s (2°C global warming) baselines, and local authority adaptation duties.",
    ),
    (
        "2. Built Environment, Overheating (BE1) & Flood Risk (BE2) Analysis",
        f"Analyse indoor overheating (BE1), surface water, river, and coastal flood risk (BE2), and storm/subsidence hazards (BE4) across {COUNCIL_NAME} wards and vulnerable communities.",
    ),
    (
        "3. Infrastructure Interdependencies, Water Scarcity & Health Cascades",
        f"Evaluate cascading risks across {REGION_NAME} energy substations, transport corridors, public health services, and mid-century water supply deficits.",
    ),
    (
        "4. CCRA4 Urgency Classification & Local Adaptation Action Plan",
        f"Prioritise council interventions using CCRA4-IA urgency tiers ('Critical Action Needed', 'Critical Investigation', 'More Action Needed') across Present Day, 2030s, and 2050s horizons.",
    ),
]


def get_available_models() -> list[str]:
    preferred = ["gemini-3.8-flash", "gemini-3.8-pro", "gemini-2.5-flash-lite", "gemini-2.0-flash"]
    try:
        client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
        live = [
            m.name.replace("models/", "")
            for m in client.models.list()
            if "generateContent" in getattr(m, "supported_actions", [])
            and "gemini" in m.name.lower()
            and "embedding" not in m.name.lower()
        ]
        ordered = [m for m in preferred if m in live]
        extras = [m for m in live if m not in ordered and ("flash" in m or "pro" in m)]
        return (ordered + extras)[:5] or preferred
    except Exception:
        return preferred


def retrieve_all_section_contexts() -> list[str]:
    """Single-batch query embedding + Qdrant top-6 retrieval per report section."""
    queries = [q for _, q in REPORT_SECTIONS]
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    emb_res = client.models.embed_content(model="gemini-embedding-001", contents=queries)
    q_vecs = [e.values for e in emb_res.embeddings]

    qclient = QdrantClient(path=QDRANT_PATH)
    contexts = []
    for vec in q_vecs:
        hits = qclient.query_points(collection_name=COLLECTION_NAME, query=vec, limit=6).points
        blocks = []
        for h in hits:
            p = h.payload
            blocks.append(
                f"[{p['doc_id']}, {p['publish_year']}, {p['tier']}] ({p['title']}): {p['text'][:750]}"
            )
        contexts.append("\n\n".join(blocks))
    qclient.close()
    return contexts


def draft_section_with_retry(title: str, objective: str, context: str, valid_ids: list[str]) -> str:
    prompt = f"""You are a lead UK climate adaptation consultant writing a statutory ISO 14091:2021 Climate Change Risk Assessment for {COUNCIL_NAME} ({REGION_NAME}), aligned with the May 2026 UK CCRA4-IA Technical Report.

SECTION TITLE: {title}
OBJECTIVE: {objective}

STRICT RULES:
1. Write exactly 3 substantive analytical paragraphs in formal UK English.
2. Every single paragraph MUST contain at least one inline citation formatted strictly as [DocID, Year, Tier] (for example: [NAT-01, 2026, National] or [LOC-01, 2025, Local]).
3. Use ONLY DocIDs from this verified list: {valid_ids}. Never invent a DocID, year, or tier.
4. Reference CCRA4-IA frameworks accurately: 41 risks & 2 opportunities, Present Day / 2030s / 2050s (2°C) near-term horizons, Very High magnitude band, and urgency categories ('Critical Action Needed', 'Critical Investigation', 'More Action Needed', 'Sustain Current Action').
5. Output plain paragraphs separated by blank lines (no markdown headers, no bullet lists).

VERIFIED EVIDENCE PASSAGES:
{context}
"""
    for model_name in get_available_models():
        for attempt in range(2):
            try:
                client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
                res = client.models.generate_content(model=model_name, contents=prompt)
                text = res.text.strip()
                if text:
                    return text
            except Exception as e:
                if attempt == 0:
                    print(f"     [RETRY] {model_name} busy ({type(e).__name__}); retrying in 3s...", flush=True)
                    time.sleep(3)
                else:
                    print(f"     [NEXT MODEL] Switching from {model_name}...", flush=True)
    raise RuntimeError(f"All Gemini models unavailable for section: {title}")


def run_phase3_drafting():
    print(f"Phase 3 Drafting -> Generating CCRA4-IA ISO 14091 Report for {COUNCIL_NAME}...", flush=True)
    with open(LIB_PATH, "r", encoding="utf-8") as f:
        records = json.load(f)
    valid_ids = [r["doc_id"] for r in records]

    contexts = retrieve_all_section_contexts()

    doc = Document()
    title_p = doc.add_heading(f"{COUNCIL_NAME} — Climate Change Risk Assessment (CCRA4-IA Aligned)", level=0)
    title_p.runs[0].font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
    sub_p = doc.add_paragraph(
        f"Region: {REGION_NAME} | Standard: ISO 14091:2021 & UK CCC CCRA4-IA Technical Report (May 2026)"
    )
    sub_p.runs[0].italic = True

    for (sec_title, sec_obj), ctx in zip(REPORT_SECTIONS, contexts):
        print(f"  -> Drafting: {sec_title}...", flush=True)
        h1 = doc.add_heading(sec_title, level=1)
        h1.runs[0].font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

        body = draft_section_with_retry(sec_title, sec_obj, ctx, valid_ids)
        for para in [p.strip() for p in body.split("\n\n") if p.strip()]:
            p_run = doc.add_paragraph(para).runs[0]
            p_run.font.size = Pt(11)

    # Appendix A: Verified Three-Tier Evidence Register
    app_h = doc.add_heading("Appendix A: Verified CCRA4-IA Three-Tier Evidence Register", level=1)
    app_h.runs[0].font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    table = doc.add_table(rows=1, cols=5)
    table.style = "Table Grid"
    hdrs = ["Doc ID", "Tier", "Year", "Document Title", "Statutory Source URL"]
    for i, h_txt in enumerate(hdrs):
        table.rows[0].cells[i].text = h_txt

    for rec in records:
        row = table.add_row().cells
        row[0].text = rec["doc_id"]
        row[1].text = rec["tier"]
        row[2].text = str(rec["publish_year"])
        row[3].text = rec["title"]
        row[4].text = (rec.get("url") or rec.get("source_url") or "")

    doc.save(DOCX_OUT)
    print(f"[PHASE 3 COMPLETE] Saved CCRA4-IA Word Report -> {DOCX_OUT}", flush=True)


if __name__ == "__main__":
    run_phase3_drafting()
