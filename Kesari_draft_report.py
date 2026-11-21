import os
from datetime import datetime
from google import genai
from docx import Document
from docx.shared import Pt, RGBColor
from venkateswarlu_qdrant_rag import search_evidence

COUNCIL_NAME = os.getenv("CCRA_COUNCIL_NAME", "Bristol City Council")
REGION_NAME = os.getenv("CCRA_REGION", "South West England")
OUT_DIR = os.getenv("CCRA_OUTPUT_DIR", "output/bristol")

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

SECTIONS = [
    ("1. Executive Risk Summary", f"headline climate risks UKCP18 projections flooding heat {COUNCIL_NAME}"),
    ("2. Exposure Analysis", f"physical climate hazards surface water fluvial coastal flooding heatwaves {COUNCIL_NAME}"),
    ("3. Sensitivity Assessment", f"vulnerable populations critical infrastructure hospitals transport drainage {COUNCIL_NAME}"),
    ("4. Adaptive Capacity & Governance", f"climate action plan adaptation strategy flood defences {COUNCIL_NAME}"),
]

doc = Document()
normal_style = doc.styles["Normal"]
normal_style.font.name = "Calibri"
normal_style.font.size = Pt(11)
normal_style.font.color.rgb = RGBColor(30, 41, 59)

tag = doc.add_paragraph()
tag_run = tag.add_run(f"IMPACT CONSULTING  |  ISO 14091 & UKCP18 ALIGNED  |  {REGION_NAME.upper()}")
tag_run.font.size = Pt(9)
tag_run.font.bold = True
tag_run.font.color.rgb = RGBColor(5, 150, 105)

title = doc.add_heading(f"{COUNCIL_NAME} — Climate Change Risk Assessment", level=0)
title.runs[0].font.color.rgb = RGBColor(15, 23, 42)

meta = doc.add_paragraph()
meta_run = meta.add_run(f"Draft Deliverable  •  Generated: {datetime.now().strftime('%d %B %Y')}")
meta_run.font.size = Pt(9.5)
meta_run.font.italic = True
meta_run.font.color.rgb = RGBColor(100, 116, 139)

all_used_sources = {}

for section_title, query in SECTIONS:
    print(f"Kesari's Drafting Agent -> Writing '{section_title}' for {COUNCIL_NAME}...")
    passages = search_evidence(query, top_k=5)

    for p in passages:
        all_used_sources[p["doc_id"]] = p

    evidence_block = "\n\n".join(
        f"[{p['doc_id']}, {p['year']}, {p['tier']}]: {p['text']}"
        for p in passages
    )

    prompt = (
        "You are a Senior UK Environmental Risk Consultant at Impact Consulting. Write in British English. "
        "Maintain an authoritative, concise consulting tone with zero AI clichés. "
        "Cite every factual claim inline using [DocID, Year, Tier].\n\n"
        f"Write the '{section_title}' section (250–350 words) for {COUNCIL_NAME} using ONLY the verified evidence below:\n\n"
        f"{evidence_block}"
    )

    response = client.models.generate_content(
        model="gemini-3.8-flash",
        contents=prompt,
    )

    h = doc.add_heading(section_title, level=1)
    h.runs[0].font.color.rgb = RGBColor(15, 23, 42)

    for para_text in response.text.strip().split("\n\n"):
        if para_text.strip():
            p_obj = doc.add_paragraph(para_text.strip())
            p_obj.paragraph_format.space_after = Pt(10)
            p_obj.paragraph_format.line_spacing = 1.15

# Append Verified Evidence Register Table
doc.add_page_break()
h_reg = doc.add_heading("5. Verified RAG Evidence Register", level=1)
h_reg.runs[0].font.color.rgb = RGBColor(15, 23, 42)

table = doc.add_table(rows=1, cols=4)
table.style = "Table Grid"
for idx, col_name in enumerate(["Doc ID", "Governance Tier", "Year", "Top Relevance Score"]):
    cell = table.rows[0].cells[idx]
    cell.text = col_name
    cell.paragraphs[0].runs[0].font.bold = True

for doc_id in sorted(all_used_sources.keys()):
    src = all_used_sources[doc_id]
    row = table.add_row().cells
    row[0].text = doc_id
    row[1].text = str(src["tier"])
    row[2].text = str(src["year"])
    row[3].text = f"{src['score']:.2f}"

os.makedirs(OUT_DIR, exist_ok=True)
out_docx = f"{OUT_DIR}/CCRA_Draft_Report.docx"
doc.save(out_docx)
print(f"\nSaved complete 4-section Word report to: {out_docx}")