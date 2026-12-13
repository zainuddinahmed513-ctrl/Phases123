import os
import sys
import time
import argparse
import subprocess
from datetime import datetime

# 1. Auto-load GEMINI_API_KEY from .env (with UTF-8 BOM safety for Windows/PowerShell)
if not os.getenv("GEMINI_API_KEY") and os.path.exists(".env"):
    with open(".env", "r", encoding="utf-8") as _f:
        for _line in _f:
            clean_line = _line.lstrip("\ufeff").strip()
            if clean_line.startswith("GEMINI_API_KEY="):
                os.environ["GEMINI_API_KEY"] = (
                    clean_line.split("=", 1)[1].strip().strip('"').strip("'")
                )

# 2. Pre-configured UK Local Authority Profiles (add any new council here)
COUNCIL_PROFILES = {
    "bristol": {
        "name": "Bristol City Council",
        "region": "South West England",
        "seeds": "data/bristol_15_seeds.json",
    },
    "manchester": {
        "name": "Manchester City Council",
        "region": "North West England",
        "seeds": "data/manchester_15_seeds.json",
    },
}

# 3. Complete 8-Step Modular CCRA4-IA Assembly Line
PIPELINE_STEPS = [
    ("Step 1 (Dinesh)", "CCRA4-IA Evidence Search & URL Verification", "dinesh_build_seeds.py"),
    ("Step 2a (Zainuddin)", "Web & PDF Extraction + CCRA4 Recency Tagging", "test_phase1.py"),
    ("Step 2b (Zainuddin)", "Excel Evidence Audit Workbook & Charts", "export_to_excel.py"),
    ("Step 3 (Dhanush)", "Scanned PDF OCR & HTML Table Repair", "Dhanush_ocr_repair.py"),
    ("Step 4 (Venkateswarlu)", "Persistent Qdrant CCRA4 Horizon & Risk Indexing", "venkateswarlu_qdrant_rag.py"),
    ("Step 5 (Kesari)", "Gemini CCRA4-IA 4-Section Report Drafting", "Kesari_draft_report.py"),
    ("Step 6 (Phase 4 QA)", "Deterministic Citation & Hallucination Audit Gate", "phase4_qa_audit.py"),
    ("Step 7 (Phase 5 Viz)", "5x5 Green Book / CCRA4 Climate Risk Matrix", "phase5_risk_matrix.py"),
    ("Step 8 (Phase 6 Web)", "Interactive HTML Executive Dashboard", "phase6_web_dashboard.py"),
]


def validate_api_key() -> bool:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key or "your-actual-key" in key or "PASTE_YOUR" in key:
        print("\n[ERROR] GEMINI_API_KEY is missing or still set to a placeholder.", flush=True)
        print("Fix: Add your key to a '.env' file (GEMINI_API_KEY=AIzaSy...) or run:", flush=True)
        print('     $env:GEMINI_API_KEY="AIzaSy-your-actual-key"\n', flush=True)
        return False
    return True


def main():
    parser = argparse.ArgumentParser(
        description="Automated UK Council CCRA4-IA Pipeline Orchestrator (Phases 1-6)"
    )
    parser.add_argument(
        "--council",
        type=str,
        default="bristol",
        help="Council key (e.g., bristol, manchester, leeds). Default: bristol",
    )
    parser.add_argument(
        "--region",
        type=str,
        default=None,
        help="Optional UK region override (e.g., 'Yorkshire and the Humber')",
    )
    parser.add_argument(
        "--start-step",
        type=int,
        default=1,
        help="1-based step index to start from (1 to 9). Default: 1",
    )
    parser.add_argument(
        "--up-to-step",
        type=int,
        default=len(PIPELINE_STEPS),
        help=f"1-based step index to stop after (1 to {len(PIPELINE_STEPS)}). Default: {len(PIPELINE_STEPS)}",
    )
    args = parser.parse_args()

    council_key = args.council.strip().lower()
    profile = COUNCIL_PROFILES.get(
        council_key,
        {
            "name": f"{council_key.title()} City Council",
            "region": args.region or "England",
            "seeds": f"data/{council_key}_15_seeds.json",
        },
    )
    if args.region:
        profile["region"] = args.region

    out_dir = f"output/{council_key}"
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs("data", exist_ok=True)

    # Export standardized environment context for all child modules
    child_env = os.environ.copy()
    child_env["CCRA_COUNCIL_KEY"] = council_key
    child_env["CCRA_COUNCIL_NAME"] = profile["name"]
    child_env["CCRA_REGION"] = profile["region"]
    child_env["CCRA_SEEDS_PATH"] = profile["seeds"]
    child_env["CCRA_OUTPUT_DIR"] = out_dir

    print("=" * 72, flush=True)
    print(f"UK COUNCIL CCRA4-IA AUTOMATED PIPELINE | {profile['name'].upper()}", flush=True)
    print(f"Region: {profile['region']} | Output Folder: {out_dir}/", flush=True)
    print(f"Steps Scheduled: {args.start_step} -> {args.up_to_step} | Started: {datetime.now().strftime('%H:%M:%S')}", flush=True)
    print("=" * 72, flush=True)

    # Steps 4, 5, 7 require Gemini API calls
    needs_gemini = any(s in range(args.start_step, args.up_to_step + 1) for s in (5, 6, 8))
    if needs_gemini and not validate_api_key():
        sys.exit(1)

    pipeline_start = time.time()

    for idx, (owner_label, desc, script_name) in enumerate(PIPELINE_STEPS, start=1):
        if idx < args.start_step or idx > args.up_to_step:
            continue

        print(f"\n[{idx}/{len(PIPELINE_STEPS)}] {owner_label}: {desc} ({script_name})", flush=True)
        print("-" * 72, flush=True)

        if not os.path.exists(script_name):
            print(f"[SKIP] Script '{script_name}' not found in project root.", flush=True)
            continue

        step_start = time.time()
        result = subprocess.run([sys.executable, script_name], env=child_env)
        elapsed = time.time() - step_start

        if result.returncode != 0:
            print(f"\n[HALTED] {script_name} failed with exit code {result.returncode} after {elapsed:.1f}s.", flush=True)
            sys.exit(result.returncode)

        print(f"[OK] Completed {script_name} in {elapsed:.1f}s.", flush=True)

    total_elapsed = time.time() - pipeline_start
    print("\n" + "=" * 72, flush=True)
    print(f"PIPELINE COMPLETE for {profile['name']} in {total_elapsed:.1f}s!", flush=True)
    print(f"All deliverables saved inside: {os.path.abspath(out_dir)}", flush=True)
    print("=" * 72 + "\n", flush=True)


if __name__ == "__main__":
    main()
