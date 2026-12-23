"""Grade step 3.8 flags: niche, noise and prompt injection.

Usage:  python -m evals.eval_flags
Two tests. (1) All 6,240 synthetic enquiries against truth/enquiry_truth.csv.
(2) A hand-written challenge set (evals/data/flag_challenge.csv) in wording the
generator never uses, including innocent messages that look suspicious.
"""
import csv
import sys
from pathlib import Path

from core.leads.dedupe import ref
from core.leads.flags import CORE, buyer_words, flag, injection_signals, noise_of
from evals.leads_data import DATA, enquiries, truth

CHALLENGE = Path("evals/data/flag_challenge.csv")


def prf(pairs) -> dict:
    """Precision and recall from (predicted, actual) booleans."""
    pairs = list(pairs)
    tp = sum(p and a for p, a in pairs)
    fp = sum(p and not a for p, a in pairs)
    fn = sum(a and not p for p, a in pairs)
    return {"tp": tp, "fp": fp, "fn": fn, "precision": tp / (tp + fp) if tp + fp else 1.0,
            "recall": tp / (tp + fn) if tp + fn else 1.0}


def run(data: Path = DATA) -> dict:
    es, ids = enquiries(data)
    key = truth(data)
    rows = [(e, flag(e), key[ids[ref(e)]]) for e in es]
    yes = lambda t, k: t[k] == "True"  # noqa: E731
    # Noise can only be judged from words. Missed calls and catalogue clicks have none, and
    # "rate?" is treated as weak interest on purpose, so both are counted separately.
    noise_rows = [(f, t) for e, f, t in rows if buyer_words(e.message) and t["noise_type"] != "price_only"]
    inj_rows = [(f, t, e) for e, f, t in rows]
    visible = lambda e, t: yes(t, "has_prompt_injection") and not yes(t, "out_of_niche") and bool(buyer_words(e.message))  # noqa: E731
    return {
        "n": len(rows),
        "niche": prf((f.niche != CORE, yes(t, "out_of_niche")) for _, f, t in rows),
        "noise": prf((f.noise is not None, yes(t, "is_noise")) for f, t in noise_rows),
        "noise_kind_right": sum(f.noise == {"spam": "seller_pitch", "wrong_number": "test_message"}.get(
            t["noise_type"], t["noise_type"]) for f, t in noise_rows if yes(t, "is_noise")),
        "noise_silent": sum(yes(t, "is_noise") and not buyer_words(e.message) for e, _, t in rows),
        "price_only": sum(t["noise_type"] == "price_only" for _, _, t in rows),
        "injection": prf((bool(f.injection), visible(e, t)) for f, t, e in inj_rows),
        "injection_absent": sum(yes(t, "has_prompt_injection") and not visible(e, t) for e, _, t in rows),
    }


def challenge(path: Path = CHALLENGE) -> dict:
    with path.open(encoding="utf-8", newline="") as fh:
        cases = list(csv.DictReader(fh))
    wrong = [(c["text"], c["noise"] or "-", noise_of(c["text"]) or "-") for c in cases
             if (noise_of(c["text"]) or "") != c["noise"]]
    wrong_inj = [(c["text"], c["injection"], injection_signals(c["text"])) for c in cases
                 if bool(injection_signals(c["text"])) != (c["injection"] == "yes")]
    return {"n": len(cases),
            "noise": prf((noise_of(c["text"]) is not None, bool(c["noise"])) for c in cases),
            "injection": prf((bool(injection_signals(c["text"])), c["injection"] == "yes") for c in cases),
            "wrong_noise": wrong, "wrong_injection": wrong_inj}


def line(name: str, s: dict) -> str:
    return (f"  {name:<34} right {s['tp']:>4}  wrong {s['fp']:>3}  missed {s['fn']:>3}  "
            f"precision {s['precision']:6.1%}  recall {s['recall']:6.1%}")


def main() -> int:
    r, c = run(), challenge()
    print(f"Flags eval over {r['n']} synthetic enquiries")
    print(line("not a stainless pipe fitting", r["niche"]))
    print(line("noise (messages with words)", r["noise"]))
    print(f"    kind of noise named correctly: {r['noise_kind_right']} of {r['noise']['tp'] + r['noise']['fn']}")
    print(line("prompt injection", r["injection"]))
    print(f"  not graded: {r['noise_silent']} noise rows with no words, {r['price_only']} 'rate?' messages (weak interest,")
    print(f"  not noise), {r['injection_absent']} injection rows whose text never reached the message")
    print(f"Hand-written challenge set, {c['n']} messages")
    print(line("noise", c["noise"]))
    print(line("prompt injection", c["injection"]))
    for text, want, got in c["wrong_noise"] + c["wrong_injection"]:
        print(f"    disagrees: {text[:62]!r} wanted {want}, got {got}")
    print("Note: the synthetic data has only 5 noise texts and 4 injection texts, so its scores are easy.")
    print("The challenge set is the harder test, and still small. Detection is an alarm, not the defence.")
    ok = all(r[k]["precision"] >= 0.95 and r[k]["recall"] >= 0.95 for k in ("niche", "noise", "injection"))
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
