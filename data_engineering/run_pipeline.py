"""Jalanin seluruh pipeline data: generate -> ETL -> features -> validate.

    python data_engineering/run_pipeline.py            # seed default 42
    python data_engineering/run_pipeline.py --seed 7   # dataset sintetis versi lain
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
seed = sys.argv[sys.argv.index("--seed") + 1] if "--seed" in sys.argv else "42"
steps = [
    ["render_catalog_md.py"],
    ["generate_synthetic.py", "--seed", seed],
    ["etl_clean.py"],
    ["build_features.py"],
    ["validate.py"],
]
for s in steps:
    print(f"\n=== {s[0]} ===", flush=True)
    r = subprocess.run([sys.executable, str(HERE / "scripts" / s[0]), *s[1:]])
    if r.returncode:
        sys.exit(r.returncode)
print("\nPipeline selesai ✅")
