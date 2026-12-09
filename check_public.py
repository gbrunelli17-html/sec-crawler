"""
check_public.py: build the public copy of the dashboard and check it for anything private. It never sends it anywhere.

    python3 check_public.py

  1. Builds the public copy (python3 sec_crawler.py --public): no FINRA data, no FRED numbers, no Run buttons.
     That build already refuses to save if anything FINRA-specific gets in.
  2. Checks the page again for anything that must never leave your Mac: a value from .env (keys, your SEC contact),
     a personal email address, a /Users/... path, FINRA or FRED content, the Run panel. It says what it found, by
     name only, never the secret itself.

The page stays in public/ (git-ignored). Nothing is uploaded, pushed or hosted: the dashboard is kept private.
No SEC requests are made here: it uses what the last check saved.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGE = HERE / "public" / "index.html"
MAX_MB = 50   # GitHub warns about files over 50 MB and refuses them over 100 MB

# what must never appear on the public page (the build has its own FINRA check; this is a second, wider one)
NEVER = [
    (r"/Users/[A-Za-z0-9._-]+", "a personal folder path (/Users/...)"),
    (r"short volume|short interest|finra\.org|cdn\.finra", "FINRA data (personal use only)"),
    (r"finnhub", "Finnhub headlines (personal use only, no redistribution)"),
    (r"paper-predictions|paper predictions|predictions_log", "the paper predictions (private page only)"),
    (r'"px":\{|"pp":\{|"pc_last"', "prices or paper calls in the Workspace's data (private page only)"),
    (r"tiingo", "Tiingo prices (internal use only, never shown to others)"),
    (r'id="econ"', "the FRED economy box (FRED numbers are never saved)"),
    (r'id="ctlBtn"|id="runPanel"|/api/run', "the Run panel (it only works on your own computer)"),
    (r"\bsk-[A-Za-z0-9_-]{20,}|\bgh[pousr]_[A-Za-z0-9]{30,}|\bAKIA[0-9A-Z]{16}\b", "something shaped like an API key"),
]
# email addresses that are fine: example ones in help text, and companies' own public addresses in SEC filings
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PERSONAL_MAIL = re.compile(r"@(gmail|icloud|me|mac|yahoo|outlook|hotmail|proton|protonmail)\.", re.I)


def env_values(env_file):
    """The values in .env worth looking for (long enough to be a secret), keyed by their name. Never printed."""
    found = {}
    if not env_file.exists():
        return found
    for line in env_file.read_text().splitlines():
        m = re.match(r"\s*([A-Za-z_]\w*)\s*=\s*(.*)", line)
        if not m:
            continue
        value = m.group(2).strip().strip("\"'")
        if len(value) >= 6 and value.lower() not in ("on", "off", "true", "false", "yes", "no"):
            found[m.group(1)] = value
        for word in value.split():   # a contact line like "Name you@x.com": the email alone counts too
            if "@" in word and len(word) >= 6:
                found[m.group(1) + " (its email)"] = word
    return found


def problems(page, secrets):
    """Everything wrong with a page, as plain sentences (names only, never the secret itself)."""
    out = [f"a value from .env ({name})" for name, value in secrets.items() if value in page]
    out += [what for pattern, what in NEVER if re.search(pattern, page, re.I)]
    personal = sorted({m.group(0).split("@")[1].lower() for m in EMAIL.finditer(page) if PERSONAL_MAIL.search(m.group(0))})
    if personal:
        out.append("a personal email address (" + ", ".join(personal) + ")")
    size = len(page.encode()) / 1e6
    if size > MAX_MB:
        out.append(f"the page is {size:.0f} MB, over GitHub's {MAX_MB} MB comfort limit")
    return out


def main():
    print("Building the public page (no SEC requests)...")
    built = subprocess.run([sys.executable, str(HERE / "sec_crawler.py"), "--public"], cwd=HERE)
    if built.returncode != 0 or not PAGE.exists():
        raise SystemExit("The public build didn't finish.")
    page = PAGE.read_text()
    found = problems(page, env_values(HERE / ".env"))
    if found:
        raise SystemExit("Stopped. The page contains:\n- " + "\n- ".join(found))
    print(f"Checked: nothing private in it ({len(page.encode()) / 1e6:.1f} MB). It stays at public/index.html, on this Mac only.")

if __name__ == "__main__":
    os.chdir(HERE)
    main()
