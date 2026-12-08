"""
sources/sec_text.py: reads the words in SEC filings, not just the tagged numbers.

Three jobs, all plain functions with no downloading (sec_crawler.py fetches the documents and hands
the text lines in), so tests can feed them made-up text:
  1. Press releases: find the EX-99.1 exhibit attached to an 8-K (usually the company's news release).
  2. Risk factors: pull the "Item 1A. Risk Factors" section and compare it with the previous filing.
  3. Red flags: find a few rare phrases that matter when a company actually says them about itself.

A document arrives as lines: [(text, page), ...], the same shape html_lines() in sec_crawler.py makes.
"""

import difflib
import re

VERSION = 2   # v2: risk factors compared by sentence, not paragraph. Bump to re-scan saved filings after changing the rules below

# What the spider looks for in a press release. (word, search terms, reported value, unit):
# value is None because a press release comes out before the 10-Q, so there's no tagged number to check against.
PRESS_WANTED = [
    ("Revenue", ["total revenue", "total net revenue", "revenues", "revenue", "total net sales", "net sales"], None, None),
    ("Net income", ["net income", "net earnings"], None, None),
    ("Operating income", ["operating income", "income from operations"], None, None),
    ("Diluted EPS", ["diluted"], None, None),
    ("Outlook", ["outlook", "guidance", "expects", "expected to"], None, None),
    ("Share repurchases", ["repurchase", "buyback"], None, None),
    ("Dividend", ["dividend"], None, None),
]


# ---------------- 1. press releases ----------------

ROW_RE = re.compile(r'<a href="([^"]+)">([^<]+)</a></td>\s*<td[^>]*>([^<]*)</td>', re.I)


def exhibits_from_index(index_html):
    """The files in a filing, from its -index.html page: [(href, file name, type like 'EX-99.1')].
    (index.json lists the files too, but only this page says which file is which exhibit.)"""
    return [(href, name.strip(), kind.strip()) for href, name, kind in ROW_RE.findall(index_html)]


def pick_press_release(exhibits):
    """EX-99.1 if there is one, else the first other EX-99.x, as long as it's a web page (not an image)."""
    pages = [x for x in exhibits if x[2].upper().startswith("EX-99") and x[1].lower().endswith((".htm", ".html"))]
    return next((x for x in pages if x[2].upper() == "EX-99.1"), pages[0] if pages else None)


# ---------------- 2. risk factors ----------------

RF_START = re.compile(r"^item\s*1a\b[\s.:\-–—]*risk\s+factors", re.I)
RF_END = re.compile(r"^item\s*(1b|1c|2|3|4)\b", re.I)
MIN_PARAGRAPH = 80   # shorter lines are headings, page numbers, table bits


def risk_factor_paragraphs(lines):
    """The paragraphs of the risk-factors section -> ([(text, page)], "ok") or ([], "not found").
    "Item 1A" shows up in the table of contents too, so every heading is tried and the one with the
    most text after it (before the next Item) wins. Some companies only point to another page
    (INTC's 10-Q does), which leaves no real text, so that's "not found", never a guess."""
    best = []
    for i, (text, _) in enumerate(lines):
        if not RF_START.match(text):
            continue
        section = []
        for t, p in lines[i + 1:]:
            if RF_END.match(t) or RF_START.match(t):
                break
            section.append((t, p))
        if sum(len(t) for t, _ in section) > sum(len(t) for t, _ in best):
            best = section
    paragraphs = [(t, p) for t, p in best if len(t) >= MIN_PARAGRAPH]
    return (paragraphs, "ok") if paragraphs else ([], "not found")


SENT_SPLIT = re.compile(r"(?<=[.!?])[\"”’)]*\s+(?=[A-Z“\"(•])")
MIN_SENTENCE = 40   # shorter bits are headings or fragments


def _norm(t):
    """Lowercase, numbers blanked out, punctuation dropped: "fiscal 2025" and "fiscal 2026" read the same."""
    t = re.sub(r"\d[\d,.]*", "#", t.lower())
    return re.sub(r"\s+", " ", re.sub(r"[^a-z# ]", " ", t)).strip()


def sentences(paras):
    """The section as sentences, each with the page it starts on. The paragraphs are joined first,
    because a page break can cut a paragraph (and a sentence) in two."""
    text, starts = "", []   # starts: (character offset, page)
    for t, page in paras:
        starts.append((len(text), page))
        text += t + " "
    out, pos = [], 0
    for sent in SENT_SPLIT.split(text):
        at = text.find(sent, pos); pos = at + len(sent)
        page = next((pg for off, pg in reversed(starts) if off <= at), starts[0][1] if starts else 1)
        sent = sent.strip()
        if len(sent) >= MIN_SENTENCE:
            out.append((sent, page, _norm(sent)))
    return out


def _passages(items):
    """Join changed sentences that sat next to each other into one passage to quote."""
    out = []
    for i, (t, page, _) in items:
        if out and out[-1]["_last"] == i - 1:
            out[-1]["text"] += " " + t; out[-1]["_last"] = i
        else:
            out.append({"text": t, "page": page, "_last": i})
    for x in out:
        del x["_last"]
    return out


def compare_paragraphs(new, old, cutoff=0.85):
    """What's new and what's gone in the risk-factors section, sentence by sentence.
    A sentence counts as kept if the old section has the same one (numbers ignored) or one at least
    `cutoff` alike, so small wording edits don't count. Counts are sentences; the quotes are passages
    (neighbouring changed sentences joined)."""
    ns, os_ = sentences(new), sentences(old)
    old_exact, new_exact = {n for _, _, n in os_}, {n for _, _, n in ns}

    def changed(xs, exact, pool):
        out = []
        for i, x in enumerate(xs):
            if x[2] in exact:
                continue
            if difflib.get_close_matches(x[2], pool, 1, cutoff):
                continue
            out.append((i, x))
        return out

    added = changed(ns, old_exact, [n for _, _, n in os_ if n not in new_exact])
    removed = changed(os_, new_exact, [n for _, _, n in ns if n not in old_exact])
    return {"added": _passages(added), "removed": _passages(removed),
            "n_added": len(added), "n_removed": len(removed), "kept": len(ns) - len(added), "total_old": len(os_)}


# ---------------- 3. red-flag phrases ----------------

# (kind, pattern, strength, plain-English label)
RED_FLAGS = [
    ("going_concern", re.compile(r"substantial doubt[^.]{0,160}going concern|going concern[^.]{0,160}substantial doubt", re.I),
     "high", "Doubt about continuing as a going concern"),
    ("material_weakness", re.compile(r"material weakness(es)?", re.I), "high", "Material weakness in internal controls"),
    # strict on purpose: "restated" alone matched plan and agreement titles in 4 of 60 real filings
    ("restatement", re.compile(r"\brestate(d|ment|ments)?\b[^.]{0,80}\bpreviously issued\b|\bpreviously issued\b[^.]{0,80}\brestate"
                               r"|\brestated to correct\b|\bnon-reliance on previously issued", re.I), "medium", "Restatement of past results"),
    # strict on purpose: "covenant ... breach" matched loan boilerplate and a lawsuit's "implied covenant" claim
    ("covenant", re.compile(r"\b(were|was|are|is) not in compliance with[^.]{0,100}covenant|\b(obtained|received) (a |an )?(waiver|amendment)[^.]{0,100}covenant"
                            r"|\bin (breach|violation) of[^.]{0,60}(financial|debt|loan) covenant", re.I), "medium", "Debt covenant problem"),
]
# "Amended and Restated Credit Agreement" is a document title, not a restatement of results
RESTATED_TITLE = re.compile(r"(amended|amendment)\s*(and|&)\s*restated|\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth)\s+restated"
                            r"|restated\s+(\d{4}\s+)?(\w+\s+){0,3}(certificate|bylaws|articles|agreement|credit|charter|plan|guarantee|indenture|employment)", re.I)
# Standard wording that appears in nearly every filing whatever the company's situation (found by testing
# on real filings): the 10-K cover-page checkbox, and the auditor's description of its own procedures.
BOILERPLATE = re.compile(r"indicate by check mark|risk that a material weakness|a material weakness is a deficiency"
                         r"|reasonable possibility that a material misstatement|error corrections? (are|that are) restatements", re.I)
NEGATION = re.compile(r"\b(no|not|never|without|none|nor|neither)\b", re.I)
HYPOTHETICAL = re.compile(r"\b(may|might|could|would|if|should|can|potential|potentially)\b", re.I)


def _sentence_before(text, start, reach=400):
    """The words just before a match, cut at the start of its sentence."""
    before = text[max(0, start - reach):start]
    cut = max(before.rfind(". "), before.rfind("; "))
    return before[cut + 2:] if cut >= 0 else before


def red_flags(lines, per_kind=3):
    """Lines where the company states one of the red flags about itself. Skips:
      - negations: "we did not identify any material weakness"
      - maybe-language: "we may identify material weaknesses in the future" (risk-factor boilerplate)
      - document titles: "Amended and Restated Credit Agreement"
    Keeps at most `per_kind` quotes of each kind per document."""
    found, count = [], {}
    for text, page in lines:
        if BOILERPLATE.search(text):
            continue
        for kind, pattern, strength, label in RED_FLAGS:
            m = pattern.search(text)
            if not m or count.get(kind, 0) >= per_kind:
                continue
            before = _sentence_before(text, m.start())
            # "not effective because of a material weakness" admits a problem; it isn't a denial
            before = re.sub(r"\bnot\s+effective\b", "ineffective", before, flags=re.I)
            if NEGATION.search(before) or HYPOTHETICAL.search(before):
                continue
            if kind == "restatement" and RESTATED_TITLE.search(text[max(0, m.start() - 20):m.end() + 30]):
                continue
            count[kind] = count.get(kind, 0) + 1
            lo = max(0, m.start() - 140)
            quote = ("…" if lo else "") + text[lo:m.end() + 160].strip() + ("…" if m.end() + 160 < len(text) else "")
            found.append({"kind": kind, "label": label, "strength": strength, "phrase": m.group(0), "quote": quote, "page": page})
    return found
