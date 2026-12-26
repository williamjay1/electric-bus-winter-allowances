"""Run the archived analyses offline, optionally rebuilding from separate source files."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trips", action="store_true", help="rebuild interval analyses using the original Goettingen trip file")
    parser.add_argument("--monthly", action="store_true", help="rebuild the six fleet monthly comparison with separate raw inputs")
    args = parser.parse_args()
    if not __debug__ or os.environ.get("PYTHONOPTIMIZE"):
        raise RuntimeError("Run Python without optimization to keep integrity checks enabled.")
    env = os.environ.copy()
    raw = Path(env.get("CROSS_RAW", ROOT / "raw")).resolve()
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", CROSS_RAW=str(raw), S1_ROOT=str(ROOT))
    go = raw / "central" / "omniplus_lines_202312091505.csv"
    if (args.trips or args.monthly) and not go.is_file():
        raise FileNotFoundError(f"See Sources.md for the Goettingen input at {go}")
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".runtime_") as work:
        env.update(TEMP=work, TMP=work, TMPDIR=work, MONTH_OUT=work, JOBLIB_TEMP_FOLDER=work)
        def run(script, *options):
            print(f"Running {script}", flush=True)
            subprocess.run([sys.executable, "-B", str(ROOT / script), *options], cwd=ROOT, env=env, check=True)
        if args.trips:
            for name in ("primary", "paired", "summary_check", "measurement_checks", "aggregation_controls",
                         "replay", "replay_checks", "replay_scope", "benchmarks"):
                run(f"code/{name}.py")
        else:
            print("Using archived interval summaries and Goettingen reports. No raw trip reconstruction.", flush=True)
        run("code/compare_distance.py", "--months", "datasets/hamburg_months.csv", "--out", "results")
        if args.monthly:
            for name in ("other_months", "eligibility", "monthly_screen_checks"):
                run(f"code/{name}.py")
        else:
            print("Using archived monthly screening summaries. No raw monthly reconstruction.", flush=True)
        run("verify_reports.py")
        run("TRR/report_analysis.py")
        run("TRR/precision.py", *(["--check-source"] if args.trips else []))
        run("TRR/choose.py")
        run("TRR/grid_check.py")
        run("TRR/grid_all.py")
        run("TRR/ops/ops_replay.py", "--s1", ".", "--out", "TRR/ops/output",
            *(["--go", str(go)] if args.trips else []))
        run("TRR/audit.py")

if __name__ == "__main__":
    main()
