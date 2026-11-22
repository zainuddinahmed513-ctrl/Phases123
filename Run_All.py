import os
import sys
import time
import argparse
import subprocess
from pathlib import Path

# Automatically load GEMINI_API_KEY from .env (with zero external dependencies required)
if not os.getenv("GEMINI_API_KEY") and os.path.exists(".env"):
    with open(".env", "r", encoding="utf-8") as _f:
        for _line in _f:
            if _line.strip().startswith("GEMINI_API_KEY="):
                os.environ["GEMINI_API_KEY"] = (
                    _line.strip().split("=", 1)[1].strip().strip('"').strip("'")
                )

COUNCIL_CONFIGS = {
    "bristol": {
        "name": "Bristol City Council",
        "region": "South West England",
        "seeds_file": "data/bristol_15_seeds.json",
        "output_dir": "output/bristol",
    },
    "manchester": {
        "name": "Manchester City Council",
        "region": "North West England",
        "seeds_file": "data/manchester_15_seeds.json",
        "output_dir": "output/manchester",
    },
}

# Complete End-to-End Team Workflow (Phases 1 through 6)
PIPELINE_STEPS = [
    ("Step 1 (Dinesh)", "Multi-Tier URL Discovery & Link Verification", "dinesh_build_seeds.py"),
    ("Step 2a (Zainuddin)", "Web & PDF Extraction + Metadata Tagging", "test_phase1.py"),
    ("Step 2b (Zainuddin)", "Excel Audit Workbook & Chart Export", "export_to_excel.py"),
    ("Step 3 (Dhanush)", "Scanned PDF OCR & HTML Table Repair", "Dhanush_ocr_repair.py"),
    ("Step 4 (Venkateswarlu)", "Persistent Qdrant Hybrid Vector & BM25 Indexing", "venkateswarlu_qdrant_rag.py"),
    ("Step 5 (Kesari)", "Gemini 3.8 Flash 4-Section Report Drafting", "Kesari_draft_report.py"),
    ("Step 6 (Phase 4 QA)", "Citation & Hallucination Audit Gate", "phase4_qa_audit.py"),
    ("Step 7 (Phase 5 Viz)", "5x5 Green Book Climate Risk Matrix", "phase5_risk_matrix.py"),
    ("Step 8 (Phase 6 Web)", "Interactive HTML Executive Dashboard", "phase6_web_dashboard.py"),
]


def main():
    parser = argparse.ArgumentParser(description="Run the 6-Phase UK Council CCRA Pipeline.")
    parser.add_argument(
        "--council",
        type=str,
        default="bristol",
        choices=list(COUNCIL_CONFIGS.keys()),
        help="Target UK council pilot to run (default: bristol)",
    )
    parser.add_argument(
        "--start-step",
        type=int,
        default=1,
        help="Optional: start from step N (e.g., --start-step 5 to run Kesari + Phase 4 QA only)",
    )
    parser.add_argument(
        "--up-to-step",
        type=int,
        default=len(PIPELINE_STEPS),
        help="Optional: stop after step N (e.g., --up-to-step 6 to run Phases 1-4)",
    )
    args = parser.parse_args()

    # Verify GEMINI_API_KEY is configured before running
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or "paste-your" in api_key:
        print("\n[ERROR] GEMINI_API_KEY is missing or still set to a placeholder.")
        print("Fix: Add your key to a '.env' file (GEMINI_API_KEY=AIzaSy...) or run:")
        print('     $env:GEMINI_API_KEY="AIzaSy-your-actual-key"')
        sys.exit(1)

    cfg = COUNCIL_CONFIGS[args.council]
    os.makedirs(cfg["output_dir"], exist_ok=True)

    # Pass council context and API key to all child scripts
    run_env = os.environ.copy()
    run_env["GEMINI_API_KEY"] = api_key
    run_env["CCRA_COUNCIL_KEY"] = args.council
    run_env["CCRA_COUNCIL_NAME"] = cfg["name"]
    run_env["CCRA_REGION"] = cfg["region"]
    run_env["CCRA_SEEDS_PATH"] = cfg["seeds_file"]
    run_env["CCRA_OUTPUT_DIR"] = cfg["output_dir"]

    steps_to_run = PIPELINE_STEPS[args.start_step - 1 : args.up_to_step]
    start_all = time.time()

    print("=" * 74)
    print(f"  UK COUNCIL CCRA PIPELINE — {cfg['name'].upper()} ({cfg['region']})")
    print(f"  Seeds: {cfg['seeds_file']}  |  Output: {cfg['output_dir']}/")
    print(f"  Range: Step {args.start_step} to Step {args.up_to_step}")
    print("=" * 74)

    for idx, (owner, label, script) in enumerate(steps_to_run, start=args.start_step):
        if not Path(script).exists():
            print(f"\n[ERROR] Missing script '{script}'. Ensure all team files are in this directory.")
            sys.exit(1)

        print(f"\n[{idx}/{args.up_to_step}] {owner} — {label}")
        print(f"      Executing: py {script}")
        print("-" * 74)

        t0 = time.time()
        res = subprocess.run([sys.executable, script], env=run_env, check=False)
        elapsed = time.time() - t0

        if res.returncode != 0:
            print("-" * 74)
            print(f"[FAILED] {owner} ({script}) exited with code {res.returncode} after {elapsed:.1f}s.")
            sys.exit(res.returncode)

        print("-" * 74)
        print(f"[SUCCESS] {owner} completed in {elapsed:.1f}s")

    print("\n" + "=" * 74)
    print(f"  ALL {len(steps_to_run)} STAGES COMPLETED IN {time.time() - start_all:.1f}s")
    print(f"  Deliverables saved in: {cfg['output_dir']}/")
    print("=" * 74)


if __name__ == "__main__":
    main()