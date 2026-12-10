#!/usr/bin/env python3
"""Folded into scripts/queue_compact.py (2026-12-10).

This script used to delete claims/<id>.json of finished tasks. scripts/queue_compact.py now archives them, with each
finished task's params, task row and results, into immutable hourly files on queue-state (notes/queue_footprint.md),
and scripts/queue_view.py reads them back. Run that instead:

  python3 scripts/queue_compact.py            # dry run
  python3 scripts/queue_compact.py --apply
"""
import sys

if __name__ == "__main__":
    sys.exit(__doc__)
