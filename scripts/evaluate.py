"""Score an extraction engine against the hand-labeled synthetic gold set.

Usage:
    python scripts/evaluate.py --engine rules
    python scripts/evaluate.py --engine claude      # needs ANTHROPIC_API_KEY; ~40 API calls

Writes results/metrics_<engine>.json and results/errors_<engine>.csv.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from contact_assistant.pipeline import process  # noqa: E402
from contact_assistant.schema import ContactReport  # noqa: E402

FIELDS = ["interests", "school", "class_year", "sentiment", "gift_signal", "next_step", "follow_up_date", "sensitive"]


def interest_counts(pred: list[str], gold: list[str]) -> tuple[int, int, int]:
    p, g = set(pred), set(gold)
    return len(p & g), len(p - g), len(g - p)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["rules", "claude"], default="rules")
    ap.add_argument("--data", default=str(ROOT / "data" / "synthetic_contact_reports.jsonl"))
    args = ap.parse_args()

    claude = None
    if args.engine == "claude":
        from contact_assistant.claude_engine import ClaudeEngine, is_available
        if not is_available():
            sys.exit("Set ANTHROPIC_API_KEY to evaluate the Claude engine.")
        claude = ClaudeEngine()

    rows = [json.loads(line) for line in open(args.data)]
    per_split: dict[str, dict] = {}
    errors = []
    start = time.time()
    for row in rows:
        gold = row["gold"]
        report = ContactReport(**{k: row[k] for k in ("report_id", "constituent_id", "constituent_name", "meeting_date", "officer", "note")})
        res = process(report, engine=args.engine, claude=claude)
        s = per_split.setdefault(row["split"], {"n": 0, "correct": {f: 0 for f in FIELDS}, "tp": 0, "fp": 0, "fn": 0,
                                                 "all_fields_correct": 0, "routed_to_review": 0, "failed": 0,
                                                 "sensitive_total": 0, "sensitive_caught": 0, "wrong_but_auto": 0})
        s["n"] += 1
        s["sensitive_total"] += gold["sensitive"]
        if res.extraction is None:
            s["failed"] += 1
            s["routed_to_review"] += 1
            errors.append({"report_id": row["report_id"], "field": "*", "predicted": res.error, "gold": ""})
            continue
        pred = res.extraction.model_dump(mode="json")
        all_ok = True
        for f in FIELDS:
            ok = pred[f] == gold[f] if f != "interests" else sorted(pred[f]) == sorted(gold[f])
            s["correct"][f] += ok
            if not ok:
                all_ok = False
                errors.append({"report_id": row["report_id"], "field": f, "predicted": pred[f], "gold": gold[f]})
        tp, fp, fn = interest_counts(pred["interests"], gold["interests"])
        s["tp"] += tp
        s["fp"] += fp
        s["fn"] += fn
        s["all_fields_correct"] += all_ok
        s["routed_to_review"] += res.needs_review
        s["sensitive_caught"] += gold["sensitive"] and pred["sensitive"]
        s["wrong_but_auto"] += (not all_ok) and (not res.needs_review)

    metrics = {"engine": args.engine, "data": "synthetic (see data/README.md)", "splits": {}}
    for split, s in per_split.items():
        prec = s["tp"] / (s["tp"] + s["fp"]) if s["tp"] + s["fp"] else 0.0
        rec = s["tp"] / (s["tp"] + s["fn"]) if s["tp"] + s["fn"] else 0.0
        metrics["splits"][split] = {
            "reports": s["n"],
            "field_accuracy": {f: round(s["correct"][f] / s["n"], 3) for f in FIELDS},
            "interests_f1": round(2 * prec * rec / (prec + rec), 3) if prec + rec else 0.0,
            "reports_fully_correct": s["all_fields_correct"],
            "routed_to_human_review": s["routed_to_review"],
            "sensitive_recall": round(s["sensitive_caught"] / s["sensitive_total"], 3) if s["sensitive_total"] else None,
            "errors_that_skipped_review": s["wrong_but_auto"],
            "extraction_failures": s["failed"],
        }
    if claude is not None:
        metrics["model"] = claude.model
        metrics["usage"] = claude.usage
        metrics["seconds"] = round(time.time() - start, 1)  # only for Claude; keeps rules output deterministic

    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    (out / f"metrics_{args.engine}.json").write_text(json.dumps(metrics, indent=2))
    with open(out / f"errors_{args.engine}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["report_id", "field", "predicted", "gold"])
        w.writeheader()
        w.writerows(errors)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
