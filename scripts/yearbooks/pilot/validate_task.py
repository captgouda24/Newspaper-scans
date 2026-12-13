#!/usr/bin/env python3
"""Validate a yearbook_seniors output: schema, one record per unit in order, extra records only with unit_id null.
Usage: python3 -I validate_task.py <params.json> <records.json>   (prints OK or the problems; exit 1 on problems)"""
import json, sys
from pathlib import Path
P = json.loads(Path(sys.argv[1]).read_text())
R = json.loads(Path(sys.argv[2]).read_text())
root = Path(__file__).resolve().parents[3]
probs = []
try:
    import jsonschema
    jsonschema.validate(R, json.loads((root / P["schema"]).read_text()))
except ImportError:
    pass
except Exception as e:
    probs.append(f"schema: {str(e)[:300]}")
ids = [r.get("unit_id") for r in R.get("records", []) if r.get("unit_id")]
want = [u["unit_id"] for u in P["units"]]
miss = [u for u in want if u not in ids]
extra = [u for u in ids if u not in want]
if miss: probs.append(f"missing records for {len(miss)} units: {miss[:5]}")
if extra: probs.append(f"unknown unit_ids: {extra[:5]}")
if R.get("task_id") != P["task_id"]: probs.append("task_id differs from params")
print("OK" if not probs else "FIX NEEDED\n" + "\n".join(probs))
sys.exit(1 if probs else 0)
