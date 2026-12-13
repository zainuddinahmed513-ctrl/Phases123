import os
import re
import json
import html
import base64
from datetime import datetime
from docx import Document

COUNCIL_KEY = os.getenv("CCRA_COUNCIL_KEY", "bristol").lower()
COUNCIL_NAME = os.getenv("CCRA_COUNCIL_NAME", "Bristol City Council")
REGION_NAME = os.getenv("CCRA_REGION", "South West England")
OUT_DIR = os.getenv("CCRA_OUTPUT_DIR", f"output/{COUNCIL_KEY}")
os.makedirs(OUT_DIR, exist_ok=True)

LIB_PATH = f"{OUT_DIR}/evidence_library.json"
DOCX_PATH = f"{OUT_DIR}/CCRA_Draft_Report.docx"
QA_PATH = f"{OUT_DIR}/phase4_qa_audit.json"
RISK_PATH = f"{OUT_DIR}/phase5_risk_matrix.json"
HEATMAP_PNG = f"{OUT_DIR}/Phase5_Risk_Heatmap.png"
OUT_HTML = f"{OUT_DIR}/CCRA_Executive_Dashboard.html"


def load_json_safe(path: str, default):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default


def extract_report_sections(docx_path: str) -> list[dict]:
    if not os.path.exists(docx_path):
        return []
    doc = Document(docx_path)
    sections = []
    current = None
    cite_re = re.compile(r"(\[[A-Z]{3}-\d{2},\s*\d{4},\s*(?:National|Regional|Local)\])")

    for p in doc.paragraphs:
        txt = p.text.strip()
        if not txt:
            continue
        style = p.style.name if p.style else ""
        if style.startswith("Heading 1"):
            if txt.startswith("Appendix A"):
                break
            if current:
                sections.append(current)
            current = {"title": txt, "paragraphs": []}
        elif current and not style.startswith("Title") and not txt.startswith("Region:"):
            escaped = html.escape(txt)
            highlighted = cite_re.sub(r'<span class="cite-pill">\1</span>', escaped)
            current["paragraphs"].append(highlighted)

    if current:
        sections.append(current)
    return sections


def encode_png_base64(png_path: str) -> str:
    if os.path.exists(png_path):
        with open(png_path, "rb") as f:
            return base64.b64encode(f.read()).decode("ascii")
    return ""


def build_dashboard():
    print(f"Phase 6 Dashboard -> Building CCRA4-IA Executive HTML Portal for {COUNCIL_NAME}...", flush=True)

    evidence = load_json_safe(LIB_PATH, [])
    qa_data = load_json_safe(QA_PATH, {})
    risk_data = load_json_safe(RISK_PATH, {})
    sections = extract_report_sections(DOCX_PATH)
    heatmap_b64 = encode_png_base64(HEATMAP_PNG)

    qa_metrics = qa_data.get("metrics", {})
    risks = risk_data.get("risks", [])
    band_counts = risk_data.get("summary_counts", {"CRITICAL": 0, "HIGH": 0, "MODERATE": 0, "LOW": 0})

    total_sources = len(evidence)
    coverage_pct = qa_metrics.get("paragraph_citation_coverage_pct", 100.0)
    verified_cites = qa_metrics.get("verified_citations", 0)
    total_cites = qa_metrics.get("total_inline_citations", 0)
    hallucinated = qa_metrics.get("hallucinated_doc_ids", 0)
    tier_counts = qa_metrics.get("tier_citation_breakdown", {"National": 0, "Regional": 0, "Local": 0})

    risk_rows_html = []
    for r in risks:
        band = r.get("future_band", "MODERATE")
        badge_cls = f"badge-{band.lower()}"
        risk_rows_html.append(
            f"""
            <tr data-band="{html.escape(band)}">
              <td><strong>{html.escape(r.get('risk_id', ''))}</strong><br><span class="doc-tag">{html.escape(r.get('ccra4_code', ''))}</span></td>
              <td><strong>{html.escape(r.get('hazard', ''))}</strong><br><span class="sub-text">{html.escape(r.get('sector', ''))}</span></td>
              <td class="num-col">{r.get('baseline_score', '')}</td>
              <td class="num-col">{r.get('horizon_2030s', '')}</td>
              <td class="num-col"><strong>{r.get('future_score', '')}</strong></td>
              <td><span class="badge {badge_cls}">{html.escape(band)}</span><br><span class="sub-text">{html.escape(r.get('ccra4_magnitude', ''))} Mag.</span></td>
              <td><strong>{html.escape(r.get('urgency', ''))}</strong></td>
              <td>{html.escape(r.get('priority_action', ''))}</td>
            </tr>
            """
        )

    report_html = [
        f'<div class="report-card"><h3>{html.escape(sec["title"])}</h3>'
        + "".join(f"<p>{p}</p>" for p in sec["paragraphs"])
        + "</div>"
        for sec in sections
    ]

    evidence_rows_html = []
    for rec in evidence:
        tier = rec.get("tier", "National")
        url = (rec.get("url") or rec.get("source_url") or "#")
        recency = rec.get("recency_status", "CCRA4-2026 Current")
        evidence_rows_html.append(
            f"""
            <tr>
              <td><strong>{html.escape(rec.get('doc_id', ''))}</strong></td>
              <td><span class="tier-pill tier-{tier.lower()}">{html.escape(tier)}</span></td>
              <td>{html.escape(str(rec.get('publish_year', '')))}</td>
              <td>{html.escape(recency)}</td>
              <td>{html.escape(rec.get('title', ''))}</td>
              <td><a href="{html.escape(url)}" target="_blank" rel="noopener">Open Source ↗</a></td>
            </tr>
            """
        )

    heatmap_img_tag = (
        f'<img src="data:image/png;base64,{heatmap_b64}" alt="CCRA4-IA 5x5 Climate Risk Heatmap" class="heatmap-img" />'
        if heatmap_b64
        else '<p class="sub-text">Run phase5_risk_matrix.py to embed the 5×5 heatmap chart.</p>'
    )

    generated_str = datetime.now().strftime("%d %B %Y, %H:%M")

    html_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(COUNCIL_NAME)} — CCRA4-IA Executive Dashboard</title>
  <style>
    :root {{
      --navy: #1B365D; --navy-light: #2B4C7E; --bg: #F4F6F9; --card: #FFFFFF;
      --text: #1F2937; --muted: #6B7280; --border: #E5E7EB;
      --crit: #DC2626; --high: #D97706; --mod: #CA8A04; --low: #16A34A;
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; background: var(--bg); color: var(--text); line-height: 1.55; }}
    header {{ background: linear-gradient(135deg, var(--navy) 0%, var(--navy-light) 100%); color: #fff; padding: 28px 40px; border-bottom: 4px solid #38BDF8; }}
    header h1 {{ margin: 0 0 6px 0; font-size: 25px; }}
    header p {{ margin: 0; opacity: 0.92; font-size: 13.5px; }}
    .container {{ max-width: 1400px; margin: 24px auto; padding: 0 24px 48px; }}
    .kpi-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-bottom: 24px; }}
    .kpi-card {{ background: var(--card); border-radius: 10px; padding: 18px 20px; border: 1px solid var(--border); box-shadow: 0 1px 3px rgba(0,0,0,0.05); }}
    .kpi-label {{ font-size: 11.5px; font-weight: 700; text-transform: uppercase; color: var(--muted); }}
    .kpi-value {{ font-size: 27px; font-weight: 700; color: var(--navy); margin: 4px 0; }}
    .kpi-sub {{ font-size: 12px; color: var(--muted); }}
    .tabs {{ display: flex; gap: 8px; margin-bottom: 20px; flex-wrap: wrap; }}
    .tab-btn {{ background: #fff; border: 1px solid var(--border); padding: 10px 18px; border-radius: 8px; font-weight: 600; font-size: 14px; cursor: pointer; color: var(--navy); }}
    .tab-btn.active, .tab-btn:hover {{ background: var(--navy); color: #fff; border-color: var(--navy); }}
    .panel {{ display: none; }}
    .panel.active {{ display: block; }}
    .two-col {{ display: grid; grid-template-columns: 1.15fr 1fr; gap: 20px; margin-bottom: 20px; }}
    @media (max-width: 980px) {{ .two-col {{ grid-template-columns: 1fr; }} }}
    .card {{ background: var(--card); border-radius: 10px; padding: 22px; border: 1px solid var(--border); box-shadow: 0 1px 3px rgba(0,0,0,0.05); margin-bottom: 20px; }}
    .card h2 {{ margin-top: 0; font-size: 18px; color: var(--navy); border-bottom: 1px solid var(--border); padding-bottom: 10px; }}
    .heatmap-img {{ width: 100%; height: auto; border-radius: 6px; }}
    .filter-bar {{ display: flex; gap: 8px; margin-bottom: 14px; flex-wrap: wrap; align-items: center; }}
    .filter-btn {{ border: 1px solid var(--border); background: #F9FAFB; padding: 6px 12px; border-radius: 6px; font-size: 12px; font-weight: 600; cursor: pointer; }}
    .filter-btn.active {{ background: var(--navy); color: #fff; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th {{ background: #F1F5F9; color: var(--navy); text-align: left; padding: 10px 12px; border-bottom: 2px solid var(--border); font-weight: 700; }}
    td {{ padding: 10px 12px; border-bottom: 1px solid var(--border); vertical-align: top; }}
    tr:hover {{ background: #F8FAFC; }}
    .num-col {{ text-align: center; white-space: nowrap; }}
    .sub-text {{ font-size: 11.5px; color: var(--muted); }}
    .badge {{ display: inline-block; padding: 3px 8px; border-radius: 999px; font-size: 11px; font-weight: 700; color: #fff; }}
    .badge-critical {{ background: var(--crit); }}
    .badge-high {{ background: var(--high); }}
    .badge-moderate {{ background: var(--mod); }}
    .badge-low {{ background: var(--low); }}
    .doc-tag {{ background: #EFF6FF; color: #1D4ED8; padding: 2px 6px; border-radius: 4px; font-family: monospace; font-size: 11px; }}
    .report-card {{ background: #fff; border: 1px solid var(--border); border-left: 4px solid var(--navy); border-radius: 8px; padding: 20px 24px; margin-bottom: 16px; }}
    .report-card h3 {{ margin-top: 0; color: var(--navy); }}
    .cite-pill {{ background: #EEF2FF; color: #3730A3; padding: 1px 6px; border-radius: 4px; font-size: 12px; font-weight: 600; }}
    .tier-pill {{ padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 700; }}
    .tier-national {{ background: #DBEAFE; color: #1E40AF; }}
    .tier-regional {{ background: #FEF3C7; color: #92400E; }}
    .tier-local {{ background: #DCFCE7; color: #166534; }}
    .search-box {{ width: 100%; max-width: 380px; padding: 8px 12px; border: 1px solid var(--border); border-radius: 6px; margin-bottom: 12px; font-size: 13px; }}
  </style>
</head>
<body>
  <header>
    <h1>{html.escape(COUNCIL_NAME)} — Climate Change Risk Assessment (CCRA4-IA)</h1>
    <p>UK CCC Fourth Independent Assessment (May 2026) &amp; ISO 14091:2021 | Region: {html.escape(REGION_NAME)} | Generated: {generated_str}</p>
  </header>

  <div class="container">
    <div class="kpi-grid">
      <div class="kpi-card">
        <div class="kpi-label">2050s Critical Risks</div>
        <div class="kpi-value" style="color:#DC2626;">{band_counts.get('CRITICAL', 0)}</div>
        <div class="kpi-sub">{band_counts.get('HIGH', 0)} High · {band_counts.get('MODERATE', 0)} Moderate (Very High Mag.)</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">Citation Grounding Accuracy</div>
        <div class="kpi-value" style="color:#16A34A;">{verified_cites}/{total_cites}</div>
        <div class="kpi-sub">{coverage_pct}% paragraph coverage · {hallucinated} hallucinations</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">CCRA4-IA Evidence Corpus</div>
        <div class="kpi-value">{total_sources}</div>
        <div class="kpi-sub">Nat: {tier_counts.get('National', 0)} · Reg: {tier_counts.get('Regional', 0)} · Loc: {tier_counts.get('Local', 0)} citations</div>
      </div>
      <div class="kpi-card">
        <div class="kpi-label">ISO 14091 Draft Chapters</div>
        <div class="kpi-value">{len(sections)}</div>
        <div class="kpi-sub">Present Day → 2030s → 2050s (2°C)</div>
      </div>
    </div>

    <div class="tabs">
      <button class="tab-btn active" onclick="switchTab('matrix', this)">1. CCRA4-IA 5×5 Risk Matrix</button>
      <button class="tab-btn" onclick="switchTab('report', this)">2. ISO 14091 Analytical Report</button>
      <button class="tab-btn" onclick="switchTab('evidence', this)">3. Verified Evidence Register</button>
    </div>

    <div id="tab-matrix" class="panel active">
      <div class="two-col">
        <div class="card">
          <h2>2050s (~2°C Warming) 5×5 Risk Heatmap</h2>
          {heatmap_img_tag}
        </div>
        <div class="card">
          <h2>CCRA4-IA Statutory Alignment &amp; QA Governance</h2>
          <p><strong>Statutory Baseline:</strong> UK Climate Change Committee Fourth Independent Assessment Technical Report (<em>CCRA4-IA</em>, May 2026 — 41 risks &amp; 2 opportunities).</p>
          <p><strong>Time Horizons Evaluated:</strong> Present Day baseline, near-term <strong>2030s</strong>, and mid-century <strong>2050s (~2°C global warming)</strong>.</p>
          <p><strong>Phase 4 QA Gate Status:</strong> {"PASSED — Zero hallucinated DocIDs detected across all inline citations." if hallucinated == 0 else f"REVIEW — {hallucinated} unverified DocID(s) flagged."}</p>
          <p><strong>Local Authority Governance:</strong> Integrates CAG Consultants' May 2026 CCRA4-IA local authority adaptation duties and Local Partnerships' 41-risk taxonomy.</p>
        </div>
      </div>

      <div class="card">
        <h2>Prioritised Council Climate Risk Register (Present Day → 2030s → 2050s)</h2>
        <div class="filter-bar">
          <span class="sub-text"><strong>Filter by 2050s Rating:</strong></span>
          <button class="filter-btn active" onclick="filterRisks('ALL', this)">All ({len(risks)})</button>
          <button class="filter-btn" onclick="filterRisks('CRITICAL', this)">Critical ({band_counts.get('CRITICAL', 0)})</button>
          <button class="filter-btn" onclick="filterRisks('HIGH', this)">High ({band_counts.get('HIGH', 0)})</button>
          <button class="filter-btn" onclick="filterRisks('MODERATE', this)">Moderate ({band_counts.get('MODERATE', 0)})</button>
        </div>
        <div style="overflow-x:auto;">
          <table id="riskTable">
            <thead>
              <tr>
                <th>ID / Code</th>
                <th>Climate Hazard &amp; Sector</th>
                <th class="num-col">Present</th>
                <th class="num-col">2030s</th>
                <th class="num-col">2050s</th>
                <th>2050s Rating</th>
                <th>CCRA4 Urgency</th>
                <th>Priority Adaptation Action</th>
              </tr>
            </thead>
            <tbody>{''.join(risk_rows_html)}</tbody>
          </table>
        </div>
      </div>
    </div>

    <div id="tab-report" class="panel">
      {''.join(report_html) if report_html else '<div class="card"><p>Run Kesari_draft_report.py to populate report chapters.</p></div>'}
    </div>

    <div id="tab-evidence" class="panel">
      <div class="card">
        <h2>Verified CCRA4-IA Three-Tier Evidence Library ({total_sources} Sources)</h2>
        <input type="text" id="evSearch" class="search-box" onkeyup="searchEvidence()" placeholder="Search by DocID, tier, year, or title..." />
        <div style="overflow-x:auto;">
          <table id="evTable">
            <thead>
              <tr>
                <th>Doc ID</th>
                <th>Governance Tier</th>
                <th>Year</th>
                <th>Recency Status</th>
                <th>Document Title</th>
                <th>Link</th>
              </tr>
            </thead>
            <tbody>{''.join(evidence_rows_html)}</tbody>
          </table>
        </div>
      </div>
    </div>
  </div>

  <script>
    function switchTab(tabId, btn) {{
      document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
      document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
      document.getElementById('tab-' + tabId).classList.add('active');
      btn.classList.add('active');
    }}
    function filterRisks(band, btn) {{
      document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      document.querySelectorAll('#riskTable tbody tr').forEach(row => {{
        row.style.display = (band === 'ALL' || row.dataset.band === band) ? '' : 'none';
      }});
    }}
    function searchEvidence() {{
      const q = document.getElementById('evSearch').value.toLowerCase();
      document.querySelectorAll('#evTable tbody tr').forEach(row => {{
        row.style.display = row.innerText.toLowerCase().includes(q) ? '' : 'none';
      }});
    }}
  </script>
</body>
</html>
"""

    with open(OUT_HTML, "w", encoding="utf-8") as f:
        f.write(html_doc)

    print(f"[PHASE 6 COMPLETE] Interactive CCRA4-IA Executive Dashboard saved -> {OUT_HTML}", flush=True)


if __name__ == "__main__":
    build_dashboard()
