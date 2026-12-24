"""A regenerated report must not look changed to Git when its words are the same."""
from evals.report_file import save


def test_only_a_real_change_is_written(tmp_path):
    f = tmp_path / "docs" / "report.md"
    assert save(f, "a\nb\n") and f.read_bytes() == b"a\nb\n"
    f.write_bytes(b"a\r\nb\r\n")                       # how Git on Windows may check it out
    assert not save(f, "a\nb\n") and f.read_bytes() == b"a\r\nb\r\n"
    assert save(f, "a\nc\n") and f.read_bytes() == b"a\nc\n"
