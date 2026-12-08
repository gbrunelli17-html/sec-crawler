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
}
BLOCK_TAGS = {"p", "div", "tr", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section"}
VOID_TAGS = {"br", "hr", "img", "meta", "link", "input", "col", "area", "base", "wbr"}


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


def same_number(doc_s, value, unit):
    v = num_val(doc_s)
    if v is None or value is None:
        return False
    if unit == "USD/shares":
        return abs(abs(v) - abs(value)) < 0.006
    return any(abs(abs(v) * scale - abs(value)) <= abs(value) * 0.005 for scale in (1, 1e3, 1e6))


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
        for n in f.get("numbers") or []:
            wanted.append((n["label"], DOC_TERMS.get(n["label"], [n["label"].lower()]), n["now"], n["unit"]))
        wanted.append(("Share repurchases", DOC_TERMS["Share repurchases"], None, None))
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
        exact, fallback, best_score = None, None, None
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
                j = next((j for j, n in enumerate(nums) if same_number(n, value, unit)), None)
                if j is not None:
                    exact = (li, nums[j:j + 2])
                    break
                if fallback is None and nums and low.startswith(term):
                    fallback = (li, nums[:2])
            else:
                score = (10 if nums else 0) + (5 if low.startswith(term) else 0) - min(8, len(t) / 40)
                if best_score is None or score > best_score:
                    fallback, best_score = (li, nums[:2]), score
        pick = exact or fallback
        if not pick:
            missing.append(word)
            continue
        li, nums = pick
        used.add(li)
        t, page = lines[li]
        sentence = not nums
        label = word if sentence else (t[:t.find(nums[0])].rstrip(" $(:.") or word)[:70]
        hits.append({"k": f"q{wi}", "word": word, "li": li, "page": page, "label": label,
                     "nums": [] if sentence else nums,
                     # for an 8-K item, the news is in the paragraph under the heading
                     "snippet": (snippet_at(lines, li) if form != "8-K" else
                                 (t + " " + lines[li + 1][0] if li + 1 < len(lines) and lines[li + 1][1] == page else t)[:260]) if sentence else "",
                     "line": t[:220], "verified": exact is not None, "checkable": value is not None})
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
