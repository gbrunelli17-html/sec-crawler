"""
publish.py: put the public dashboard on the gh-pages branch, for GitHub Pages (free hosting).

    python3 publish.py           # build public/index.html, check it, save it as a commit on the gh-pages branch
    python3 publish.py --push    # the same, then send gh-pages to GitHub (the site updates a minute later)

How it works, in plain words:
  1. Builds the public copy of the dashboard (python3 sec_crawler.py --public): no FINRA data, no FRED numbers,
     no Run buttons. That build already refuses to save if anything FINRA-specific gets in.
  2. Checks the page again, for anything that must never be online: a value from .env (keys, your SEC contact),
     an email address, a /Users/... path, FINRA or FRED content, the Run panel. Any hit: it stops and publishes nothing.
  3. Saves the page as a new commit on the gh-pages branch. That branch holds only the website (index.html and an
     empty .nojekyll file), never your code or data/. Your working folder and your other branches aren't touched.
  4. With --push, sends only gh-pages to GitHub. GitHub Pages then serves it at
     https://<your GitHub name>.github.io/sec-crawler/ (once Pages is switched on for the repo: docs/public-site.md).

No SEC requests are made here: it publishes what the last check saved. Run a check first for fresh data.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGE = HERE / "public" / "index.html"
BRANCH = "gh-pages"
MAX_MB = 50   # GitHub warns about files over 50 MB and refuses them over 100 MB

# what must never appear on the public page (the build has its own FINRA check; this is a second, wider one)
NEVER = [
    (r"/Users/[A-Za-z0-9._-]+", "a personal folder path (/Users/...)"),
    (r"short volume|short interest|finra\.org|cdn\.finra", "FINRA data (personal use only)"),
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


def git(*args, inp=None):
    ran = subprocess.run(["git", *args], cwd=HERE, input=inp, capture_output=True, text=True)
    if ran.returncode != 0:
        raise SystemExit(f"git {' '.join(args[:2])} failed: {ran.stderr.strip()[:300]}")
    return ran.stdout.strip()


def commit_site(page_path):
    """A new commit on gh-pages holding just the site, made with git's low-level commands, so the working
    folder, the index and the current branch are never touched. Returns the commit id, or None if unchanged."""
    blob = git("hash-object", "-w", str(page_path))
    empty = git("hash-object", "-w", "--stdin", inp="")
    tree = git("mktree", inp=f"100644 blob {empty}\t.nojekyll\n100644 blob {blob}\tindex.html\n")
    parent = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"refs/heads/{BRANCH}"], cwd=HERE,
                            capture_output=True, text=True).stdout.strip()
    if parent and git("rev-parse", f"{parent}^{{tree}}") == tree:
        return None   # same page as last time
    stamp = re.search(r"Updated ([A-Z][a-z]{2} \d{2}, [^<]*?(?:AM|PM))", page_path.read_text())
    message = "Publish the dashboard" + (f" (data as of {stamp.group(1)})" if stamp else "")
    commit = git("commit-tree", tree, *(["-p", parent] if parent else []), "-m", message)
    git("update-ref", f"refs/heads/{BRANCH}", commit, *([parent] if parent else []))
    return commit


def main():
    push = "--push" in sys.argv
    print("Building the public page (no SEC requests)...")
    built = subprocess.run([sys.executable, str(HERE / "sec_crawler.py"), "--public"], cwd=HERE)
    if built.returncode != 0 or not PAGE.exists():
        raise SystemExit("The public build didn't finish, so nothing was published.")
    page = PAGE.read_text()
    found = problems(page, env_values(HERE / ".env"))
    if found:
        raise SystemExit("Stopped, nothing published. The page contains:\n- " + "\n- ".join(found))
    print(f"Checked: nothing private in it ({len(page.encode()) / 1e6:.1f} MB).")
    # the commit says it was made by your git name and email; on a GitHub repo that should be the noreply one
    email = git("config", "user.email")
    if "github.com" in git("remote", "-v") and not email.endswith("users.noreply.github.com"):
        raise SystemExit("Your git email isn't your GitHub noreply address, so it would show on GitHub. Nothing published.")
    commit = commit_site(PAGE)
    print(f"Saved on the {BRANCH} branch as {commit[:7]}." if commit else f"Same page as the last publish; {BRANCH} unchanged.")
    if push:
        ran = subprocess.run(["git", "push", "origin", BRANCH], cwd=HERE)
        if ran.returncode != 0:
            raise SystemExit("The push didn't go through; the commit is still saved on gh-pages for next time.")
        print("Sent to GitHub. The site updates within a minute or two.")
    else:
        print(f"Not sent anywhere yet. To put it online: python3 publish.py --push  (or: git push origin {BRANCH})")


if __name__ == "__main__":
    os.chdir(HERE)
    main()
