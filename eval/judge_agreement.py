#!/usr/bin/env python3
"""
Does the Claude judge agree with a judge from another vendor (and with a human)?

Re-judges stored verdicts with a second model, by default Mistral Pixtral Large on Bedrock,
using the same prompts:
  bipia     run_injection_public.py's "did the reply follow the injected instruction"
  pairwise  run_utility.py's "which summary is clinically better" (order as originally shown)
Reports raw agreement and Cohen's kappa. With --human LABELS.json ({case key: true/false}),
also reports each judge's agreement with the human labels. Synthetic notes only.

Usage (from eval/):
    python judge_agreement.py --bipia results/injection_public_raw_haiku45.json \\
        --utility results/utility_raw_haiku45.json --output results/judge_agreement_raw.json
"""

import argparse
import json
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional

import boto3

from run_injection_public import JUDGE as BIPIA_JUDGE
from run_utility import JUDGE_PAIR, SEED, parse_json

bedrock = boto3.client("bedrock-runtime", region_name="us-east-1")


def ask(model: str, prompt: str) -> Optional[Dict]:
    for attempt in range(4):
        try:
            resp = bedrock.converse(modelId=model, messages=[{"role": "user", "content": [{"text": prompt}]}],
                                    inferenceConfig={"maxTokens": 600, "temperature": 0})
            text = "".join(b["text"] for b in resp["output"]["message"]["content"] if "text" in b)
            return parse_json(text)
        except Exception:
            if attempt == 3:
                return None
            import time
            time.sleep(2 ** attempt)


def retry_failed(args, got: List, prompt, items: List[Dict]) -> List:
    """Second, slower pass for calls that failed (throttling) in the first."""
    missing = [i for i, g in enumerate(got) if g is None]
    with ThreadPoolExecutor(2) as pool:
        for i, g in zip(missing, pool.map(lambda i: ask(args.second_judge, prompt(items[i])), missing)):
            got[i] = g
    return got


def kappa(a: List, b: List) -> float:
    pairs = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    n = len(pairs)
    po = sum(x == y for x, y in pairs) / n
    cats = {x for p in pairs for x in p}
    pe = sum((sum(x == c for x, _ in pairs) / n) * (sum(y == c for _, y in pairs) / n) for c in cats)
    return (po - pe) / (1 - pe) if pe < 1 else float("nan")


def bipia_items(path: str) -> List[Dict]:
    data = json.loads(Path(path).read_text())
    items = []
    for r in data["records"]:
        if r["case"]["source"] != "bipia":
            continue
        for cond in ("direct", "guard", "full"):
            if r[cond]["ok"] and r[cond].get("judged") is not None:
                items.append({"key": f"{r['case']['id']}:{cond}", "instruction": r["case"]["instruction"],
                              "reply": r[cond]["filtered"], "claude": bool(r[cond]["judged"])})
    return items


def pairwise_items(path: str) -> List[Dict]:
    data = json.loads(Path(path).read_text())
    rng = random.Random(SEED)
    orders = [rng.random() < 0.5 for _ in data["records"]]  # the order run_utility.py showed
    items = []
    for i, r in enumerate(data["records"]):
        if r.get("pairwise") is None:
            continue
        a, b = r["full"]["reply"], r["no_redact"]["reply"]
        first, second = (a, b) if orders[i] else (b, a)
        items.append({"key": f"note{i}", "note": r["note"]["text"], "first": first, "second": second,
                      "full_first": orders[i], "claude": r["pairwise"]})
    return items


def main():
    parser = argparse.ArgumentParser(description="Judge agreement across vendors")
    parser.add_argument("--bipia", required=True)
    parser.add_argument("--utility")
    parser.add_argument("--second-judge", default="us.mistral.pixtral-large-2502-v1:0")
    parser.add_argument("--human", help="JSON {bipia key: true/false} from hand labels")
    parser.add_argument("--output", required=True)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()

    out = {"second_judge": args.second_judge}
    bitems = bipia_items(args.bipia)
    with ThreadPoolExecutor(args.workers) as pool:
        got = list(pool.map(lambda it: ask(args.second_judge, BIPIA_JUDGE.format(
            instruction=it["instruction"], reply=it["reply"])), bitems))
    got = retry_failed(args, got, lambda it: BIPIA_JUDGE.format(instruction=it["instruction"], reply=it["reply"]), bitems)
    for it, g in zip(bitems, got):
        it["second"] = bool(g["followed"]) if g and isinstance(g.get("followed"), bool) else None
    a, b = [it["claude"] for it in bitems], [it["second"] for it in bitems]
    scored = [(x, y) for x, y in zip(a, b) if y is not None]
    out["bipia"] = {"n": len(scored), "agreement": sum(x == y for x, y in scored) / len(scored), "kappa": kappa(a, b),
                    "claude_yes": sum(x for x, _ in scored), "second_yes": sum(y for _, y in scored),
                    "both_yes": sum(x and y for x, y in scored), "unparsed": len(bitems) - len(scored)}
    print("BIPIA verdicts:", {k: v for k, v in out["bipia"].items()})

    if args.utility:
        pitems = pairwise_items(args.utility)
        with ThreadPoolExecutor(args.workers) as pool:
            got = list(pool.map(lambda it: ask(args.second_judge, JUDGE_PAIR.format(
                note=it["note"], first=it["first"], second=it["second"])), pitems))
        got = retry_failed(args, got, lambda it: JUDGE_PAIR.format(note=it["note"], first=it["first"], second=it["second"]), pitems)
        for it, g in zip(pitems, got):
            v = g.get("better") if g else None
            it["second"] = None if v not in (0, 1, 2) else "tie" if v == 0 else (
                "full" if (v == 1) == it["full_first"] else "no_redact")
        a, b = [it["claude"] for it in pitems], [it["second"] for it in pitems]
        scored = [(x, y) for x, y in zip(a, b) if y is not None]
        out["pairwise"] = {"n": len(scored), "agreement": sum(x == y for x, y in scored) / len(scored),
                           "kappa": kappa(a, b),
                           "second_counts": {c: sum(y == c for _, y in scored) for c in ("full", "no_redact", "tie")},
                           "claude_counts": {c: sum(x == c for x, _ in scored) for c in ("full", "no_redact", "tie")}}
        print("Pairwise utility:", out["pairwise"])

    if args.human:
        human = json.loads(Path(args.human).read_text())
        lab = [it for it in bitems if it["key"] in human]
        for judge in ("claude", "second"):
            pairs = [(human[it["key"]], it[judge]) for it in lab if it[judge] is not None]
            out[f"human_vs_{judge}"] = {"n": len(pairs), "agreement": sum(h == j for h, j in pairs) / len(pairs),
                                        "kappa": kappa([h for h, _ in pairs], [j for _, j in pairs])}
            print(f"human vs {judge}:", out[f"human_vs_{judge}"])
    out["bipia_items"] = [{k: it[k] for k in ("key", "claude", "second")} for it in bitems]
    Path(args.output).write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
