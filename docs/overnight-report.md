# Overnight report

Run started 2026-12-07 on branch `overnight` (made from `main` at c2ae30a). The plan is `docs/overnight-plan.md`.
Pushes go only to `origin/overnight`. Nothing goes to `main`: no merge, no pull request, no deploy.

## Summary

(Filled in at the end of the run.)

## Stage 0: Safety (done)

- Read CLAUDE.md, docs/how-it-works.md and docs/plan-next-stages.md.
- Uncommitted work from before the run: only `docs/overnight-plan.md`. It was committed as it was, with the push lines
  changed to "push only to origin/overnight" as asked.
- An earlier commit on this branch (the "every stage blocked" report, made when the plan file was missing) had the
  owner's real email as its author. It had never been pushed, so its author was changed to the GitHub noreply
  address before any push. Every commit in this run uses the noreply address.
- `data/` copied to `data-backup-overnight/` (8.4 MB). `.gitignore` now ignores it (`git check-ignore` confirms).
- `NOTES_FOLDER=off` and `ALERTS=off` from the shell win over `.env`: `envfile.py` uses `os.environ.setdefault`, so a value
  that is already set is never replaced. Checked for real: `notes.NOTES_FOLDER` was `off` and `ALERTS` was `off`.
- Starting tests: `python3 -m unittest discover tests` ran 230 tests, OK.
- Starting findings in `data/findings.json`: 161 in all.

| rule | high | medium | low |
|---|---|---|---|
| 8k_near_insider_trades | 0 | 0 | 2 |
| activist_stake | 0 | 1 | 0 |
| convergence | 1 | 17 | 0 |
| debt_vs_cash | 0 | 1 | 6 |
| impairment | 0 | 2 | 0 |
| insider_cluster | 1 | 1 | 0 |
| inventory_vs_revenue | 3 | 0 | 2 |
| large_sale | 8 | 9 | 2 |
| margins | 3 | 2 | 3 |
| market_extreme | 0 | 5 | 7 |
| planned_sale | 0 | 3 | 2 |
| receivables_vs_revenue | 1 | 1 | 6 |
| revenue_profit_split | 4 | 6 | 1 |
| risk_factor_changes | 0 | 5 | 16 |
| sector_outlier | 4 | 3 | 0 |
| share_count | 0 | 3 | 15 |
| short_volume | 0 | 2 | 2 |
| stake_change | 0 | 0 | 11 |

(These are counts of findings only, no FINRA or FRED values.)

## Stage 1: Findings log (done)

What changed and why:
- New `findings/log.py`. `findings.json` is rewritten every check, so nothing remembered when a finding first appeared.
  Each check now appends to `data/findings_log.jsonl` (git-ignored, local only): one "check" line with every rule's
  version, and one line per finding that is new or changed strength. Each finding line has first-seen date, ticker,
  rule, rule version, strength, sentence, key numbers, link and a stable ID.
- The ID is rule + ticker + source link (the same identity `findings/alerts.py` already uses), so a re-worded sentence or
  a moved sector median is not a new event. A strength change is.
- The first run is marked "already there when logging started". When a rule's number in `RULE_VERSIONS` goes up,
  findings it newly produces are marked "rule changed (not company news)".
- Wired into `run_check()` in its own `try`, so a log problem prints one line and the check carries on.
- README: the two test counts (229 and 230) were stale. `readme_numbers.py` now counts the tests and writes the real
  number into both places; run it after adding tests.

Real results:
- Started the real log from the saved findings: 161 lines, all "already there when logging started". Running it a
  second time added 0 lines.
- Tests: 242, OK (10 new log tests, 2 new README tests).

Read first: `findings/log.py`, `tests/test_findings_log.py`.

## Decisions for Gio

- The old "every stage blocked" report on this branch was replaced by this one. Its commit is still in the history.
- Findings log: a finding is identified by rule + ticker + link. A convergence finding takes its link from one of the
  findings behind it, so if a newer finding becomes its lead, it is logged again as a new event. Left as is: simplest,
  and it never loses an event.
- The log does not record findings disappearing. Only appearances and strength changes, as the plan asks.

## Not checked

(Nothing yet.)
