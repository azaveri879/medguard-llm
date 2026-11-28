#!/usr/bin/env python3
"""
Precision, recall and F1 on PhysioNet's gold notes, overall and per PHI type.

Two views, both scored through the gateway code:
  token level   every word (\\w+) is PHI or not; a predicted word is one with any character
                redacted. Binary precision / recall / F1, the usual de-identification headline.
  entity level  per type, with overlap matching: a gold span is found when any redaction
                overlaps it (lenient recall; deid_benchmark.py's strict recall needs full
                coverage), and a redaction of type T is correct when it overlaps any gold
                PHI span (precision). Types are grouped: NAME, DATE (incl. month), LOCATION
                (city, facility, street address), CONTACT (phone, email), ID, AGE (over 89).
Words and redactions inside the corpus's skipped spans (years alone, initials) count as
neither right nor wrong. Prints aggregates only.

Usage (from eval/):
    PHI_NER_ENABLED=true PHI_NER_MODEL=StanfordAIMI/stanford-deidentifier-base \\
    PHI_NER_THRESHOLD=0.02 PHI_NAME_LEXICON=true \\
        python deid_precision.py --physionet-deid DESTINATION/physionet_deid --split test \\
        --label "A" --names none,oracle,typical --output results/precision_A.json
    python deid_precision.py --physionet-deid ... --detector presidio --label Presidio --names none ...
"""

import argparse
import json
import random
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "services" / "gateway"))

from deid_benchmark import spans_from_redacted  # noqa: E402
from deid_ehr_names import ROLES, ehr_lists  # noqa: E402
from physionet_deid import load_physionet_deid  # noqa: E402

GOLD_GROUP = {"NAME": "NAME", "DATE": "DATE", "MONTH": "DATE", "LOCATION": "LOCATION", "FACILITY": "LOCATION",
              "ADDRESS": "LOCATION", "PHONE": "CONTACT", "EMAIL": "CONTACT", "ID": "ID", "AGE_OVER_89": "AGE"}
PRED_GROUP = {"NAME": "NAME", "DATE": "DATE", "LOCATION": "LOCATION", "ADDRESS": "LOCATION", "HOSPITAL": "LOCATION",
              "PHONE": "CONTACT", "EMAIL": "CONTACT", "MRN": "ID", "SSN": "ID", "ID": "ID", "AGE": "AGE"}
GROUPS = ["NAME", "DATE", "LOCATION", "CONTACT", "ID", "AGE"]
TypedSpan = Tuple[int, int, str]


def gateway_detector(names: Dict[str, List[str]]):
    from known_names import redact_with_known
    from ner_redaction import phi_redact_with_ner

    def detect(text: str) -> List[TypedSpan]:
        redacted = redact_with_known(text, names.get(text, []), phi_redact_with_ner)[0]
        types = re.findall(r"\[PHI_([A-Z]+)\]", redacted)
        return [(s, e, PRED_GROUP.get(t, "OTHER")) for (s, e), t in zip(spans_from_redacted(text, redacted), types)]
    return detect


def presidio_detector():
    from deid_benchmark import presidio_detector as build

    detect = build()
    return lambda text: [(s, e, "OTHER") for s, e in detect(text)]


def score(notes: List[Dict], detect) -> Dict:
    tok = {"tp": 0, "fp": 0, "fn": 0}
    gold_found, gold_total = defaultdict(int), defaultdict(int)
    pred_right, pred_total = defaultdict(int), defaultdict(int)
    per_note = []
    for note in notes:
        text = note["text"]
        preds = detect(text)
        phi = [s for s in note["spans"] if s["label"] in GOLD_GROUP]
        skip = [s for s in note["spans"] if s["label"] not in GOLD_GROUP]
        marked = bytearray(len(text))
        for s, e, _ in preds:
            marked[max(s, 0):min(e, len(text))] = b"\x01" * (min(e, len(text)) - max(s, 0))
        n = {"tp": 0, "fp": 0, "fn": 0}
        for m in re.finditer(r"\w+", text):
            a, b = m.span()
            if any(a < s["end"] and s["start"] < b for s in skip):
                continue
            is_phi = any(a < s["end"] and s["start"] < b for s in phi)
            hit = any(marked[a:b])
            key = "tp" if is_phi and hit else "fn" if is_phi else "fp" if hit else None
            if key:
                n[key] += 1
        for k in tok:
            tok[k] += n[k]
        per_note.append(n)
        for s in phi:
            group = GOLD_GROUP[s["label"]]
            gold_total[group] += 1
            gold_found[group] += any(a < s["end"] and s["start"] < b for a, b, _ in preds)
        for a, b, group in preds:
            if any(a < s["end"] and s["start"] < b for s in skip) and not any(a < s["end"] and s["start"] < b for s in phi):
                continue
            pred_total[group] += 1
            pred_right[group] += any(a < s["end"] and s["start"] < b for s in phi)
    return {"token": tok, "per_note": per_note, "gold_found": dict(gold_found), "gold_total": dict(gold_total),
            "pred_right": dict(pred_right), "pred_total": dict(pred_total)}


def prf(tp: int, fp: int, fn: int) -> Tuple[float, float, float]:
    p = tp / (tp + fp) if tp + fp else float("nan")
    r = tp / (tp + fn) if tp + fn else float("nan")
    return p, r, 2 * p * r / (p + r) if p + r else float("nan")


def boot_token(per_note: List[Dict], reps: int = 1000, seed: int = 0) -> Dict[str, Tuple[float, float]]:
    rng = random.Random(seed)
    out = {"p": [], "r": [], "f": []}
    for _ in range(reps):
        sample = [per_note[rng.randrange(len(per_note))] for _ in per_note]
        p, r, f = prf(*(sum(n[k] for n in sample) for k in ("tp", "fp", "fn")))
        out["p"].append(p), out["r"].append(r), out["f"].append(f)
    return {k: (sorted(v)[int(0.025 * reps)], sorted(v)[int(0.975 * reps) - 1]) for k, v in out.items()}


def main():
    parser = argparse.ArgumentParser(description="Precision / recall / F1 on PhysioNet's gold notes")
    parser.add_argument("--physionet-deid", required=True)
    parser.add_argument("--split", default="test", choices=["tune", "test"])
    parser.add_argument("--detector", default="gateway", choices=["gateway", "presidio"])
    parser.add_argument("--names", default="none", help="Comma-separated: none, oracle, good, typical, poor")
    parser.add_argument("--label", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    notes = [n for n in load_physionet_deid(args.physionet_deid, args.split) if not n["mismatched"]]
    results = {}
    for names_kind in args.names.split(","):
        if args.detector == "presidio":
            detect = presidio_detector()
        else:
            if names_kind == "none":
                names = {}
            elif names_kind == "oracle":
                names = {n["text"]: [x for r in ROLES for x in n["known_names"][r]] for n in notes}
            else:
                names = ehr_lists(notes, names_kind, 0)
            detect = gateway_detector(names)
        r = score(notes, detect)
        p, rec, f = prf(r["token"]["tp"], r["token"]["fp"], r["token"]["fn"])
        r["token_prf"] = [p, rec, f]
        r["token_ci"] = boot_token(r["per_note"])
        results[names_kind] = {k: v for k, v in r.items() if k != "per_note"}
        print(f"{args.label} names={names_kind}: token P {100 * p:.1f} R {100 * rec:.1f} F1 {100 * f:.1f}", flush=True)
        for g in GROUPS:
            gt, pt = r["gold_total"].get(g, 0), r["pred_total"].get(g, 0)
            gr = r["gold_found"].get(g, 0) / gt if gt else float("nan")
            pp = r["pred_right"].get(g, 0) / pt if pt else float("nan")
            print(f"   {g:8s} recall {100 * gr:5.1f}% (n={gt})  precision {100 * pp:5.1f}% (n={pt})", flush=True)
    Path(args.output).write_text(json.dumps({"label": args.label, "notes": len(notes), "results": results}))


if __name__ == "__main__":
    main()
