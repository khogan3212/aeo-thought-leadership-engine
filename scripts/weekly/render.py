#!/usr/bin/env python3
"""Build the page, then move the checked files to dist/. The last run that passed stays in dist/ until then.

Refuses to publish when either gate fails, even if it is called on its own."""
import os
import shutil
import sys

import audit_plan
import build_app
import validate_content
from execution.utils import paths


def main():
    if validate_content.main(paths.CONTENT_PATH) or audit_plan.main():
        sys.exit("[fail] nothing was published")
    build_app.main()
    paths.ensure_dirs()
    for src in paths.PUBLISHED:
        tmp = paths.DIST_DIR / (src.name + ".new")
        shutil.copyfile(src, tmp)
        os.replace(tmp, paths.DIST_DIR / src.name)
    print(f"\nOpen {paths.DIST_DIR / paths.PAGE_PATH.name}")


if __name__ == "__main__":
    main()
