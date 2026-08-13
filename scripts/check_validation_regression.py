#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Minimal regression check for the reproduction validation cells.

Guards the fix in commit "fix: repair reproduction validation checks":
1. The self-check cell (Cell 36) must read the policy labels the writer
   actually writes ('policy_pre'/'policy_post'), not the historical
   mismatched labels ('pre_policy'/'post_policy').
2. Missing critical data must hard-FAIL (raise RuntimeError) instead of
   being silently skipped.
3. The down-limit CBBM branch must raise on matching failure instead of
   printing a WARNING and continuing.

Standalone (no pytest). Exit code 0 = pass, 1 = fail.
"""
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
NOTEBOOK = REPO_ROOT / 'notebooks' / 'Limit_reproduction.ipynb'
SUMMARY = REPO_ROOT / 'tables' / 'reproduction_summary.csv'
POLICY_TABLE = REPO_ROOT / 'tables' / 'table_policy_pre_post_caar.csv'

FAILURES = []


def check(cond, label):
    if cond:
        print(f'  PASS  {label}')
    else:
        print(f'  FAIL  {label}')
        FAILURES.append(label)


def main():
    if not NOTEBOOK.exists():
        print(f'FAIL  notebook not found: {NOTEBOOK}')
        return 1
    nb = json.loads(NOTEBOOK.read_text(encoding='utf-8'))

    # --- locate the two guarded cells by content, not by index ---
    summary_cell = None
    down_cell = None
    for cell in nb['cells']:
        src = ''.join(cell.get('source', []))
        if 'REPRODUCTION RESULTS SUMMARY' in src:
            summary_cell = src
        if 'CBBM matching failed for down-limit events' in src:
            down_cell = src
    check(summary_cell is not None, 'self-check cell (Cell 36) found')
    check(down_cell is not None, 'down-limit CBBM cell found')

    if summary_cell is None:
        print('\nRESULT: FAIL (%d)' % len(FAILURES))
        return 1

    print('\n[1] policy label consistency (historical bug: checker read '
          "'pre_policy', writer wrote 'policy_pre')")
    check("policy['group'] == 'policy_pre'" in summary_cell,
          "checker reads writer's label 'policy_pre'")
    check("policy['group'] == 'policy_post'" in summary_cell,
          "checker reads writer's label 'policy_post'")
    # The historical mismatched labels may only survive inside the
    # bug-history comment; never as a lookup expression.
    code_only = summary_cell
    for comment_marker in ("(Historical bug: this block read 'pre_policy'/'post_policy',"):
        code_only = code_only.replace(comment_marker, '')
    check("'pre_policy'" not in code_only,
          "no remaining 'pre_policy' lookup outside bug-history comment")
    check("'post_policy'" not in code_only,
          "no remaining 'post_policy' lookup outside bug-history comment")

    print('\n[2] missing critical data hard-FAILs (no silent skips)')
    check('def require(' in summary_cell, 'require() helper defined')
    check('raise RuntimeError' in summary_cell, 'require() raises RuntimeError')
    for pat, label in [
        ('if len(pre5) > 0 and len(post5) > 0', 'old conditional pre/post check removed'),
        ('Skip policy summary', 'old silent-skip policy print removed'),
        ('Skip', 'no "Skip" fallback prints'),
        ('except Exception as exc', 'no blanket except-then-skip'),
    ]:
        check(pat not in summary_cell, label)
    check('expected_labels' in summary_cell,
          'completeness assertion over expected summary rows present')

    print('\n[3] down-limit branch hard-FAILs instead of WARNING')
    if down_cell is not None:
        check('raise RuntimeError' in down_cell,
              "CBBM matching failure raises RuntimeError")
        check('WARNING' not in down_cell,
              'no silent WARNING fallback')

    print('\n[4] output-table content (optional, when tables exist)')
    if SUMMARY.exists():
        import csv
        rows = list(csv.DictReader(SUMMARY.open(encoding='utf-8')))
        check(len(rows) == 11, 'reproduction_summary.csv has 11 rows (got %d)' % len(rows))
        labels = [r.get('Metric', '') for r in rows]
        check('Pre/post policy 5d CAAR' in labels,
              'policy row present in reproduction_summary.csv')
    else:
        print('  SKIP  reproduction_summary.csv absent (will be produced by '
              'notebook execution)')
    if POLICY_TABLE.exists():
        import csv
        with POLICY_TABLE.open(encoding='utf-8') as fh:
            grp = sorted({r['group'] for r in csv.DictReader(fh)
                          if r.get('group')})
        check(grp == ['policy_post', 'policy_pre'],
              'policy table groups are policy_pre/policy_post (got %s)' % grp)
    else:
        print('  SKIP  table_policy_pre_post_caar.csv absent (will be produced '
              'by notebook execution)')

    print('\nRESULT: %s (%d)' % ('PASS' if not FAILURES else 'FAIL', len(FAILURES)))
    return 0 if not FAILURES else 1


if __name__ == '__main__':
    sys.exit(main())
