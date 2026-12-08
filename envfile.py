"""
envfile.py: reads private settings from the .env file next to this one.

.env is in .gitignore, so things like your SEC contact and API keys never end up in git.
Each line looks like:
    SEC_USER_AGENT=Your Name you@example.com
    FRED_API_KEY=abc123
Lines starting with # are ignored. A setting already in your shell's environment wins over .env.
"""

import os
from pathlib import Path

ENV_FILE = Path(__file__).parent / ".env"


def load_env():
    if not ENV_FILE.exists():
        return
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env()   # runs once, the first time any file does "import envfile"
