# How it works: one check, start to finish

This is a walk through the code in the order it runs. It's written for someone learning Python: each step says
which file and function does the work, and points out the Python ideas you'll meet there.

You don't have to read it in one go. Each section stands on its own.

## The big picture

```
python3 sec_crawler.py
   │
   ├─ read watchlist.txt ............... which companies to watch      (watchlist.py)
   ├─ turn tickers into SEC ID numbers .. get_ciks()                    (sec_crawler.py)
   ├─ check(): take the lock ............ so two checks never overlap   (sec_crawler.py)
   │    └─ run_check():
   │         ├─ for each company: fetch its filing list, read the new filings   (sec_crawler.py, sources/)
   │         ├─ save everything to data/filings.json
   │         ├─ fetch the outside data: news, short volume, short interest, frames   (sources/)
   │         ├─ run the rules that find what stands out                          (findings/)
   │         ├─ send a Mac alert for new high-strength findings                  (findings/alerts.py)
   │         ├─ add new or changed findings to the findings log                  (findings/log.py)
   │         ├─ draw dashboard.html                                              (dashboard/)
   │         └─ update the Markdown notes                                        (notes.py)
   └─ open the dashboard in your browser
```

Everything the check downloads is saved in `data/`, so the next check only fetches what's new.

## 1. Starting up: which companies?

**File:** `watchlist.py`, read near the top of `sec_crawler.py`.

`watchlist.txt` is a plain text file. `watchlist.parse()` goes through it line by line:

- a line like `[Big tech]` starts a sector;
- a line like `AAPL` adds a company to that sector;
- `ABNB = Airbnb` also says what name to search the news for.

It returns two **dictionaries** (Python's "look up a value by its key" type): `{sector: [tickers]}` and
`{ticker: news name}`. If a line can't be read, it raises a `WatchlistError` that says which line, so a typo
gives you a clear message instead of a crash deep inside the crawler.

> **Python idea: `raise` and custom errors.** `class WatchlistError(ValueError)` makes a new kind of error.
> `load()` catches it and turns it into `SystemExit`, which stops the program with just the message, no long
> traceback.

## 2. Talking to the SEC politely

**File:** `sec_crawler.py`, function `get()`.

Every request to the SEC goes through this one small function. It:

1. stops with a clear message if `SEC_USER_AGENT` is missing from `.env` (the SEC blocks requests without a contact);
2. waits 0.15 seconds, which keeps the crawler well under the SEC's limit of 10 requests a second;
3. asks for the page. Problems that usually pass (a timeout, a dropped connection, "429 too many requests", a 5xx
   server error) get up to three more tries, waiting 2, 6 and then 20 seconds. If the SEC says how long to wait
   (a `Retry-After` header), that wins, up to 2 minutes;
4. never retries a 403. A 403 means the SEC refused, so every SEC request is paused for 30 minutes (the same
   happens if all four tries got a 429). While paused, `get()` raises `SecRefused` without asking, and the check
   stops its SEC part with one line instead of an error per company;
5. counts requests, retries and failures in `STATS`, for the summary at the end of the check.

Having one doorway for all SEC traffic means the speed limit can't be forgotten anywhere.
`sources/sec_documents.py` and `sources/frames.py` both borrow this same `get()`.

`get_ciks()` turns tickers like `AAPL` into the SEC's ID numbers (CIKs). It saves the SEC's list in
`data/tickers_cache.json` and reuses it for a week.

## 3. Only one check at a time

**File:** `sec_crawler.py`, function `check()`.

The daily scheduled check and one you start yourself could overlap and go over the SEC's speed limit together.
So `check()` opens `data/crawler.lock` and asks the operating system for a lock on it (`fcntl.flock`). If
another check already holds the lock, this one prints a line and skips. The lock is let go automatically when
the file closes.

> **Python idea: `with open(...) as lock:`.** The `with` block closes the file for you when it ends, even if
> something inside goes wrong. Here that also releases the lock.

## 4. Reading the filings

**File:** `sec_crawler.py`, function `run_check()`.

This is the main loop. It loads what was saved last time (`data/filings.json`), then for each company:

1. `company_info()` fetches the company's filing list from the SEC.
2. `pick_filings()` keeps a limited number of each form: the latest 10-Q/10-K, a few 8-Ks, and capped numbers of
   Form 4s, Form 144s and 13G/13Ds, **plus everything filed since that company's last complete check** (`last_ok`
   in its record), **plus every Form 4 filed after the newest SEC insider data set** (see section 5). So a long
   break doesn't leave a gap. `last_ok` only moves forward when every kept filing was read; if one failed, the next
   check looks back that far again.
3. For each filing it hasn't read yet, it calls the right reader:

| Form | What it is | Reader |
| --- | --- | --- |
| 10-Q, 10-K | quarterly and yearly reports | `read_numbers()` uses the SEC's XBRL numbers |
| 4 | an insider bought or sold | `read_form4()` |
| 144 | an insider plans to sell | `read_form144()` |
| 13G, 13D | someone owns more than 5% | `read_schedule13()` |
| 4/A | a corrected Form 4 | `read_form4()`, then `link_amendments()` |
| 10-K/A, 10-Q/A, 8-K/A | an amended report or 8-K | nothing read; `link_amendments()` links it |

**Amendments.** A 4/A restates a whole Form 4, so it is saved as a Form 4 marked `amend`. `link_amendments()` finds
the original (same insider, filed on the 4/A's "date of original submission") and moves the original's trades to
`insider_superseded`. Every part of the crawler that adds up trades looks for `insider`, so the trade is counted once,
with the corrected numbers. A 10-K/A, 10-Q/A or 8-K/A keeps its own name and is linked to the filing for the same
period. Its numbers are never read: many amendments only add one part (TSLA's 10-K/A adds only Part III), so they
must not replace the full report.

4. `fetch_document()` reads the actual filing document line by line (`sources/sec_documents.py`) and checks its
   numbers against the SEC's.
5. `xbrl_series.build()` makes the quarter-by-quarter history the accounting checks need. Cash flow statements
   are year to date (3, 6, 9, 12 months), so net income, operating cash flow and capital spending use the kind
   `"ytd"`: each quarter is the year-to-date number minus the one three months shorter, marked derived (hollow
   on the charts). `findings/accounting.py` `cash_vs_profit()` compares the latest four quarters of net income and
   operating cash flow with the four before (not for banks: their cash flow includes trading and lending).
6. `scan_company_text()` reads the words: press releases, risk factors, red-flag phrases (`sources/sec_text.py`).

Each of these is wrapped in `try: ... except Exception as e: print(...)`. If one filing can't be read, it's
marked "not read yet" and retried next time; the rest of the check carries on.

> **Python idea: `try` / `except`.** Code in `try` runs normally. If it raises an error, Python jumps to
> `except` instead of stopping the whole program. This project uses it at every place where something outside
> its control (a website, a file) could fail.

At the end of the loop, everything is written to `data/filings.json`.

## 5. Outside data

**Still in `run_check()`.** Each source has its own file in `sources/` and its own cache in `data/`:

| Source | File | Saved in | How often it changes |
| --- | --- | --- | --- |
| News counts (GDELT) | `sources/news.py` | `news.json` | daily; GDELT often says "too many requests", so it fills in over several checks |
| Short volume (FINRA) | `sources/shorts.py` | `shorts.json` | each trading day |
| Short interest (FINRA) | `sources/short_interest.py` | `short_interest.json` | twice a month |
| All large companies (SEC frames) | `sources/frames.py` | `frames.json` | once a day is enough |
| Insider history (SEC data sets) | `sources/insider_history.py` | `insider_history.json` | a new file each quarter |

Each one has a `refresh(cache, ...)` function that only fetches what isn't saved yet, then the check writes the
cache back. FRED is missing from this list on purpose: its numbers are never saved. `server.py` fetches them
fresh each time you view the page with `--serve`.

**Insider history.** The SEC publishes every Form 3, 4 and 5 as one zip per quarter (the "Insider Transactions
Data Sets"). `insider_history.refresh()` runs before the company loop: it reads the SEC's page for the links,
downloads each of the latest 12 quarters once (about 9 MB each, through `get()`), and keeps only Form 4s and 4/As
about watched companies. The daily check then reads every Form 4 filed after the newest quarter, so the two join
up: three years of trades, plus everything since. If the watch list changes, the history is read again.

The history is only used by the insider rules, as **earlier trades to compare with**. `with_history()` gives them
copies of the saved Form 4s plus the history; a filing saved by the daily check wins over the same accession
number, and a 4/A replaces the Form 4 it amends, so no trade counts twice. The rules still only report trades from
the last 180 days (`INSIDER_RECENT`), so three years of old trades never turn into findings. The insider tape and
company charts show the saved Form 4s only.

## 6. Finding what stands out

**Files:** `findings/rules.py`, `findings/accounting.py`, `findings/convergence.py`.

`build_findings()` builds a list of **rules**, each a name and a small function, then runs them one by one:

```python
rules = [("insider cluster", lambda: insider_clusters(filings, sector_of)),
         ("large sale", lambda: large_sales(filings, sector_of)), ...]
```

> **Python idea: `lambda`.** `lambda: large_sales(filings, sector_of)` is a tiny function with no name. Putting
> the rules in a list like this lets one loop run them all, and catch any one that breaks without losing the
> others.

Every rule builds its findings through `make()`, so they all have the same fields: ticker, date, one plain
sentence, the numbers, a source link, and a strength (low, medium or high) with the rule that set it.

Then `convergence.py` runs last. It looks for companies where several **independent kinds** of source had
findings within 30 days (insider trades, ownership, filing text, financials, 8-Ks, news, short selling). Several
findings of one kind count once, so one busy insider can't make a company look like three signals.

`rank()` sorts the findings strongest first, and they're saved to `data/findings.json`.

## 7. Telling you about new ones

**File:** `findings/alerts.py`.

Before the new findings are saved over the old ones, `alert_new(old, found)` compares the two lists. A finding
is "the same" if it has the same rule, company and source link (not date: some findings are re-dated every day).
If any high-strength finding is new, it shows one Mac notification. The very first check sends nothing.

### The findings log

**File:** `findings/log.py`.

`data/findings.json` is rewritten on every check, so on its own it can't tell you when something first appeared.
`update_log()` adds lines to `data/findings_log.jsonl` (git-ignored, never published): one line per check, and one
line for each finding that is new or whose strength changed. A finding keeps the same ID (`stable_id()`, from its
rule, company and link) even when its sentence is re-worded, so it isn't logged twice. Old lines are never changed.

Each line says why it was logged: "already there when logging started" (the first check), "new", "strength
changed", or "rule changed (not company news)". The last one is for findings that only appear because a rule was
changed: whoever changes a rule raises its number in `RULE_VERSIONS`.

> **Python idea: opening a file with `"a"`.** `open(path, "a")` appends: whatever you write goes after what is
> already there. That's what makes the log safe to keep: there's no step that rewrites old lines.

## 8. Drawing the dashboard

**Files:** `sec_crawler.py` `write_dashboard()`, and the `dashboard/` folder.

- `dashboard/view.py` draws every chart as SVG (shapes written as text), plus the overview cards and each
  company's deep dive.
- `dashboard/template.py` is the page itself: the HTML, CSS and JavaScript, the spider animation and the live
  crawl.
- `dashboard/settings.py` adds the Settings drawer, pop-out windows and pins. Your choices are saved in the
  browser only (`localStorage`), never in a file.
- `dashboard/tape.py`, `heatmap.py`, `coverage.py` and `command_bar.py` each draw one part of the page (the insider
  tape, findings by week, data coverage, and the Jump to… bar). Each file holds its own HTML, CSS and
  JavaScript, so you can read one feature from top to bottom in one place.

The result is one file, `dashboard.html`, that opens with no server. With `--serve`, `server.py` also serves it
at http://127.0.0.1:8000 and adds the fresh FRED numbers.

## 9. The Markdown notes

**File:** `notes.py`.

`write_notes()` writes one note per company into your notes folder (its path is in `.env` as `NOTES_FOLDER`).
In an existing note it only changes the part between `<!-- crawler:start -->` and `<!-- crawler:end -->`, so
anything you wrote yourself is kept.

## 10. The other ways to run it

All in the `if __name__ == "__main__":` blocks at the bottom of `sec_crawler.py`:

| Command | What happens |
| --- | --- |
| `python3 sec_crawler.py` | opens the saved dashboard right away, runs one check, then refreshes it |
| `--loop` | keeps checking every few minutes |
| `--serve` | runs the local server (with fresh FRED numbers) |
| `--daily` | one check with no browser, for the scheduled job (`schedule.py`) |
| `--news` | only catches up on news |

> **Python idea: `if __name__ == "__main__":`.** This is true only when you run the file directly. When another
> file does `import sec_crawler` (the tests, `notes.py`, `python3 -m findings`), these blocks are skipped, so
> importing it never starts a check.

## Where to look when you want to change something

| You want to... | Look in |
| --- | --- |
| watch a different company | `watchlist.txt` |
| change when a rule fires | the numbers at the top of that rule's file, like `CHANGE` in `sources/short_interest.py` |
| add a new rule | `findings/rules.py` (`build_findings` and `make`), then a test in `tests/` |
| change a chart | `dashboard/view.py` |
| change the page layout or colors | `dashboard/template.py` |
| test without the internet | `python3 -m unittest discover tests -v` (made-up data) and `python3 -m findings` (saved data) |
