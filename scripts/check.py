"""Run the checks for one build step and save the output to logs/, so Claude can read it.

Usage, from the project root with the venv active:   python scripts/check.py 3.4
The latest result for each step is saved as logs/check_<step>.txt (git-ignored).
"""
import datetime
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable

STEPS = {
    "3.4": [
        [PY, "-m", "pytest", "tests/test_indiamart_replay.py", "--cov=adapters.indiamart.source",
         "--cov=adapters.indiamart.fake", "--cov=adapters.indiamart.replay", "--cov-report=term-missing", "-q"],
        [PY, "-m", "adapters.indiamart.replay"],
    ],
    "3.5": [
        [PY, "-m", "pytest", "tests/test_indiamart_real.py", "--cov=adapters.indiamart.real",
         "--cov-report=term-missing", "-q"],
        [PY, "-m", "pytest", "tests/test_indiamart_models.py", "tests/test_pull_rules.py",
         "tests/test_indiamart_replay.py", "tests/test_indiamart_real.py", "-q"],
    ],
}


def git_head() -> str:
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True)
        return r.stdout.strip() or "unknown"
    except FileNotFoundError:
        return "git not found"


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in STEPS:
        print("usage: python scripts/check.py <step>   steps: " + ", ".join(STEPS))
        return 2
    step = argv[1]
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [f"step {step} | {stamp} | python {platform.python_version()} | {platform.system()} | git {git_head()}"]
    ok = True
    for cmd in STEPS[step]:
        lines.append("\n$ python " + " ".join(cmd[1:]))
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True)
        lines.append((r.stdout + r.stderr).decode("utf-8", errors="replace").rstrip())
        lines.append(f"[exit code {r.returncode}]")
        ok = ok and r.returncode == 0
    lines.append("\nCHECK PASSED" if ok else "\nCHECK FAILED")
    text = "\n".join(lines) + "\n"
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
    (logs / f"check_{step}.txt").write_text(text, encoding="utf-8")
    print(text.encode("ascii", errors="replace").decode("ascii"))
    print(f"Saved to logs/check_{step}.txt")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
