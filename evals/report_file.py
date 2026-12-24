"""Save a generated report only when its words changed, so Git never sees a change that isn't one."""
from pathlib import Path


def save(path: Path, text: str) -> bool:
    """True if the file was written. Line endings alone (LF or CRLF) do not count as a change."""
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return True
