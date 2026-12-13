import os
import re
import json
from datetime import datetime
from docx import Document
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

COUNCIL_KEY = os.getenv("CCRA_COUNCIL_KEY", "bristol").lower()
COUNCIL_NAME = os.getenv("CCRA_COUNCIL_NAME", "Bristol City Council")
OUT_DIR = os.getenv("CCRA_OUTPUT_DIR", f"output/{COUNCIL_KEY}")
os.makedirs(OUT_DIR, exist_ok=True)

LIB_PATH = f"{OUT_DIR}/evidence_library.json"
DOCX_PATH = f"{OUT_DIR}/CCRA_Draft_Report.docx"
JSON_OUT = f"{OUT_DIR}/phase4_qa_audit.json"
XLSX_OUT = f"{OUT_DIR}/Phase4_QA_Audit.xlsx"

STRICT_CITE_RE = re.compile(r"\[([A-Z]{3}-\d{2}),\s*(\d{4}),\s*(National|Regional|Local)\]")
LOOSE_BRACKET_RE = re.compile(r"\[[^\]]+\]")


def run_phase4_qa():
    print(f"Phase 4 QA Gate -> Auditing inline citations for {COUNCIL_NAME}...", flush=True)
    with open(LIB_PATH, "r", encoding="utf-8") as f:
        records = json.load(f)
    truth = {r["doc_id"]: r for r in records}

    doc = Document(DOCX_PATH)
    current_section = "Introduction"
    para_logs = []
    tier_counts = {"National": 0, "Regional": 0, "Local": 0}
    total_cites = 0
    verified_cites = 0
    hallucinated_ids = 0

    for p in doc.paragraphs:
        txt = p.text.strip()
        if not txt:
            continue
        style = p.style.name if p.style else ""
        if style.startswith("Title") or txt.startswith("Region:"):
            continue
        if style.startswith("Heading 1"):
            if txt.startswith("Appendix A"):
                break
            current_section = txt
            continue

        matches = STRICT_CITE_RE.findall(txt)
        loose_tags = LOOSE_BRACKET_RE.findall(txt)
        issues = []

        if not matches:
            status = "FAIL - UNCITED CLAIM"
            issues.append("Paragraph contains zero valid [DocID, Year, Tier] citations.")
        else:
            for doc_id, yr_str, tier in matches:
                total_cites += 1
                if doc_id not in truth:
                    hallucinated_ids += 1
                    issues.append(f"Hallucinated DocID '{doc_id}' not found in evidence_library.json.")
                else:
                    verified_cites += 1
                    tier_counts[tier] = tier_counts.get(tier, 0) + 1
                    expected_yr = str(truth[doc_id].get("publish_year", ""))
                    expected_tier = truth[doc_id].get("tier", "")
                    if expected_yr and yr_str != expected_yr:
                        issues.append(f"Year mismatch for {doc_id}: cited {yr_str}, source is {expected_yr}.")
                    if expected_tier and tier != expected_tier:
                        issues.append(f"Tier mismatch for {doc_id}: cited {tier}, source is {expected_tier}.")

            if len(loose_tags) > len(matches):
                issues.append("Detected malformed square-bracket tag(s) alongside valid citations.")

            status = "WARN - METADATA/FORMAT" if issues else "PASS - VERIFIED"

        para_logs.append({
            "section": current_section,
            "status": status,
            "citation_count": len(matches),
            "issues": "; ".join(issues) if issues else "All inline citations verified against ground truth.",
            "excerpt": txt[:260] + ("..." if len(txt) > 260 else ""),
        })

    total_paras = len(para_logs)
    cited_paras = sum(1 for x in para_logs if x["citation_count"] > 0)
    coverage_pct = round((cited_paras / total_paras * 100.0), 1) if total_paras else 0.0

    audit_payload = {
        "council": COUNCIL_NAME,
        "framework": "UK CCRA4-IA (May 2026) & ISO 14091:2021",
        "audited_at": datetime.now().isoformat(timespec="seconds"),
        "metrics": {
            "total_analytical_paragraphs": total_paras,
            "cited_paragraphs": cited_paras,
            "paragraph_citation_coverage_pct": coverage_pct,
            "total_inline_citations": total_cites,
            "verified_citations": verified_cites,
            "hallucinated_doc_ids": hallucinated_ids,
            "tier_citation_breakdown": tier_counts,
        },
        "paragraph_details": para_logs,
    }

    with open(JSON_OUT, "w", encoding="utf-8") as f:
        json.dump(audit_payload, f, indent=2, ensure_ascii=False)

    # Export Two-Tab Excel Audit Workbook
    wb = openpyxl.Workbook()
    ws_sum = wb.active
    ws_sum.title = "Executive QA Summary"

    navy = PatternFill("solid", fgColor="1B365D")
    pass_fill = PatternFill("solid", fgColor="DCFCE7")
    warn_fill = PatternFill("solid", fgColor="FEF3C7")
    fail_fill = PatternFill("solid", fgColor="FEE2E2")
    thin = Side(border_style="thin", color="D1D5DB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    ws_sum["A1"] = f"{COUNCIL_NAME} — Phase 4 Deterministic Citation & Grounding QA Gate"
    ws_sum["A1"].font = Font(bold=True, size=14, color="1B365D")
    ws_sum.merge_cells("A1:D1")

    ws_sum.append(["QA Governance Metric", "Measured Value", "Target Benchmark", "Gate Status"])
    for c in range(1, 5):
        cell = ws_sum.cell(row=2, column=c)
        cell.fill = navy
        cell.font = Font(bold=True, color="FFFFFF")
        cell.border = border

    kpi_rows = [
        ("Analytical Paragraphs Audited", total_paras, ">= 12 paragraphs", "PASS" if total_paras >= 12 else "WARN"),
        ("Paragraph Citation Coverage (%)", f"{coverage_pct}%", "100.0%", "PASS" if coverage_pct == 100.0 else "FAIL"),
        ("Total Inline Citations Verified", f"{verified_cites} / {total_cites}", "100% Match", "PASS" if verified_cites == total_cites else "WARN"),
        ("Hallucinated DocIDs Detected", hallucinated_ids, "0 Hallucinations", "PASS" if hallucinated_ids == 0 else "FAIL"),
        ("National Tier Citations (CCRA4-IA)", tier_counts["National"], ">= 4 citations", "PASS" if tier_counts["National"] >= 4 else "WARN"),
        ("Regional Tier Citations", tier_counts["Regional"], ">= 2 citations", "PASS" if tier_counts["Regional"] >= 2 else "WARN"),
        ("Local Council Tier Citations", tier_counts["Local"], ">= 2 citations", "PASS" if tier_counts["Local"] >= 2 else "WARN"),
    ]
    for metric, val, bench, gate in kpi_rows:
        ws_sum.append([metric, val, bench, gate])
        r = ws_sum.max_row
        for c in range(1, 5):
            cell = ws_sum.cell(row=r, column=c)
            cell.border = border
            if c == 4:
                cell.fill = pass_fill if gate == "PASS" else (warn_fill if gate == "WARN" else fail_fill)
                cell.font = Font(bold=True)

    for idx, w in enumerate([38, 22, 22, 16], start=1):
        ws_sum.column_dimensions[openpyxl.utils.get_column_letter(idx)].width = w

    ws_log = wb.create_sheet("Paragraph Audit Log")
    ws_log.append(["Section", "Gate Status", "Valid Tags", "Audit Findings", "Paragraph Excerpt"])
    for c in range(1, 6):
        cell = ws_log.cell(row=1, column=c)
        cell.fill = navy
        cell.font = Font(bold=True, color="FFFFFF")
        cell.border = border

    for item in para_logs:
        ws_log.append([item["section"], item["status"], item["citation_count"], item["issues"], item["excerpt"]])
        r = ws_log.max_row
        for c in range(1, 6):
            cell = ws_log.cell(row=r, column=c)
            cell.border = border
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if c == 2:
                cell.fill = pass_fill if "PASS" in item["status"] else (warn_fill if "WARN" in item["status"] else fail_fill)
                cell.font = Font(bold=True)

    for idx, w in enumerate([34, 24, 12, 42, 65], start=1):
        ws_log.column_dimensions[openpyxl.utils.get_column_letter(idx)].width = w

    try:
        wb.save(XLSX_OUT)
    except PermissionError:
        wb.save(XLSX_OUT.replace(".xlsx", f"_{datetime.now().strftime('%H%M%S')}.xlsx"))

    print(f"[PHASE 4 COMPLETE] Coverage: {coverage_pct}% | Hallucinations: {hallucinated_ids} -> {XLSX_OUT}", flush=True)


if __name__ == "__main__":
    run_phase4_qa()