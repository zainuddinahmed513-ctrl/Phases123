import os
import json
import httpx

COUNCIL_KEY = os.getenv("CCRA_COUNCIL_KEY", "bristol").lower()
SEEDS_PATH = os.getenv("CCRA_SEEDS_PATH", f"data/{COUNCIL_KEY}_15_seeds.json")

BRISTOL_SEEDS = [
    # National (5)
    {"doc_id": "NAT-CCC-CCRA3-01", "tier": "National", "doc_type": "Statutory Guidance", "publish_year": 2021, "title": "Independent Assessment of UK Climate Risk (CCRA3)", "url": "https://www.theccc.org.uk/publication/independent-assessment-of-uk-climate-risk/"},
    {"doc_id": "NAT-DEFRA-NAP3-02", "tier": "National", "doc_type": "Statutory Guidance", "publish_year": 2023, "title": "Third National Adaptation Programme (NAP3)", "url": "https://www.gov.uk/government/publications/third-national-adaptation-programme-nap3"},
    {"doc_id": "NAT-MET-UKCP18-03", "tier": "National", "doc_type": "Live Database / Portal", "publish_year": 2022, "title": "Met Office UKCP18 Climate Projections Portal", "url": "https://www.metoffice.gov.uk/research/approach/collaboration/ukcp"},
    {"doc_id": "NAT-EA-FCERM-04", "tier": "National", "doc_type": "Statutory Guidance", "publish_year": 2020, "title": "National Flood and Coastal Erosion Risk Management Strategy", "url": "https://www.gov.uk/government/publications/national-flood-and-coastal-erosion-risk-management-strategy-for-england--2"},
    {"doc_id": "NAT-UKHSA-HEAT-05", "tier": "National", "doc_type": "Research Paper", "publish_year": 2024, "title": "Adverse Weather and Health Plan", "url": "https://www.gov.uk/government/publications/adverse-weather-and-health-plan"},
    # Regional (4)
    {"doc_id": "REG-EA-SEVERN-06", "tier": "Regional", "doc_type": "Statutory Guidance", "publish_year": 2022, "title": "Severn River Basin District Flood Risk Management Plan", "url": "https://www.gov.uk/government/publications/severn-river-basin-district-flood-risk-management-plan"},
    {"doc_id": "REG-WECA-CLIMATE-07", "tier": "Regional", "doc_type": "Strategy Document", "publish_year": 2022, "title": "West of England Climate and Ecological Strategy", "url": "https://www.westofengland-ca.gov.uk/what-we-do/environment/climate-and-ecological-strategy/"},
    {"doc_id": "REG-EA-ESTUARY-08", "tier": "Regional", "doc_type": "Strategy Document", "publish_year": 2021, "title": "Severn Estuary Flood Risk Management Strategy", "url": "https://www.gov.uk/government/publications/severn-estuary-flood-risk-management-strategy"},
    {"doc_id": "REG-SW-CLIMATE-09", "tier": "Regional", "doc_type": "Research Paper", "publish_year": 2021, "title": "Climate Change Risk Assessment for South West England", "url": "https://www.climatesouthwest.org/"},
    # Local (6)
    {"doc_id": "LOC-BRS-STRATEGY-10", "tier": "Local", "doc_type": "Strategy Document", "publish_year": 2020, "title": "Bristol One City Climate Strategy", "url": "https://www.bristolonecity.com/climate/"},
    {"doc_id": "LOC-BRS-FLOOD-11", "tier": "Local", "doc_type": "Live Database / Portal", "publish_year": 2024, "title": "Bristol Flooding and Drainage Guidance", "url": "https://www.bristol.gov.uk/residents/streets-travel/flooding-and-drainage"},
    {"doc_id": "LOC-BRS-LFRMS-12", "tier": "Local", "doc_type": "Strategy Document", "publish_year": 2018, "title": "Bristol Local Flood Risk Management Strategy", "url": "https://www.bristol.gov.uk/council/policies-plans-and-strategies/environment-and-sustainability/local-flood-risk-management-strategy"},
    {"doc_id": "LOC-BRS-ASEA-13", "tier": "Local", "doc_type": "Strategy Document", "publish_year": 2023, "title": "Avonmouth Severnside Enterprise Area Flood Defence Project", "url": "https://www.bristol.gov.uk/council/major-projects-in-bristol/avonmouth-severnside-enterprise-area-ecology-mitigation-and-flood-defence-project"},
    {"doc_id": "LOC-BRS-PFRA-14", "tier": "Local", "doc_type": "Strategy Document", "publish_year": 2017, "title": "Bristol Preliminary Flood Risk Assessment (PDF)", "url": "https://www.bristol.gov.uk/files/documents/2565-preliminary-flood-risk-assessment-2017/file"},
    {"doc_id": "LOC-BRS-PLAN-15", "tier": "Local", "doc_type": "Statutory Guidance", "publish_year": 2023, "title": "Bristol Local Plan Review and Climate Resilience Policies", "url": "https://www.bristol.gov.uk/residents/planning-and-building-regulations/planning-policy-and-guidance/local-plan/local-plan-review"},
]

# If manchester_15_seeds.json already exists on disk, verify it; otherwise use BRISTOL_SEEDS
if os.path.exists(SEEDS_PATH) and COUNCIL_KEY != "bristol":
    with open(SEEDS_PATH, "r", encoding="utf-8") as f:
        candidate_sources = json.load(f)
else:
    candidate_sources = BRISTOL_SEEDS

headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0"}
verified_sources = []

print(f"Dinesh's URL Audit ({COUNCIL_KEY.upper()}) — Checking {len(candidate_sources)} links...")
for src in candidate_sources:
    try:
        r = httpx.head(src["url"], headers=headers, follow_redirects=True, timeout=12.0)
        if r.status_code in (403, 405):
            r = httpx.get(src["url"], headers=headers, follow_redirects=True, timeout=12.0)
        if r.status_code < 400:
            src["url"] = str(r.url)
            verified_sources.append(src)
            print(f"  [PASS] {src['doc_id']} -> HTTP {r.status_code}")
        else:
            print(f"  [FAIL] {src['doc_id']} -> HTTP {r.status_code}")
    except Exception as e:
        print(f"  [ERROR] {src['doc_id']} -> {e}")

os.makedirs("data", exist_ok=True)
with open(SEEDS_PATH, "w", encoding="utf-8") as f:
    json.dump(verified_sources, f, indent=2)

print(f"\nSaved {len(verified_sources)} verified seeds to {SEEDS_PATH}")