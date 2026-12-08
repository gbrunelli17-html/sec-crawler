"""
schedule.py: run the crawler once a day by itself on a Mac, with no browser window.

  python3 schedule.py install         # every day at 7:00
  python3 schedule.py install 6:30    # or pick the time
  python3 schedule.py status          # is it set up, and what did the last run print?
  python3 schedule.py remove          # stop it

How it works: macOS has a built-in scheduler called launchd. "install" writes a small settings file to
~/Library/LaunchAgents/ that says "run python3 sec_crawler.py --daily at this time". If the Mac was asleep
at that time, macOS runs it when it wakes up. Each run's output is added to logs/daily.log in this folder.

The settings file has this computer's folder paths in it, so it's written when you install, never saved in
the code. macOS may show a notification that a background item was added: that's this.
A scheduled check never runs at the same time as one you started yourself (see check() in sec_crawler.py).
"""

import os
import plistlib
import subprocess
import sys
from pathlib import Path

LABEL = "com.sec-crawler.daily"   # the name macOS knows the schedule by
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
HERE = Path(__file__).resolve().parent
LOG = HERE / "logs" / "daily.log"
TARGET = f"gui/{os.getuid()}/{LABEL}"   # this user's session


def launchctl(*args):
    """Run macOS's launchctl and return what happened (it prints errors we may want to show)."""
    return subprocess.run(["launchctl", *args], capture_output=True, text=True)


def parse_time(text):
    """'7:00' or '7' -> (7, 0). Raises ValueError for something that isn't a time of day."""
    hour, _, minute = text.partition(":")
    hour, minute = int(hour), int(minute or 0)
    if not (0 <= hour < 24 and 0 <= minute < 60):
        raise ValueError(text)
    return hour, minute


def settings(hour, minute):
    """What launchd needs: what to run, from which folder, when, and where its output goes."""
    return {
        "Label": LABEL,
        "ProgramArguments": [sys.executable, str(HERE / "sec_crawler.py"), "--daily"],
        "WorkingDirectory": str(HERE),
        "StartCalendarInterval": {"Hour": hour, "Minute": minute},
        "StandardOutPath": str(LOG),
        "StandardErrorPath": str(LOG),
        "EnvironmentVariables": {"PYTHONUNBUFFERED": "1"},   # write each line to the log right away
    }


def state():
    """For the dashboard's "Check every day" switch: is it on, at what time, and how did the last run end."""
    if not PLIST.exists():
        return {"on": False}
    when = plistlib.loads(PLIST.read_bytes())["StartCalendarInterval"]
    loaded = launchctl("print", TARGET)
    last = next((l.split("=", 1)[-1].strip() for l in loaded.stdout.splitlines() if "last exit code" in l), None)
    return {"on": True, "at": f"{when['Hour']}:{when['Minute']:02d}", "loaded": loaded.returncode == 0, "last_exit": last}


def install(when="7:00"):
    hour, minute = parse_time(when)
    LOG.parent.mkdir(exist_ok=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    launchctl("bootout", TARGET)   # if an older version is loaded, unload it first (an error here is fine)
    PLIST.write_bytes(plistlib.dumps(settings(hour, minute)))
    r = launchctl("bootstrap", f"gui/{os.getuid()}", str(PLIST))
    if r.returncode:
        raise SystemExit(f"macOS didn't accept the schedule: {r.stderr.strip() or r.stdout.strip()}")
    print(f"Done: the crawler will check the SEC every day at {hour}:{minute:02d} (or when the Mac wakes up after it).")
    print(f"Output goes to {LOG.relative_to(HERE)}. To stop: python3 schedule.py remove")


def status():
    if not PLIST.exists():
        print("Not scheduled. To set it up: python3 schedule.py install")
        return
    when = plistlib.loads(PLIST.read_bytes())["StartCalendarInterval"]
    loaded = launchctl("print", TARGET)
    last = next((l.strip() for l in loaded.stdout.splitlines() if "last exit code" in l), "no run yet")
    print(f"Scheduled every day at {when['Hour']}:{when['Minute']:02d}. "
          + ("macOS has it loaded" if loaded.returncode == 0 else "but macOS hasn't loaded it (try install again)")
          + f"; {last}.")
    if LOG.exists():
        print(f"\nLast lines of {LOG.relative_to(HERE)}:")
        print("".join(LOG.read_text(errors="replace").splitlines(keepends=True)[-15:]))


def remove():
    launchctl("bootout", TARGET)
    if PLIST.exists():
        PLIST.unlink()
        print("Removed: the crawler won't run by itself any more. (logs/daily.log is kept.)")
    else:
        print("It wasn't scheduled.")


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action == "install":
        install(*sys.argv[2:3])
    elif action == "status":
        status()
    elif action == "remove":
        remove()
    else:
        print(__doc__)
