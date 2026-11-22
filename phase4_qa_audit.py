import os
import re
import json
from datetime import datetime
from docx import Document
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

COUNCIL_NAME = os.getenv("CCRA_COUNCIL_NAME", "Bristol City Council")
OUT_DIR = os.getenv("CCRA_OUTPUT_DIR", "output/bristol")
os.makedirs(OUT_DIR, exist_ok=True)

DOCX_PATH = f"{OUT_DIR}/CCRA_Draft_Report.docx"
LIB_PATH = f"{OUT_DIR}/evidence_library.json"
QA_JSON_PATH = f"{OUT_DIR}/phase4_qa_audit.json"
QA_XLSX_PATH = f"{OUT_DIR}/Phase4_QA_Audit.xlsx"

# Matches inline citations formatted as [NAT-01, 2022, National]
CITATION_PATTERN = re.compile(r"\[([A-Z]{3}-\d{2}),\s*(\d{4}),\s*(National|Regional|Local)\]")
LOOSE_BRACKET_PATTERN = re.compile(r"\[([A-Z]{2,4}-\d{1,3}[^\]]*)\]")


def run_qa_audit():
    if not os.path.exists(DOCX_PATH):
        raise FileNotFoundError(f"Missing draft report: {DOCX_PATH}. Run Kesari_draft_report.py first.")
    if not os.path.exists(LIB_PATH):
        raise FileNotFoundError(f"Missing evidence library: {LIB_PATH}. Run Phase 1 first.")

    # 1. Load ground-truth evidence library
    with open(LIB_PATH, "r", encoding="utf-8") as f:
        library_records = json.load(f)
    ground_truth = {rec["doc_id"]: rec for rec in library_records}

    # 2. Parse Word document paragraphs by section
    doc = Document(DOCX_PATH)
    current_section = "Header / Preamble"
    paragraph_audits = []
    tier_counts = {"National": 0, "Regional": 0, "Local": 0}
    cited_doc_ids = set()

    total_citations = 0
    verified_citations = 0
    metadata_mismatches = 0
    hallucinated_ids = 0

    for p in doc.paragraphs:
        text = p.text.strip()
        if not text:
            continue

        style_name = p.style.name if p.style else ""
        if style_name.startswith("Heading 1"):
            current_section = text
            continue
        if style_name.startswith("Title") or "ISO 14091 Aligned" in text:
            continue
        if current_section.startswith("Appendix A"):
            break

        # Find strict and malformed citations in paragraph
        strict_matches = CITATION_PATTERN.findall(text)
        loose_matches = LOOSE_BRACKET_PATTERN.findall(text)

        para_issues = []
        para_verified = []

        if len(loose_matches) > len(strict_matches):
            para_issues.append("Malformed bracket format detected")

        for doc_id, cited_year, cited_tier in strict_matches:
            total_citations += 1
            cited_doc_ids.add(doc_id)

            if doc_id not in ground_truth:
                hallucinated_ids += 1
                para_issues.append(f"Hallucinated DocID: {doc_id}")
                continue

            truth = ground_truth[doc_id]
            truth_year = str(truth.get("publish_year", ""))
            truth_tier = str(truth.get("tier", ""))

            if cited_year != truth_year or cited_tier.lower() != truth_tier.lower():
                metadata_mismatches += 1
                para_issues.append(
                    f"Metadata mismatch on {doc_id}: cited ({cited_year}, {cited_tier}) vs library ({truth_year}, {truth_tier})"
                )
            else:
                verified_citations += 1
                tier_counts[truth_tier] = tier_counts.get(truth_tier, 0) + 1
                para_verified.append(f"[{doc_id}, {cited_year}, {cited_tier}]")

        if not strict_matches:
            status = "FAIL - UNCITED CLAIM"
            para_issues.append("Analytical paragraph contains zero inline citations")
        elif para_issues:
            status = "WARN - METADATA/FORMAT"
        else:
            status = "PASS - VERIFIED"

        paragraph_audits.append(
            {
                "section": current_section,
                "status": status,
                "citation_count": len(strict_matches),
                "verified_citations": ", ".join(para_verified) if para_verified else "None",
                "issues": "; ".join(para_issues) if para_issues else "None",
                "excerpt": text[:160] + ("..." if len(text) > 160 else ""),
            }
        )

    total_paras = len(paragraph_audits)
    cited_paras = sum(1 for item in paragraph_audits if item["citation_count"] > 0)
    citation_coverage_pct = round((cited_paras / total_paras) * 100, 1) if total_paras else 0.0
    verification_accuracy_pct = (
        round((verified_citations / total_citations) * 100, 1) if total_citations else 0.0
    )

    # 3. Save structured JSON audit summary
    audit_summary = {
        "council": COUNCIL_NAME,
        "audit_timestamp": datetime.now().isoformat(timespec="seconds"),
        "metrics": {
            "total_analytical_paragraphs": total_paras,
            "cited_paragraphs": cited_paras,
            "paragraph_citation_coverage_pct": citation_coverage_pct,
            "total_inline_citations": total_citations,
            "verified_citations": verified_citations,
            "verification_accuracy_pct": verification_accuracy_pct,
            "hallucinated_doc_ids": hallucinated_ids,
            "metadata_mismatches": metadata_mismatches,
            "unique_sources_cited": len(cited_doc_ids),
            "total_library_sources": len(ground_truth),
            "tier_citation_breakdown": tier_counts,
        },
        "paragraph_details": paragraph_audits,
    }

    with open(QA_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(audit_summary, f, indent=2, ensure_ascii=False)

    # 4. Build styled Excel QA Workbook
    wb = openpyxl.Workbook()
    ws_sum = wb.active
    ws_sum.title = "Executive QA Summary"

    navy_fill = PatternFill("solid", fgColor="1B365D")
    sub_fill = PatternFill("solid", fgColor="E8EEF5")
    pass_fill = PatternFill("solid", fgColor="D9EAD3")
    warn_fill = PatternFill("solid", fgColor="FFF2CC")
    fail_fill = PatternFill("solid", fgColor="F4CCCC")
    white_bold = Font(bold=True, color="FFFFFF", size=11)
    bold_font = Font(bold=True, size=10)
    thin_border = Border(
        left=Side(style="thin", color="D0D7DE"),
        right=Side(style="thin", color="D0D7DE"),
        top=Side(style="thin", color="D0D7DE"),
        bottom=Side(style="thin", color="D0D7DE"),
    )

    ws_sum["A1"] = f"{COUNCIL_NAME} — Phase 4 Citation & Grounding QA Audit"
    ws_sum["A1"].font = Font(bold=True, size=14, color="1B365D")
    ws_sum["A2"] = f"Audited Deliverable: {DOCX_PATH} | Generated: {datetime.now().strftime('%d %b %Y %H:%M')}"
    ws_sum["A2"].font = Font(italic=True, size=9, color="555555")

    ws_sum.append([])
    ws_sum.append(["QA Governance Metric", "Measured Value", "Audit Gate Status"])
    for cell in ws_sum[4]:
        cell.fill = navy_fill
        cell.font = white_bold
        cell.alignment = Alignment(horizontal="left", vertical="center")

    summary_rows = [
        ("Paragraph Citation Coverage", f"{citation_coverage_pct}% ({cited_paras}/{total_paras} paragraphs)", "PASS" if citation_coverage_pct >= 90 else "REVIEW"),
        ("Citation Grounding Accuracy", f"{verification_accuracy_pct}% ({verified_citations}/{total_citations} verified)", "PASS" if hallucinated_ids == 0 else "FAIL"),
        ("Hallucinated DocIDs Detected", hallucinated_ids, "PASS" if hallucinated_ids == 0 else "FAIL"),
        ("Year / Tier Metadata Mismatches", metadata_mismatches, "PASS" if metadata_mismatches == 0 else "WARN"),
        ("Unique Evidence Sources Cited", f"{len(cited_doc_ids)} of {len(ground_truth)} seed documents", "PASS"),
        ("National Tier Citations", tier_counts.get("National", 0), "VERIFIED"),
        ("Regional Tier Citations", tier_counts.get("Regional", 0), "VERIFIED"),
        ("Local Council Tier Citations", tier_counts.get("Local", 0), "VERIFIED"),
    ]

    for row_idx, (metric, val, gate) in enumerate(summary_rows, start=5):
        ws_sum.cell(row=row_idx, column=1, value=metric).font = bold_font
        ws_sum.cell(row=row_idx, column=2, value=val)
        gate_cell = ws_sum.cell(row=row_idx, column=3, value=gate)
        gate_cell.font = bold_font
        gate_cell.alignment = Alignment(horizontal="center")
        gate_cell.fill = pass_fill if gate in ("PASS", "VERIFIED") else (warn_fill if gate in ("WARN", "REVIEW") else fail_fill)
        for col_i in range(1, 4):
            ws_sum.cell(row=row_idx, column=col_i).border = thin_border

    ws_sum.column_dimensions["A"].width = 36
    ws_sum.column_dimensions["B"].width = 34
    ws_sum.column_dimensions["C"].width = 18

    # Sheet 2: Paragraph-by-Paragraph Audit Trail
    ws_det = wb.create_sheet("Paragraph Audit Log")
    headers = ["Section", "QA Status", "Citations", "Verified Tags", "Audit Findings", "Paragraph Excerpt"]
    ws_det.append(headers)
    for cell in ws_det[1]:
        cell.fill = navy_fill
        cell.font = white_bold

    for r_idx, item in enumerate(paragraph_audits, start=2):
        ws_det.cell(row=r_idx, column=1, value=item["section"])
        st_cell = ws_det.cell(row=r_idx, column=2, value=item["status"])
        st_cell.font = bold_font
        st_cell.fill = (
            pass_fill if item["status"].startswith("PASS")
            else (warn_fill if item["status"].startswith("WARN") else fail_fill)
        )
        ws_det.cell(row=r_idx, column=3, value=item["citation_count"]).alignment = Alignment(horizontal="center")
        ws_det.cell(row=r_idx, column=4, value=item["verified_citations"])
        ws_det.cell(row=r_idx, column=5, value=item["issues"])
        ws_det.cell(row=r_idx, column=6, value=item["excerpt"])
        for c_i in range(1, 7):
            ws_det.cell(row=r_idx, column=c_i).border = thin_border
            ws_det.cell(row=r_idx, column=c_i).alignment = Alignment(wrap_text=True, vertical="top")

    col_widths = {"A": 32, "B": 22, "C": 12, "D": 30, "E": 34, "F": 55}
    for col_letter, width in col_widths.items():
        ws_det.column_dimensions[col_letter].width = width

    try:
        wb.save(QA_XLSX_PATH)
        saved_xlsx = QA_XLSX_PATH
    except PermissionError:
        saved_xlsx = f"{OUT_DIR}/Phase4_QA_Audit_{datetime.now().strftime('%H%M%S')}.xlsx"
        wb.save(saved_xlsx)

    print(
        f"[PHASE 4 QA COMPLETE] Coverage: {citation_coverage_pct}% | "
        f"Verified Citations: {verified_citations}/{total_citations} | "
        f"Hallucinated IDs: {hallucinated_ids}",
        flush=True,
    )
    print(f"Saved JSON audit -> {QA_JSON_PATH}", flush=True)
    print(f"Saved Excel workbook -> {saved_xlsx}", flush=True)


if __name__ == "__main__":
    run_qa_audit()