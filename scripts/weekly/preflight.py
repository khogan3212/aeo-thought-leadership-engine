#!/usr/bin/env python3
"""Decide whether there is a plan to make, before anything is collected or paid for.

Exit 0 = go ahead. Exit 3 = nothing to do yet, which run_weekly.sh treats as success. Exit 1 = a problem."""
import shutil
import sys

import author_plan
from execution.utils.settings import as_of, config, week_of

NOT_DUE = 3


def main():
    leaders = config("leaders")["leaders"]
    archive = author_plan.previous_plan(*author_plan.this_run())
    if starts := author_plan.next_plan_week(archive, as_of(), leaders):
        if author_plan.current_week() == author_plan.this_run()[0]:
            print("[ok]   this week's plan is in dist/ already. AEO_REPLACE_PLAN=1 writes it again")
        print(f"[ok]   the current plan runs to {max(t['date'] for t in archive)}. "
              f"Nothing to do until the week of {starts}")
        return NOT_DUE
    if all(author_plan.chapters_done(archive, ld["slug"]) >= len(ld["arc"]) for ld in leaders):
        sys.exit(author_plan.ARCS_FINISHED)
    backend, _ = author_plan.writer()
    if backend == "claude" and not shutil.which("claude"):
        sys.exit("[fail] AUTHOR_BACKEND=claude needs the claude command, which is not installed")
    print(f"[ok]   preflight: plan for the week of {week_of(as_of())}, {backend} writer")
    return 0


if __name__ == "__main__":
    sys.exit(main())
