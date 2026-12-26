"""The VS Code setting and docs/DEBUGGING.md must fit the code: a guide with wrong line numbers is worse than none."""
import importlib.util
import json
import re
from pathlib import Path

GUIDE, LAUNCH = Path("docs/DEBUGGING.md").read_text(encoding="utf-8"), Path(".vscode/launch.json").read_text(encoding="utf-8")
STOPS = re.findall(r"^\| \d \| `([^`:]+):(\d+)` \| `([^`]+)` \|", GUIDE, re.M)
CONFIG = json.loads(re.sub(r"^\s*//.*$", "", LAUNCH, flags=re.M))


def test_every_stop_is_at_the_line_the_guide_says():
    assert len(STOPS) == 7
    for file, number, begins in STOPS:
        line = Path(file).read_text(encoding="utf-8").splitlines()[int(number) - 1].strip()
        assert line.startswith(begins), f"{file}:{number} now reads: {line}"


def test_every_choice_in_vs_code_starts_something_that_exists():
    assert all(importlib.util.find_spec(c["module"]) for c in CONFIG["configurations"])
    assert all(c["name"].split(" (")[0] in GUIDE for c in CONFIG["configurations"])
    used, known = set(re.findall(r"\$\{input:(\w+)\}", LAUNCH)), {i["id"] for i in CONFIG["inputs"]}
    assert used == known


def test_the_free_choice_switches_the_llm_off_and_no_key_is_in_the_file():
    assert CONFIG["configurations"][1]["env"] == {"LLM_LIVE": "0"}
    assert not re.search(r"sk-ant|API_KEY", LAUNCH)
