# The public copy of the dashboard (kept private)

`python3 sec_crawler.py --public` builds a copy of the dashboard with the personal-use-only parts taken out. This
guide says what's left out and why.

**Nothing is online, and that's on purpose: the dashboard is kept private.** The copy stays on this Mac in
`public/` (git-ignored). A public GitHub Pages copy was tried on 2026-12-08 and taken down the same day. Don't
put it online without the owner saying so first, and if hosting is ever wanted, it has to be visible only to
the owner.

## What's ready

```bash
python3 sec_crawler.py --public
```

This builds `public/index.html` from your saved data (no SEC requests). It's the same dashboard, with these
differences:

| Left out | Why |
| --- | --- |
| FINRA short volume and short interest (charts, findings, company panels) | FINRA's terms allow personal, non-commercial use and don't allow passing the data on |
| The FRED economy box | FRED's numbers are never saved; the box only works with the local server (`--serve`) |
| Auto-refresh | a public page doesn't run checks |

Because FINRA findings are left out, the "several sources lined up" scores are worked out without them, so a few
companies can score lower than on your own copy.

Before saving, the build looks for anything FINRA-specific (links to FINRA's files, the short volume and short
interest labels). If it finds any, it stops and saves nothing. Filings that just *name* FINRA (it regulates
brokers, so Robinhood's risk factors mention it) are fine: that's SEC filing text.

`public/` is git-ignored, so the built page never goes into the repo. `python3 check_public.py` builds it and
checks it again for anything private (a `.env` value, a personal email, a `/Users/` path, FINRA, FRED, the Run
panel). It never uploads or pushes anything.

## What the public page contains, source by source

| Source | On the public page | Terms, as checked on 2026-12-07 |
| --- | --- | --- |
| SEC EDGAR | filings, numbers, insider trades, quoted lines from filings | US government data, public |
| SEC frames | where each company sits among all large companies | same |
| GDELT | news counts per company, and headline links | free to republish, including commercially, with a citation and a link to gdeltproject.org (the footer has both). The terms don't name the news API specifically, and the headlines and links belong to the news sites they point to |
| FINRA | nothing | personal use only |
| FRED | nothing | see "Adding FRED later" below |
