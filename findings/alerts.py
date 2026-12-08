"""
findings/alerts.py: a Mac notification when a check turns up a NEW high-strength finding.

"New" means it wasn't in the findings saved by the check before. A finding is recognized by its rule, company and
source link: its date can't be used, because some findings (like "far from all large companies") are dated the
day they were worked out, which changes every day.

The very first check (nothing saved before) sends nothing, so you aren't sent 25 alerts at once.
Turn alerts off with ALERTS=off in .env. Off a Mac, nothing is sent.
"""

import os
import subprocess
import sys

MAX_NAMED = 3   # one notification; it names up to this many companies


def key(f):
    return (f["rule"], f["ticker"], f["link"])


def new_strong(old, found):
    """High-strength findings in `found` that weren't in `old` (the previously saved list, or None if there was none)."""
    if old is None:
        return []
    seen = {key(f) for f in old}
    return [f for f in found if f["strength"] == "high" and key(f) not in seen]


def message(fresh):
    """(title, text) for one notification about these findings."""
    n = len(fresh)
    title = f"SEC Crawler: {n} new high-strength finding{'s' if n != 1 else ''}"
    if n == 1:
        return title, f"{fresh[0]['ticker']}: {fresh[0]['text']}"[:240]
    names = list(dict.fromkeys(f["ticker"] for f in fresh))
    more = len(names) - MAX_NAMED
    return title, ", ".join(names[:MAX_NAMED]) + (f" and {more} more" if more > 0 else "") + ". Open the dashboard to see them."


def notify(title, text, run=subprocess.run):
    """Show a macOS notification. The words go in as arguments, never pasted into the script, so a quote in a
    finding can't break it. Returns True if one was sent."""
    if sys.platform != "darwin" or os.environ.get("ALERTS", "").strip().lower() == "off":
        return False
    script = ["-e", "on run argv", "-e", "display notification (item 2 of argv) with title (item 1 of argv)", "-e", "end run"]
    try:
        return run(["osascript", *script, title, text], capture_output=True, timeout=10).returncode == 0
    except Exception:   # an alert is a bonus; it never stops the crawler
        return False


def alert_new(old, found, say=print):
    """Called by the check after building findings. Returns how many new high-strength findings there were."""
    fresh = new_strong(old, found)
    if fresh:
        title, text = message(fresh)
        sent = notify(title, text)
        say(f"{title}" + ("" if sent else " (no notification sent)"))
    return len(fresh)
