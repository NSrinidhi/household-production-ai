"""Run with Python 3.10+ from any directory. No model calls."""

from pathlib import Path
import os, hashlib, shutil, subprocess, sys, tempfile, urllib.request

base = Path(__file__).resolve().parent
raw = base.parent / "data" / "raw" / "benchmarks"
sources = {
    "sum.zip": (
        "https://github.com/AllenDowney/pdt-atus/releases/download/data-2026-12-08/atussum-0325.zip",
        "a33499aa7b74e855ec2727e8007931dd0de469507acc05ead4af32831b1d4d68",
    ),
    "codes": (
        "https://raw.githubusercontent.com/AllenDowney/pdt-atus/3fe0c1070b038e05ee4d71bc27b5215dc5a1aeed/metadata/code_lists.jsonl",
        "e22110242f6dd6cfd59da12e28875f1cccadfc6cee913096d51d1903350171ed",
    ),
    "atlas.zip": (
        "https://ai.google/economy/atlas/embed-report-2026/atlas2026/data/atlas_v1_public_data.zip",
        "e6f53da0c3ecab9fb0ee6084ae8d1927f7987e40a10331338005a1419bc2bf81",
    ),
}
raw.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
    wd = Path(tmp) / "work"
    wd.mkdir()
    out = wd.parent / "outputs"
    out.mkdir()
    for name, (url, sha) in sources.items():
        path = raw / name
        if not path.exists():
            urllib.request.urlretrieve(url, wd / name)
            path = wd / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            raise ValueError(f"Check source version for {name} before proceeding")
        if path.parent == wd:
            shutil.copyfile(path, raw / name)
        else:
            shutil.copyfile(path, wd / name)
    for path in (base / "inputs").iterdir():
        if path.is_file():
            shutil.copyfile(path, wd / path.name)
    for script in ["analysis", "bounds", "map", "build"]:
        subprocess.run(
            [sys.executable, str(base / (script + ".py"))],
            cwd=wd,
            check=True,
            encoding="utf-8",
            env={**os.environ, "PYTHONUTF8": "1"},
        )
    for folder in ["tables", "pilot"]:
        (base / folder).mkdir(exist_ok=True)
    for name in [
        "tier1.csv",
        "tier2.csv",
        "tier3.csv",
        "composition.csv",
        "activity-index.csv",
    ]:
        shutil.copyfile(wd / name, base / "tables" / name)
    for name in ["pilot-24.csv", "single-activity-prompts.md"]:
        shutil.copyfile(wd / name, base / "pilot" / name)
    shutil.copyfile(
        out / "Researcher-review.html", base / "pilot" / "Researcher-review.html"
    )
