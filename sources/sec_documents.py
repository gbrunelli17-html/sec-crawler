"""
sources/sec_documents.py: reads the actual filing documents, the way the SEC shows them.

For the live crawl, the crawler downloads each recent 10-Q / 10-K / 8-K / Form 4 and finds the real lines (with page
numbers) where the numbers appear. Each number is checked against the tagged XBRL value (reports) or the saved
trade data (Form 4s). Only the matched lines and a few around them are kept, never the whole document.

Moved out of sec_crawler.py to keep that file shorter; sec_crawler imports what it needs from here.
"""

import re
from html.parser import HTMLParser


def get(url):
    """Fetch through sec_crawler.get(): the one place that keeps every SEC request under 10 a second.
    Imported when first used, because sec_crawler imports this file too."""
    import sec_crawler
    return sec_crawler.get(url)


def get_document(url):
    """Through sec_crawler.get_document(): a document two readers need is only downloaded once per check."""
    import sec_crawler
    return sec_crawler.get_document(url)


DOC_DAYS = 180     # press releases and risk-factor scans: filings from the last ~6 months
READ_DAYS = 400    # the crawler reads the actual document of any saved filing from the last ~13 months
NUM_RE = re.compile(r"\(?\$?\s?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\)?%?")
DOC_TERMS = {
    "Revenue": ["total revenue", "total net revenue", "net revenue", "revenues", "revenue", "total net sales", "net sales"],
    "Net income": ["net income", "net earnings"],
    "Operating income": ["operating income", "income from operations", "operating profit"],
    "Diluted EPS": ["diluted"],
    "Revenue under contract, not yet delivered": ["remaining performance obligation"],
    "Cash": ["cash and cash equivalents"],
    "Share repurchases": ["repurchase", "repurchased", "buyback"],
    # evidence lines (EVIDENCE_METRICS in sec_crawler.py): what some findings rest on
    "Inventory": ["inventories", "inventory"],
    "Receivables": ["accounts receivable", "receivables"],
    "Gross profit": ["gross margin", "gross profit"],
    "Diluted shares": ["diluted"],
    "Long-term debt": ["long-term debt", "term debt"],
    "Impairment": ["impairment"],
}
BLOCK_TAGS = {"p", "div", "tr", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section"}
VOID_TAGS = {"br", "hr", "img", "meta", "link", "input", "col", "area", "base", "wbr"}


NUMBER_CHECK_V = 4   # 2: the document's stated scale and real rounding (was: any of 3 scales, 0.5%, sign ignored).
                     # 3: also finds the evidence lines (inventory, receivables, gross profit, diluted shares, debt).
                     # 4: more heading shapes ("Millions of dollars"), a document-wide scale, "income (loss)" rows.
                     # Bump to re-read saved 10-Q/10-K documents with a new number check.
DOC_VERSION = 3   # bump to re-read filings whose text couldn't be read before (3: Form 4s and older filings too)
F4_RETRY = 1   # bump to give Form 4s that couldn't be read another try with an improved reader

# hidden parts of a filing that aren't meant to be read: the XBRL data header, scripts, styles
HIDDEN_RE = re.compile(r"<ix:header\b.*?</ix:header>|<script\b.*?</script>|<style\b.*?</style>", re.S | re.I)


class _TextOut(HTMLParser):
    """Filing HTML -> plain text lines, with \\f at page breaks.
    join_source_lines: treat line breaks in the HTML source as spaces, as a browser does. Some Form 4s (the older
    X05 layout, e.g. Tesla and Deere) put each table cell on its own source line, which split one trade row into
    many lines. Only used for Form 4s, so reports and 8-Ks are read exactly as before."""
    def __init__(self, join_source_lines=False):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.join, self.pre = join_source_lines, 0   # pre: inside <pre>, where line breaks are real

    def handle_starttag(self, tag, attrs):
        style = (dict(attrs).get("style") or "").replace(" ", "").lower()
        if style and re.search(r"page-break-before:always|break-before:page", style):
            self.out.append("\n\f\n")
        if tag == "pre":
            self.pre += 1
        if tag in BLOCK_TAGS:
            self.out.append("\n")
        if tag == "hr" and re.search(r"page-break-after:always|break-after:page", style):
            self.out.append("\n\f\n")
        elif style and re.search(r"page-break-after:always|break-after:page", style):
            self.pending_break = True

    def handle_endtag(self, tag):
        if tag == "pre":
            self.pre = max(0, self.pre - 1)
        if tag in ("td", "th"):
            self.out.append("  ")
        elif tag in BLOCK_TAGS:
            self.out.append("\n")
        if getattr(self, "pending_break", False) and tag in ("div", "p"):
            self.out.append("\n\f\n")
            self.pending_break = False

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_data(self, data):
        if self.join and not self.pre:
            data = data.replace("\r", " ").replace("\n", " ")
        self.out.append(data)


def html_lines(src, join_source_lines=False):
    src = HIDDEN_RE.sub(" ", src)
    p = _TextOut(join_source_lines)
    p.feed(src)
    lines, page = [], 1
    for raw in "".join(p.out).split("\n"):
        if "\f" in raw:
            page += 1
            continue
        t = re.sub(r"\s+", " ", raw.replace("\xa0", " "))
        t = re.sub(r"\$ (\d)", r"$\1", t)
        t = re.sub(r"\( (\d)", r"(\1", t)
        t = re.sub(r"(\d) \)", r"\1)", t).strip()
        if t:
            lines.append((t, page))
    return lines, page


def num_val(s):
    neg = "(" in s
    try:
        v = float(re.sub(r"[^0-9.]", "", s))
    except ValueError:
        return None
    return -v if neg else v


def row_numbers(text):
    """Numbers on a line, only if it reads like a table row (numbers at the end)."""
    nums = [n for n in NUM_RE.findall(text) if re.search(r"\d{2,}|\d\.\d", n) and not re.fullmatch(r"(19|20)\d\d", re.sub(r"\D", "", n))]
    if not nums:
        return []
    last = text.rfind(nums[-1]) + len(nums[-1])
    if len(re.findall(r"[a-z]", text[last:], re.I)) >= 3 or len(text) >= 140:
        return []
    return [n.strip() for n in nums]


SCALES = {"thousand": 1e3, "million": 1e6, "billion": 1e9}
SCALE_NAMES = {1: "units", 1e3: "thousands", 1e6: "millions", 1e9: "billions"}
SCALE_LOOKBACK = 200   # how many lines above a number to look for its table's "(in millions)" heading


# a heading that says what a table's money is counted in. Seen in real filings: "(In millions, except per share)",
# "(Tabular dollars in millions...)", "($ in millions)", "(Millions of dollars...)", "Millions of Dollars",
# "(MILLIONS, EXCEPT PER SHARE DATA)". Not a scale: "million barrels of oil equivalent", "thousand cubic feet".
HEADING_RE = re.compile(r"\bin\s+(thousand|million|billion)s\b"
                        r"|^\(?\s*\$?\s*(thousand|million|billion)s\b(?!\s+of\s+(?!(?:u\.?s\.?\s+)?dollars))", re.I)


def heading_scale(text):
    """1e3 / 1e6 / 1e9 if this line is a scale heading, else None."""
    m = HEADING_RE.search(text)
    return SCALES[(m.group(1) or m.group(2)).lower()] if m else None


def stated_scale(lines, li, token):
    """What the document says its number `token` on line `li` is counted in: 1e3, 1e6, 1e9, or None if it doesn't say.
    "$65.3 billion" on the line itself wins; then the nearest scale heading above it; and if there's none close by,
    the document's one scale, if every heading in it says the same thing."""
    text = lines[li][0]
    m = re.search(re.escape(token.strip()) + r"\s*(thousand|million|billion)s?\b", text, re.I)
    if m:
        return SCALES[m.group(1).lower()]
    for j in range(li, max(-1, li - SCALE_LOOKBACK), -1):
        scale = heading_scale(lines[j][0])
        if scale:
            return scale
    everywhere = {heading_scale(t) for t, _ in lines} - {None}
    return everywhere.pop() if len(everywhere) == 1 else None


def shown_number(doc_s):
    """A number as printed: (size, decimals shown, shown as negative?). "(1,234.5)" -> (1234.5, 1, True)."""
    digits = re.sub(r"[^0-9.]", "", doc_s)
    try:
        size = float(digits)
    except ValueError:
        return None
    decimals = len(digits.split(".")[1]) if "." in digits else 0
    negative = "(" in doc_s or doc_s.strip().lstrip("$").startswith(("-", "\u2212"))
    return size, decimals, negative


def check_number(doc_s, value, unit, scale, line=""):
    """Is the number printed in the document (doc_s) the number the company tagged (value)?
    Returns (status, why): "match", "double-check" (close, but something is unclear), or "no".
    - The document's stated scale decides the size; per-share numbers have no scale.
    - Only the rounding that the shown digits explain is allowed: 11,630 in millions covers 11,629.5M to 11,630.5M.
    - A loss is not a profit: brackets (or a row labelled "loss") must agree with the sign of the tagged number."""
    shown = shown_number(doc_s)
    if shown is None or value is None:
        return "no", ""
    size, decimals, negative = shown
    if not negative and re.search(r"\bloss", line, re.I) and not re.search(r"\b(income|earnings|profit)\b", line, re.I):
        negative = True   # a "Net loss 432" row shows a loss without brackets ("Net income (loss)" could be either)
    if unit == "USD/shares":
        scales, stated = [1], True
    elif scale:
        scales, stated = [scale], True
    else:
        scales, stated = [1, 1e3, 1e6, 1e9], False
    for s in scales:
        allowed = 0.5 * 10 ** -decimals * s * (1 + 1e-9)   # half of the last digit shown, at this scale
        if abs(size * s - abs(value)) <= allowed:
            if negative != (value < 0):
                what = "a loss" if value < 0 else "a profit (or a positive number)"
                return "double-check", f"the size matches, but the company reported {what} and the document shows the opposite sign"
            if not stated:
                return "double-check", f"matches only if the figure is in {SCALE_NAMES[s]}; the document doesn't say what scale it uses"
            return "match", ""
    return "no", ""


def snippet_at(lines, i):
    t, page = lines[i]
    if re.match(r"^[a-z$(0-9]", t) and i > 0 and lines[i - 1][1] == page:
        t = lines[i - 1][0] + " " + t
    if i + 1 < len(lines) and lines[i + 1][1] == page and not re.search(r"[.!?]$", t):
        t += " " + lines[i + 1][0]
    return t[:258] + "…" if len(t) > 260 else t


def read_document(f):
    """Download the filing and find where its numbers (or 8-K items) are, with page numbers."""
    src = get_document(f["link"]).text
    lines, pages = html_lines(src)
    if not lines:
        return None
    wanted = []   # (word, terms, value, unit)
    if f["form"] in ("10-Q", "10-K"):
        for n in (f.get("numbers") or []) + (f.get("evidence_numbers") or []):
            wanted.append((n["label"], DOC_TERMS.get(n["label"], [n["label"].lower()]), n["now"], n["unit"]))
        wanted.append(("Share repurchases", DOC_TERMS["Share repurchases"], None, None))
        wanted.append(("Impairment", DOC_TERMS["Impairment"], None, None))   # quoted, not checked: the charge is year-to-date
    else:   # 8-K: find each item heading
        for c in [c.strip() for c in (f.get("items") or "").split(",") if c.strip()]:
            wanted.append((f"Item {c}", [f"item {c}"], None, None))
    return find_hits(lines, pages, wanted, f["form"])


def find_hits(lines, pages, wanted, form):
    """Find each wanted thing in a document's lines, with page numbers, and build the page the spider walks.
    wanted: [(word, terms, value, unit)]; value is the reported number to verify, or None.
    Split out of read_document so press releases can be read the same way."""
    hits, missing, used = [], [], set()
    for wi, (word, terms, value, unit) in enumerate(wanted):
        exact, maybe, fallback, best_score = None, None, None, None   # maybe: close, but needs a double-check
        for li, (t, page) in enumerate(lines):
            if li in used:
                continue
            low = t.lower()
            term = next((x for x in terms if x in low), None)
            if not term:
                continue
            nums = row_numbers(t)
            if value is not None:
                # the line with the exact reported number is the one we want; take the first one
                for j, n in enumerate(nums):
                    if check_number(n, value, unit, None, t)[0] == "no":
                        continue   # no scale at all would make these the same: skip the slower scale lookup
                    status, note = check_number(n, value, unit, stated_scale(lines, li, n), t)
                    if status == "match":
                        exact = (li, nums[j:j + 2])
                        break
                    if status == "double-check" and maybe is None:
                        maybe = (li, nums[j:j + 2], note)
                if exact:
                    break
                if fallback is None and nums and low.startswith(term):
                    fallback = (li, nums[:2])
            else:
                score = (10 if nums else 0) + (5 if low.startswith(term) else 0) - min(8, len(t) / 40)
                if best_score is None or score > best_score:
                    fallback, best_score = (li, nums[:2]), score
        pick = exact or (maybe[:2] if maybe else None) or fallback
        if not pick:
            missing.append(word)
            continue
        li, nums = pick
        check = ("match" if exact else "double-check" if maybe else "no match") if value is not None else None
        used.add(li)
        t, page = lines[li]
        sentence = not nums
        label = word if sentence else (t[:t.find(nums[0])].rstrip(" $(:.") or word)[:70]
        hits.append({"k": f"q{wi}", "word": word, "li": li, "page": page, "label": label,
                     "nums": [] if sentence else nums,
                     # for an 8-K item, the news is in the paragraph under the heading
                     "snippet": (snippet_at(lines, li) if form != "8-K" else
                                 (t + " " + lines[li + 1][0] if li + 1 < len(lines) and lines[li + 1][1] == page else t)[:260]) if sentence else "",
                     "line": t[:220], "verified": exact is not None, "checkable": value is not None,
                     **({"check": check, "check_note": maybe[2] if check == "double-check" else ""} if check else {})})
    hits.sort(key=lambda h: h["li"])
    if not hits:
        return None
    return build_view(lines, pages, hits, missing, [w[0] for w in wanted])


def build_view(lines, pages, hits, missing, asked):
    """The page the spider walks: each match (hits carry their line number as "li") plus a few real lines around it."""
    keep = sorted({i for h in hits for i in range(h["li"] - 3, h["li"] + 3) if 0 <= i < len(lines)})
    view, prev, prev_page = [], -2, 0
    by_li = {h["li"]: h for h in hits}
    for i in keep:
        t, page = lines[i]
        if page != prev_page:
            view.append({"type": "page", "page": page})
        elif i != prev + 1:
            view.append({"type": "gap"})
        view.append({"type": "hit", "k": by_li[i]["k"]} if i in by_li else {"type": "ctx", "text": t[:160]})
        prev, prev_page = i, page
    for h in hits:
        del h["li"]
    return {"pages": pages, "hits": hits, "missing": missing, "view": view, "asked": asked}


def read_form4_document(f):
    """The actual Form 4, as the SEC shows it: find who filed it, each trade's row in Table I, and any footnote
    about a 10b5-1 trading plan. Each trade row is checked against the trade data saved from the same filing."""
    src = get(f["link"]).content.decode("utf-8", "replace")   # the SEC sends no character set; the page is UTF-8
    lines, pages = html_lines(src, join_source_lines=True)
    if not lines:
        return None
    ins = f["insider"]
    hits, missing, asked, used = [], [], [], set()

    def sentence(k, word, li):
        used.add(li)
        t, page = lines[li]
        hits.append({"k": k, "word": word, "li": li, "page": page, "label": word, "nums": [], "snippet": snippet_at(lines, li),
                     "line": t[:220], "verified": False, "checkable": False})

    # who filed it: the reporting person's name, on its own line near the top
    asked.append("Reporting person")
    name = set(ins["owner"].lower().replace(",", " ").split())   # the form writes names surname first
    li = next((i for i, (t, _) in enumerate(lines[:60]) if set(t.lower().replace(",", " ").split()) == name), None)
    if li is None:
        missing.append("Reporting person")
    else:
        sentence("own", "Reporting person", li)

    # each trade: the row with its date and share count; the price on that row should match too
    for i, tx in enumerate(ins["txs"][:6]):
        y, m, d = tx["date"].split("-")
        when = f"{m}/{d}/{y}"   # how the form writes dates
        word = f"{tx['label']} {when}"
        asked.append(word)
        for li, (t, page) in enumerate(lines):
            if li in used or when not in t:
                continue
            after = t[t.find(when) + len(when):]
            toks = re.findall(r"\$?[\d,]+(?:\.\d+)?", after)
            num = lambda x: float(x.lstrip("$").replace(",", ""))
            share_tok = next((x for x in toks if not x.startswith("$") and abs(num(x) - tx["shares"]) <= max(0.01, tx["shares"] * 1e-4)), None)
            if not share_tok:
                continue
            price_tok = next((x for x in toks if x.startswith("$")), None)
            # the form rounds prices to the cent; a gift or award shows $0 or no price
            price_ok = abs((num(price_tok) if price_tok else 0) - (tx["price"] or 0)) < 0.01
            used.add(li)
            hits.append({"k": f"tx{i}", "word": word, "li": li, "page": page, "label": (t[:t.find(when)].strip() or tx["label"])[:60] + " " + when,
                         "nums": [share_tok] + ([price_tok] if price_tok else []), "snippet": "", "line": t[:220],
                         "verified": bool(price_ok), "checkable": True})
            break
        else:
            missing.append(word)

    # a footnote saying the trade was made under a pre-arranged plan (quoted as written, not interpreted)
    li = next((i for i, (t, _) in enumerate(lines) if i not in used and "10b5-1" in t and not t.lower().startswith("check this box")), None)
    if li is not None:
        asked.append("Trading plan note")
        sentence("plan", "Trading plan note", li)
    hits.sort(key=lambda h: h["li"])
    if not any(h["checkable"] for h in hits):
        return None   # no trade rows found: better to show nothing than a half-read form
    return build_view(lines, pages, hits, missing, asked)


# ---------------- Form 144 and Schedule 13D / 13G, as the SEC shows them ----------------
# Both are forms with a label on one line and its value on a line just below it (checked on a real PLTR Form 144
# and the real BRK-B 13D). Each value is checked against what the crawler saved from the same filing's XML.

OWNER_DOC_V = 2   # Form 144 / Schedule 13 document readers. 2: a Form 144 row per class of shares, checked as a sum
TOKEN_RE = re.compile(r"\$?\d[\d,]*(?:\.\d+)?(?:\s?%)?")


def _tokens(text):
    return [x.strip() for x in TOKEN_RE.findall(text)]


def _token_is(tok, value, slack=0.0):
    """Does a printed number ("182,140.00", "38.4 %", "$233,893.71") equal `value`, give or take `slack`?"""
    try:
        return abs(float(tok.replace(",", "").replace("$", "").replace("%", "").strip()) - value) <= slack + 1e-9
    except ValueError:
        return False


def _same_text(a, b):
    return " ".join(a.lower().replace(",", " ").split()) == " ".join(b.lower().replace(",", " ").split())


def _below(lines, label_re, test, start=0, within=6):
    """The first line (within `within` lines) under a label matching label_re, from line `start` on, that passes test."""
    for i in range(start, len(lines)):
        if re.search(label_re, lines[i][0], re.I):
            return next((j for j in range(i + 1, min(len(lines), i + 1 + within)) if test(lines[j][0])), None)
    return None


def _hit(lines, k, word, li, nums=(), verified=False, checkable=False):
    t, page = lines[li]
    return {"k": k, "word": word, "li": li, "page": page, "label": word, "nums": list(nums),
            "snippet": "" if nums else t[:260], "line": t[:220], "verified": verified, "checkable": checkable}


def _mdy(iso):
    """2026-12-01 -> 12/01/2026, the way these forms print dates."""
    y, m, d = iso.split("-")
    return f"{m}/{d}/{y}"


def read_form144_document(f):
    """The actual Form 144 (a planned sale): who, their relationship, the shares and market value, and the trading plan
    date if there is one. The shares and value are checked against the numbers saved from the same filing's XML."""
    lines, pages = html_lines(get(f["link"]).content.decode("utf-8", "replace"), join_source_lines=True)
    if not lines:
        return None
    p = f["planned"]
    hits, missing, asked = [], [], []

    def sentence(k, word, label_re, expected):
        asked.append(word)
        li = _below(lines, label_re, lambda t: _same_text(t, expected))
        if li is None:
            missing.append(word)
        else:
            hits.append(_hit(lines, k, word, li))

    sentence("seller", "Seller", r"name of person for whose account", p["seller"])
    if p.get("relationship"):
        sentence("rel", "Relationship", r"^relationship to issuer", p["relationship"])
    # the shares and the market value sit on one row per class of shares in the "Securities Information" table
    # (shares, market value, shares outstanding, date). The saved numbers are the totals over all classes, so the rows
    # are checked by adding them up: two classes of 17,020 shares each make the saved 34,040.
    asked.append("Shares and value")
    section = next((i for i, (t, _) in enumerate(lines) if re.match(r"144: securities information", t, re.I)), None)
    stop = next((i for i, (t, _) in enumerate(lines) if section is not None and i > section
                 and re.match(r"144: securities to be sold", t, re.I)), len(lines))
    rows = [i for i in range(section + 1, stop) if re.fullmatch(r"[\d,.]+ [\d,.$]+ [\d,.]+ \d\d/\d\d/\d{4}", lines[i][0])] \
        if section is not None else []
    if rows:
        toks = [_tokens(lines[i][0]) for i in rows]
        total_ok = (_token_is(str(sum(float(x[0].replace(",", "")) for x in toks)), p["shares"]) and
                    _token_is(str(sum(float(x[1].replace(",", "").replace("$", "")) for x in toks)), p["value"], 0.01 * len(rows)))
        for n, (i, x) in enumerate(zip(rows, toks)):
            word = "Shares and value" + (f" ({n + 1} of {len(rows)})" if len(rows) > 1 else "")
            hits.append(_hit(lines, f"row{n}", word, i, x[:2], verified=total_ok, checkable=True))
    else:
        missing.append("Shares and value")
    for i, d in enumerate(p.get("plan_dates") or []):
        sentence(f"plan{i}", "Trading plan adopted", r"date of plan adoption", _mdy(d))
    hits.sort(key=lambda h: h["li"])
    if not any(h["checkable"] for h in hits):
        return None   # the shares row wasn't found: better to show nothing than a half-read form
    return build_view(lines, pages, hits, missing, asked)


def read_schedule13_document(f):
    """The actual Schedule 13D / 13G (a 5%+ owner): the main owner's cover page block (name, shares owned, percent of
    the class). A filing often lists a parent and its funds; the block for the owner with the largest share is read."""
    lines, pages = html_lines(get(f["link"]).content.decode("utf-8", "replace"), join_source_lines=True)
    if not lines:
        return None
    owners = (f.get("stake") or {}).get("owners") or []
    if not owners:
        return None
    o = max(owners, key=lambda x: x["pct"])
    hits, missing, asked = [], [], ["Reporting person", "Shares owned", "Percent of class"]
    # the owner's own block starts at "Name of reporting person" followed by their name
    name_li = next((j for i, (t, _) in enumerate(lines) if re.search(r"names? of reporting persons?", t, re.I)
                    for j in range(i + 1, min(len(lines), i + 3)) if _same_text(lines[j][0], o["name"])), None)
    if name_li is None:
        return None
    hits.append(_hit(lines, "own", "Reporting person", name_li))
    li = _below(lines, r"aggregate amount beneficially owned", lambda t: bool(_tokens(t)) and len(t) < 40, start=name_li)
    if li is None:
        missing.append("Shares owned")
    else:
        tok = _tokens(lines[li][0])[0]
        hits.append(_hit(lines, "shares", "Shares owned", li, [tok], o["shares"] is not None and _token_is(tok, o["shares"], 0.5), True))
    li = _below(lines, r"percent of class", lambda t: "%" in t or bool(re.fullmatch(r"[\d.\s]+", t)), start=name_li)
    if li is None:
        missing.append("Percent of class")
    else:
        tok = _tokens(lines[li][0])[0]
        hits.append(_hit(lines, "pct", "Percent of class", li, [tok], _token_is(tok, o["pct"], 0.05), True))
    hits.sort(key=lambda h: h["li"])
    return build_view(lines, pages, hits, missing, asked)
