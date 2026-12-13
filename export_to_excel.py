import os
import json
from datetime import datetime
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

COUNCIL_KEY = os.getenv("CCRA_COUNCIL_KEY", "bristol").lower()
COUNCIL_NAME = os.getenv("CCRA_COUNCIL_NAME", "Bristol City Council")
OUT_DIR = os.getenv("CCRA_OUTPUT_DIR", f"output/{COUNCIL_KEY}")
os.makedirs(OUT_DIR, exist_ok=True)

LIB_PATH = f"{OUT_DIR}/evidence_library.json"
XLSX_OUT = f"{OUT_DIR}/Phase1_Evidence_Audit.xlsx"


def export_audit_workbook():
    print(f"Phase 1B Excel Export -> Generating CCRA4-IA Evidence Audit for {COUNCIL_NAME}...", flush=True)
    with open(LIB_PATH, "r", encoding="utf-8") as f:
        records = json.load(f)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "CCRA4 Evidence Audit"

    navy_fill = PatternFill("solid", fgColor="1B365D")
    green_fill = PatternFill("solid", fgColor="DCFCE7")
    amber_fill = PatternFill("solid", fgColor="FEF3C7")
    header_font = Font(bold=True, color="FFFFFF", size=11)
    thin = Side(border_style="thin", color="D1D5DB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    ws.merge_cells("A1:I1")
    ws["A1"] = f"{COUNCIL_NAME} — CCRA4-IA Statutory Evidence & Recency Audit ({datetime.now().strftime('%d %b %Y')})"
    ws["A1"].font = Font(bold=True, size=14, color="1B365D")
    ws["A1"].alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 28

    headers = [
        "Doc ID",
        "Governance Tier",
        "Publish Year",
        "CCRA4-IA Recency Gate",
        "Document Title",
        "Format",
        "HTTP Status",
        "Extracted Words",
        "Source URL",
    ]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=2, column=col_idx)
        cell.fill = navy_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border
    ws.row_dimensions[2].height = 24

    for rec in records:
        recency = rec.get("recency_status", "CCRA4-2026 Current" if int(rec.get("publish_year", 2024)) >= 2025 else "Legacy Pre-CCRA4")
        row_vals = [
            rec.get("doc_id", ""),
            rec.get("tier", ""),
            rec.get("publish_year", ""),
            recency,
            rec.get("title", ""),
            rec.get("format", "PDF"),
            rec.get("http_status", 200),
            rec.get("word_count", 0),
            (rec.get("url") or rec.get("source_url") or ""),
        ]
        ws.append(row_vals)
        r_idx = ws.max_row
        for c_idx in range(1, len(headers) + 1):
            c = ws.cell(row=r_idx, column=c_idx)
            c.border = border
            c.alignment = Alignment(vertical="top", wrap_text=(c_idx in (5, 9)))
            if c_idx == 4:
                c.fill = green_fill if "2026" in recency else amber_fill
                c.font = Font(bold=True, color="166534" if "2026" in recency else "92400E")

    col_widths = [11, 16, 13, 22, 48, 10, 13, 16, 52]
    for idx, width in enumerate(col_widths, start=1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(idx)].width = width

    try:
        wb.save(XLSX_OUT)
        print(f"[PHASE 1B EXCEL COMPLETE] Saved audit workbook -> {XLSX_OUT}", flush=True)
    except PermissionError:
        backup = XLSX_OUT.replace(".xlsx", f"_{datetime.now().strftime('%H%M%S')}.xlsx")
        wb.save(backup)
        print(f"[PHASE 1B EXCEL COMPLETE] File open in Excel; saved backup -> {backup}", flush=True)


if __name__ == "__main__":
    export_audit_workbook()
