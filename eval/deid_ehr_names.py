#!/usr/bin/env python3
"""
How much do EHR-supplied names help when the EHR's list is realistic, not an oracle?

physionet_deid.load_physionet_deid builds known_names per note from the gold spans: the
exact strings written in that note. A real EHR would instead give, per patient stay, the
patient's and care team's names in their registered spelling, and would miss some people
(covering staff, consultants) and spell some names differently from the note (typos,
nicknames). This script simulates that and scores through the gateway code:

  oracle    the per-note gold strings (what deid_physionet_best.md reported)
  good      per-patient list; each distinct patient name missing with p=0.1, each care-team
            name with p=0.3; 10% of listed names differ from the note by one letter
  typical   p=0.2 / 0.5, 15% differ
  poor      p=0.3 / 0.8, 20% differ
  none      no names
A name that is missing or misspelled for a patient stays so for all of that patient's
notes, as it would in an EHR. Each noisy scenario is simulated with --sims random seeds.
The noise levels are assumptions, not measurements. Prints aggregates only.

Usage (from eval/):
    PHI_NER_ENABLED=true PHI_NER_MODEL=StanfordAIMI/stanford-deidentifier-base \\
    PHI_NER_THRESHOLD=0.02 PHI_NAME_LEXICON=true \\
        python deid_ehr_names.py --physionet-deid DESTINATION/physionet_deid --split test \\
        --label A --output results/deid_ehr_names_A.json
"""

import argparse
import json
import os
import random
import string
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "services" / "gateway"))

from deid_benchmark import bootstrap_ci, score_notes, spans_from_redacted  # noqa: E402
from known_names import redact_with_known  # noqa: E402
from ner_redaction import phi_redact_with_ner  # noqa: E402
from physionet_deid import load_physionet_deid  # noqa: E402

SCENARIOS = {  # name: (patient name missing, care-team name missing, spelled differently)
    "good": (0.1, 0.3, 0.10),
    "typical": (0.2, 0.5, 0.15),
    "poor": (0.3, 0.8, 0.20),
}
ROLES = ("patient", "care_team")


def one_letter_off(name: str, rng: random.Random) -> str:
    """Change one interior letter of the longest word, keeping case (a typo or variant spelling)."""
    words = name.split()
    i = max(range(len(words)), key=lambda k: len(words[k]))
    word = words[i]
    if len(word) < 3:
        return name
    pos = rng.randrange(1, len(word) - 1) if len(word) > 2 else 1
    choices = [c for c in string.ascii_lowercase if c != word[pos].lower()]
    new = rng.choice(choices)
    words[i] = word[:pos] + (new.upper() if word[pos].isupper() else new) + word[pos + 1:]
    return " ".join(words)


def ehr_lists(notes: List[Dict], scenario: str, sim: int) -> Dict[str, List[str]]:
    """Per-note name lists drawn from one simulated per-patient EHR record."""
    per_patient = defaultdict(lambda: {r: [] for r in ROLES})
    for note in notes:
        for role in ROLES:
            for name in note["known_names"][role]:
                if name not in per_patient[note["patient"]][role]:
                    per_patient[note["patient"]][role].append(name)
    p_patient, p_care, p_variant = SCENARIOS[scenario]
    record = {}
    for patient, roles in per_patient.items():
        listed = []
        for role in ROLES:
            for name in roles[role]:
                rng = random.Random(f"{scenario}:{sim}:{patient}:{role}:{name}")
                if rng.random() < (p_patient if role == "patient" else p_care):
                    continue
                listed.append(one_letter_off(name, rng) if rng.random() < p_variant else name)
        record[patient] = listed
    return {note["text"]: record.get(note["patient"], []) for note in notes}


def detector(names: Dict[str, List[str]]):
    return lambda text: spans_from_redacted(text, redact_with_known(text, names.get(text, []), phi_redact_with_ner)[0])


def summary(result: Dict) -> Dict:
    lo, hi = bootstrap_ci(result["per_note"])
    nlo, nhi = bootstrap_ci(result["per_note"], "NAME")
    return {
        "phi": sum(result["caught"].values()) / sum(result["total"].values()),
        "phi_ci": [lo, hi],
        "names": result["caught"].get("NAME", 0) / result["total"]["NAME"],
        "names_ci": [nlo, nhi],
        "other_removed": result["other_words_redacted"] / result["other_words"],
        "per_note": result["per_note"],
    }


def main():
    parser = argparse.ArgumentParser(description="Realistic EHR-name simulation on PhysioNet")
    parser.add_argument("--physionet-deid", required=True)
    parser.add_argument("--split", default="test", choices=["tune", "test"])
    parser.add_argument("--sims", type=int, default=3)
    parser.add_argument("--scenarios", default="oracle,good,typical,poor,none")
    parser.add_argument("--label", required=True, help="Setup name for the output, e.g. A or B-seed11")
    parser.add_argument("--output", required=True, help="JSON of aggregates and per-note counts (no text)")
    args = parser.parse_args()

    notes = [n for n in load_physionet_deid(args.physionet_deid, args.split) if not n["mismatched"]]
    out = {"label": args.label, "model": os.environ.get("PHI_NER_MODEL"),
           "extra_models": os.environ.get("PHI_NER_EXTRA_MODELS", ""), "notes": len(notes), "runs": {}}
    for scenario in args.scenarios.split(","):
        if scenario == "oracle":
            names = {n["text"]: [x for r in ROLES for x in n["known_names"][r]] for n in notes}
            runs = {"oracle": names}
        elif scenario == "none":
            runs = {"none": {}}
        else:
            runs = {f"{scenario}#{s}": ehr_lists(notes, scenario, s) for s in range(args.sims)}
        for key, names in runs.items():
            out["runs"][key] = summary(score_notes(notes, detector(names)))
            r = out["runs"][key]
            print(f"{args.label} {key}: PHI {100 * r['phi']:.1f}%  names {100 * r['names']:.1f}%  "
                  f"other removed {100 * r['other_removed']:.2f}%", flush=True)
    Path(args.output).write_text(json.dumps(out))


if __name__ == "__main__":
    main()
