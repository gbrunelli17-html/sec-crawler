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

## Decisions for Gio

- The old "every stage blocked" report on this branch was replaced by this one. Its commit is still in the history.

## Not checked

(Nothing yet.)
