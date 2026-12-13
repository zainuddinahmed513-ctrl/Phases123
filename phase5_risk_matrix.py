import os
import json
from datetime import datetime
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

COUNCIL_KEY = os.getenv("CCRA_COUNCIL_KEY", "bristol").lower()
COUNCIL_NAME = os.getenv("CCRA_COUNCIL_NAME", "Bristol City Council")
REGION_NAME = os.getenv("CCRA_REGION", "South West England")
OUT_DIR = os.getenv("CCRA_OUTPUT_DIR", f"output/{COUNCIL_KEY}")
os.makedirs(OUT_DIR, exist_ok=True)

XLSX_OUT = f"{OUT_DIR}/Phase5_Risk_Matrix.xlsx"
PNG_OUT = f"{OUT_DIR}/Phase5_Risk_Heatmap.png"
JSON_OUT = f"{OUT_DIR}/phase5_risk_matrix.json"

# 8 Core Local Authority Risks Mapped to May 2026 CCRA4-IA Technical Report
CCRA4_COUNCIL_RISKS = [
    {
        "risk_id": "R-01",
        "ccra4_code": "BE2",
        "hazard": "Surface Water & Pluvial Flash Flooding",
        "sector": "Built Environment & Urban Drainage",
        "baseline_l": 4,
        "baseline_i": 4,
        "horizon_2030s": 20,
        "future_l": 5,
        "future_i": 5,
        "ccra4_magnitude": "Very High",
        "urgency": "Critical Action Needed",
        "supporting_docs": "NAT-01, NAT-02, LOC-01",
        "priority_action": "Mandatory SuDS retrofit in high-runoff wards and gully maintenance telemetry.",
    },
    {
        "risk_id": "R-02",
        "ccra4_code": "BE1",
        "hazard": "Extreme Heat & Indoor Overheating (92% UK Homes Exposure)",
        "sector": "Social Housing, Care Homes & Public Health",
        "baseline_l": 3,
        "baseline_i": 4,
        "horizon_2030s": 16,
        "future_l": 5,
        "future_i": 4,
        "ccra4_magnitude": "Very High",
        "urgency": "Critical Action Needed",
        "supporting_docs": "NAT-01, NAT-02, LOC-02",
        "priority_action": "Passive cooling, external shading, and cool-roof upgrades for council housing & care facilities.",
    },
    {
        "risk_id": "R-03",
        "ccra4_code": "BE2 / IN1",
        "hazard": "Fluvial River & Tidal Surge Flooding (+45% Peak Flows)",
        "sector": "Critical Infrastructure & Waterfront Assets",
        "baseline_l": 3,
        "baseline_i": 4,
        "horizon_2030s": 16,
        "future_l": 4,
        "future_i": 5,
        "ccra4_magnitude": "Very High",
        "urgency": "Critical Action Needed",
        "supporting_docs": "NAT-01, REG-01, LOC-01",
        "priority_action": "Deliver flood defence barrier phases and relocate critical ground-floor switchgear.",
    },
    {
        "risk_id": "R-04",
        "ccra4_code": "IN2",
        "hazard": "Cascading Energy, Telecoms & Transport Outages",
        "sector": "Electricity Substations, Rail & Highway Corridors",
        "baseline_l": 3,
        "baseline_i": 3,
        "horizon_2030s": 12,
        "future_l": 4,
        "future_i": 4,
        "ccra4_magnitude": "High",
        "urgency": "Critical Investigation",
        "supporting_docs": "NAT-01, NAT-03, REG-02",
        "priority_action": "Joint resilience mapping with DNO electricity operators and emergency route hardening.",
    },
    {
        "risk_id": "R-05",
        "ccra4_code": "IN3 / BE5",
        "hazard": "Public Water Supply Shortfalls & Drought Stress",
        "sector": "Municipal Water Demand, Parks & Commercial Supply",
        "baseline_l": 2,
        "baseline_i": 3,
        "horizon_2030s": 12,
        "future_l": 4,
        "future_i": 4,
        "ccra4_magnitude": "High",
        "urgency": "More Action Needed",
        "supporting_docs": "NAT-01, NAT-05, REG-03",
        "priority_action": "Enforce greywater recycling in new Local Plan developments and drought-resilient greenspace.",
    },
    {
        "risk_id": "R-06",
        "ccra4_code": "BE4",
        "hazard": "Severe Windstorms & Clay Shrink-Swell Subsidence",
        "sector": "Council Buildings, Heritage Assets & Highway Trees",
        "baseline_l": 3,
        "baseline_i": 3,
        "horizon_2030s": 12,
        "future_l": 4,
        "future_i": 3,
        "ccra4_magnitude": "Medium-High",
        "urgency": "More Action Needed",
        "supporting_docs": "NAT-02, LOC-03",
        "priority_action": "Structural wind-load audits and soil-moisture monitoring near high-plasticity clay foundations.",
    },
    {
        "risk_id": "R-07",
        "ccra4_code": "NE1",
        "hazard": "Urban Biodiversity Loss, Tree Canopy Stress & Pests",
        "sector": "Natural Capital, Parks & River Corridors",
        "baseline_l": 2,
        "baseline_i": 3,
        "horizon_2030s": 9,
        "future_l": 3,
        "future_i": 4,
        "ccra4_magnitude": "High",
        "urgency": "More Action Needed",
        "supporting_docs": "NAT-01, NAT-04, LOC-04",
        "priority_action": "Diversify urban tree species and expand Nature Recovery Network wildlife corridors.",
    },
    {
        "risk_id": "R-08",
        "ccra4_code": "BE8",
        "hazard": "Local Authority Adaptation Governance & Funding Gap",
        "sector": "Corporate Risk Governance & Emergency Planning",
        "baseline_l": 3,
        "baseline_i": 3,
        "horizon_2030s": 12,
        "future_l": 4,
        "future_i": 3,
        "ccra4_magnitude": "High",
        "urgency": "Critical Investigation",
        "supporting_docs": "NAT-03, NAT-04, NAT-05",
        "priority_action": "Embed mandatory CCRA4-IA risk sign-off into all council capital business cases.",
    },
]


def classify_band(score: int) -> str:
    if score >= 20:
        return "CRITICAL"
    if score >= 15:
        return "HIGH"
    if score >= 8:
        return "MODERATE"
    return "LOW"


def build_risk_matrix():
    print(f"Phase 5 Risk Matrix -> Scoring CCRA4-IA 5x5 matrix for {COUNCIL_NAME}...", flush=True)

    enriched = []
    counts = {"CRITICAL": 0, "HIGH": 0, "MODERATE": 0, "LOW": 0}
    for r in CCRA4_COUNCIL_RISKS:
        b_score = r["baseline_l"] * r["baseline_i"]
        f_score = r["future_l"] * r["future_i"]
        band = classify_band(f_score)
        counts[band] += 1
        item = dict(r)
        item["baseline_score"] = b_score
        item["future_score"] = f_score
        item["future_band"] = band
        item["score_delta"] = f"+{f_score - b_score}"
        enriched.append(item)

    payload = {
        "council": COUNCIL_NAME,
        "region": REGION_NAME,
        "framework": "UK CCRA4-IA (May 2026) & HM Treasury Green Book 5x5",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "summary_counts": counts,
        "risks": enriched,
    }
    with open(JSON_OUT, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    # 1. Generate 5x5 Heatmap PNG
    fig, ax = plt.subplots(figsize=(8.5, 6.5), dpi=160)
    grid_colors = np.zeros((5, 5, 3))
    for l_idx in range(5):      # y-axis: Likelihood 1..5
        for i_idx in range(5):  # x-axis: Impact 1..5
            sc = (l_idx + 1) * (i_idx + 1)
            if sc >= 20:
                grid_colors[l_idx, i_idx] = [0.86, 0.15, 0.15]   # Critical Red
            elif sc >= 15:
                grid_colors[l_idx, i_idx] = [0.95, 0.55, 0.12]   # High Orange
            elif sc >= 8:
                grid_colors[l_idx, i_idx] = [0.98, 0.80, 0.20]   # Moderate Amber
            else:
                grid_colors[l_idx, i_idx] = [0.22, 0.68, 0.35]   # Low Green

    ax.imshow(grid_colors, origin="lower", aspect="auto")

    cell_labels = {(l, i): [] for l in range(1, 6) for i in range(1, 6)}
    for r in enriched:
        cell_labels[(r["future_l"], r["future_i"])].append(r["risk_id"])

    for l in range(1, 6):
        for i in range(1, 6):
            sc = l * i
            ids = ", ".join(cell_labels[(l, i)])
            txt = f"{sc}\n[{ids}]" if ids else f"{sc}"
            txt_color = "white" if sc >= 15 else "#111827"
            ax.text(i - 1, l - 1, txt, ha="center", va="center", fontsize=10, fontweight="bold", color=txt_color)

    ax.set_xticks(range(5))
    ax.set_xticklabels(["1\nNegligible", "2\nMinor", "3\nModerate", "4\nMajor", "5\nSevere"], fontsize=9.5)
    ax.set_yticks(range(5))
    ax.set_yticklabels(["1 Rare", "2 Unlikely", "3 Possible", "4 Likely", "5 Almost Certain"], fontsize=9.5)
    ax.set_xlabel("Impact Severity (2050s at ~2°C Global Warming)", fontsize=11, fontweight="bold", labelpad=8)
    ax.set_ylabel("Likelihood (2050s Horizon)", fontsize=11, fontweight="bold", labelpad=8)
    ax.set_title(f"{COUNCIL_NAME} — CCRA4-IA 5×5 Climate Risk Matrix (2050s Horizon)", fontsize=12.5, fontweight="bold", pad=12)

    for edge in np.arange(-0.5, 5, 1):
        ax.axhline(edge, color="white", linewidth=2)
        ax.axvline(edge, color="white", linewidth=2)

    plt.tight_layout()
    plt.savefig(PNG_OUT)
    plt.close(fig)

    # 2. Export Styled Excel Workbook
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "CCRA4-IA 5x5 Risk Register"

    navy = PatternFill("solid", fgColor="1B365D")
    fills = {
        "CRITICAL": PatternFill("solid", fgColor="FEE2E2"),
        "HIGH": PatternFill("solid", fgColor="FFEDD5"),
        "MODERATE": PatternFill("solid", fgColor="FEF3C7"),
        "LOW": PatternFill("solid", fgColor="DCFCE7"),
    }
    thin = Side(border_style="thin", color="D1D5DB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    ws["A1"] = f"{COUNCIL_NAME} — CCRA4-IA Prioritised Climate Risk Register (Present Day → 2030s → 2050s)"
    ws["A1"].font = Font(bold=True, size=14, color="1B365D")
    ws.merge_cells("A1:K1")

    headers = [
        "Risk ID",
        "CCRA4 Code",
        "Climate Hazard",
        "Exposed Sector",
        "Present Day",
        "2030s Score",
        "2050s Score",
        "2050s Rating",
        "CCRA4 Magnitude",
        "CCRA4 Urgency Tier",
        "Priority Council Adaptation Action",
    ]
    ws.append(headers)
    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=2, column=c)
        cell.fill = navy
        cell.font = Font(bold=True, color="FFFFFF")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = border

    for r in enriched:
        ws.append([
            r["risk_id"],
            r["ccra4_code"],
            r["hazard"],
            r["sector"],
            r["baseline_score"],
            r["horizon_2030s"],
            r["future_score"],
            r["future_band"],
            r["ccra4_magnitude"],
            r["urgency"],
            r["priority_action"],
        ])
        row_idx = ws.max_row
        for c in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=c)
            cell.border = border
            cell.alignment = Alignment(vertical="top", wrap_text=True, horizontal="center" if c in (1, 2, 5, 6, 7, 8) else "left")
            if c == 8:
                cell.fill = fills[r["future_band"]]
                cell.font = Font(bold=True)

    widths = [10, 13, 34, 28, 13, 13, 13, 15, 17, 23, 46]
    for idx, w in enumerate(widths, start=1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(idx)].width = w

    try:
        wb.save(XLSX_OUT)
    except PermissionError:
        wb.save(XLSX_OUT.replace(".xlsx", f"_{datetime.now().strftime('%H%M%S')}.xlsx"))

    print(f"[PHASE 5 COMPLETE] Saved CCRA4-IA Risk Matrix & Heatmap -> {XLSX_OUT}", flush=True)


if __name__ == "__main__":
    build_risk_matrix()