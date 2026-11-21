import os
import json
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.chart import BarChart, Reference

COUNCIL_NAME = os.getenv("CCRA_COUNCIL_NAME", "Bristol City Council")
OUT_DIR = os.getenv("CCRA_OUTPUT_DIR", "output/bristol")
INPUT_JSON = f"{OUT_DIR}/evidence_library.json"
OUTPUT_XLSX = f"{OUT_DIR}/Phase1_Evidence_Audit.xlsx"


def main():
    if not os.path.exists(INPUT_JSON):
        raise FileNotFoundError(f"Missing {INPUT_JSON}. Run 'py test_phase1.py' first.")

    with open(INPUT_JSON, "r", encoding="utf-8") as f:
        records = json.load(f)

    wb = Workbook()
    ws = wb.active
    ws.title = "Phase 1 Evidence Audit"
    ws.views.sheetView[0].showGridLines = True

    # Executive Styling Palette
    navy_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    hdr_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    ok_fill = PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid")
    warn_fill = PatternFill(start_color="FEF3C7", end_color="FEF3C7", fill_type="solid")

    title_font = Font(name="Calibri", size=13, bold=True, color="FFFFFF")
    hdr_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=10, color="1E293B")
    ok_font = Font(name="Calibri", size=10, bold=True, color="166534")
    warn_font = Font(name="Calibri", size=10, bold=True, color="92400E")

    thin = Side(style="thin", color="CBD5E1")
    grid = Border(left=thin, right=thin, top=thin, bottom=thin)

    # Title Banner (Row 1)
    ws.merge_cells("A1:I1")
    ws["A1"] = f"{COUNCIL_NAME.upper()} — PHASE 1 EVIDENCE EXTRACTION & RECENCY AUDIT (2026 BASELINE)"
    ws["A1"].fill = navy_fill
    ws["A1"].font = title_font
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 30

    # Headers (Row 3)
    ws.append([])
    headers = [
        "Doc ID",
        "Tier",
        "Document Type",
        "Title",
        "Year",
        "Recency (2026)",
        "Format",
        "Extract Status",
        "Characters",
    ]
    ws.append(headers)
    ws.row_dimensions[3].height = 24

    for col in range(1, len(headers) + 1):
        c = ws.cell(row=3, column=col)
        c.fill = hdr_fill
        c.font = hdr_font
        c.border = grid
        c.alignment = Alignment(horizontal="center" if col in [5, 6, 8, 9] else "left", vertical="center")

    # Data Rows (Start Row 4)
    for idx, r in enumerate(records, start=4):
        chars = r.get("char_count", 0)
        needs_ocr = r.get("needs_ocr", False)
        status_label = "NEEDS OCR" if needs_ocr else "VERIFIED"

        ws.append([
            r.get("doc_id", ""),
            r.get("tier", ""),
            r.get("doc_type", ""),
            r.get("title", ""),
            r.get("publish_year", 0),
            r.get("recency_bucket", ""),
            r.get("format", ""),
            status_label,
            chars,
        ])
        ws.row_dimensions[idx].height = 24

        for col in range(1, len(headers) + 1):
            c = ws.cell(row=idx, column=col)
            c.font = body_font
            c.border = grid
            if idx % 2 == 1:
                c.fill = zebra_fill

            if col in [5, 6, 8]:
                c.alignment = Alignment(horizontal="center", vertical="center")
            elif col == 9:
                c.alignment = Alignment(horizontal="right", vertical="center")
                c.number_format = "#,##0"
            else:
                c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=(col == 4))

            if col == 6:
                is_recent = r.get("recency_bucket") == "1-5 yrs"
                c.fill = ok_fill if is_recent else warn_fill
                c.font = ok_font if is_recent else warn_font
            elif col == 8:
                c.fill = warn_fill if needs_ocr else ok_fill
                c.font = warn_font if needs_ocr else ok_font

    # Embedded Vertical Bar Chart Positioned Adjacent in Column K
    if records:
        chart = BarChart()
        chart.type = "col"
        chart.style = 10
        chart.title = f"{COUNCIL_NAME}: Extracted Evidence Volume by Source"
        chart.y_axis.title = "Characters Extracted"
        chart.x_axis.title = "Document ID"
        chart.legend = None
        chart.width = 18
        chart.height = 11

        data_ref = Reference(ws, min_col=9, min_row=3, max_row=3 + len(records))
        cats_ref = Reference(ws, min_col=1, min_row=4, max_row=3 + len(records))
        chart.add_data(data_ref, titles_from_data=True)
        chart.set_categories(cats_ref)
        ws.add_chart(chart, "K3")

    col_widths = [18, 12, 22, 42, 8, 15, 22, 15, 14]
    for col, w in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(col)].width = w

    ws.freeze_panes = "A4"

    os.makedirs(OUT_DIR, exist_ok=True)
    try:
        wb.save(OUTPUT_XLSX)
        print(f"Saved Excel Audit Workbook to: {OUTPUT_XLSX}")
    except PermissionError:
        fallback = f"{OUT_DIR}/Phase1_Evidence_Audit_{datetime.now().strftime('%H%M%S')}.xlsx"
        wb.save(fallback)
        print(f"Original workbook was open in Excel; saved backup to: {fallback}")


if __name__ == "__main__":
    main()