import os
from datetime import datetime
from google import genai
from docx import Document
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from test_phase2 import hits

# 1. Generate the Exposure Analysis using Gemini
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

evidence_block = "\n\n".join(
    f"[{h.payload['doc_id']}, {h.payload['year']}, {h.payload['tier']}]: {h.payload['text']}"
    for h in hits
)

prompt = (
    "You are a Senior UK Climate Risk Consultant at Impact Consulting. Write in British English. "
    "Use an authoritative, concise consulting tone with zero AI clichés. "
    "Cite every factual claim inline using [DocID, Year, Tier].\n\n"
    "Write a clear 2-paragraph Exposure Analysis on flood risk for Bristol City Council "
    f"using ONLY the verified evidence below:\n\n{evidence_block}"
)

response = client.models.generate_content(
    model="gemini-3.8-flash",
    contents=prompt,
)

drafted_text = response.text.strip()
print("\n=== GENERATED PHASE 3 REPORT SECTION ===\n")
print(drafted_text)

# 2. Build a Clean Microsoft Word Document (.docx)
doc = Document()

# Set base font to Calibri 11pt
normal_style = doc.styles["Normal"]
normal_style.font.name = "Calibri"
normal_style.font.size = Pt(11)
normal_style.font.color.rgb = RGBColor(30, 41, 59)

# Subtitle / Tagline
tag = doc.add_paragraph()
tag_run = tag.add_run("IMPACT CONSULTING  |  UKCP18 & ISO 14091 ALIGNED PILOT")
tag_run.font.size = Pt(9)
tag_run.font.bold = True
tag_run.font.color.rgb = RGBColor(5, 150, 105)  # Emerald accent

# Main Document Title
title = doc.add_heading("Bristol City Council — Climate Change Risk Assessment", level=0)
title.runs[0].font.color.rgb = RGBColor(15, 23, 42)  # Dark Navy

meta_line = doc.add_paragraph()
meta_run = meta_line.add_run(f"Draft Deliverable  •  Generated: {datetime.now().strftime('%d %B %Y')}")
meta_run.font.size = Pt(9.5)
meta_run.font.italic = True
meta_run.font.color.rgb = RGBColor(100, 116, 139)

# Section 1: Drafted Exposure Analysis
h1 = doc.add_heading("1. Exposure Analysis: Flood Risk & Catchment Hazards", level=1)
h1.runs[0].font.color.rgb = RGBColor(15, 23, 42)

for paragraph in drafted_text.split("\n\n"):
    clean_p = paragraph.strip()
    if clean_p:
        p = doc.add_paragraph(clean_p)
        p.paragraph_format.space_after = Pt(10)
        p.paragraph_format.line_spacing = 1.15

# Section 2: Retrieved Evidence Register (Audit Trail)
h2 = doc.add_heading("2. Verified RAG Evidence Sources Used", level=1)
h2.runs[0].font.color.rgb = RGBColor(15, 23, 42)

table = doc.add_table(rows=1, cols=4)
table.style = "Table Grid"
hdr_cells = table.rows[0].cells
headers = ["Doc ID", "Tier", "Year", "Similarity Score"]

for idx, text in enumerate(headers):
    hdr_cells[idx].text = text
    run = hdr_cells[idx].paragraphs[0].runs[0]
    run.font.bold = True
    run.font.size = Pt(10)

# Deduplicate retrieved sources for the register table
seen_ids = set()
for h in hits:
    doc_id = h.payload["doc_id"]
    if doc_id not in seen_ids:
        seen_ids.add(doc_id)
        row = table.add_row().cells
        row[0].text = doc_id
        row[1].text = str(h.payload["tier"])
        row[2].text = str(h.payload["year"])
        row[3].text = f"{h.score:.2f}"

# 3. Save Word Document
os.makedirs("output", exist_ok=True)
out_path = "output/Bristol_Exposure_Analysis_Draft.docx"
doc.save(out_path)
print(f"\nSaved formatted Word deliverable to: {out_path}")