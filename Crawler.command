#!/bin/bash
# Double-click in Finder to start the crawler: it opens the dashboard with the Run buttons working.
# Close this Terminal window (or press Ctrl+C) to stop it.
cd "$(dirname "$0")" || exit 1
python3 sec_crawler.py --serve
