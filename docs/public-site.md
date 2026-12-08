# Putting the dashboard online (free)

The dashboard is one HTML file, so it can be hosted as a plain static page: no server, no database. This guide
says what's ready, what's left out of the public copy and why, and the steps that need your own accounts.
The free route is GitHub Pages, from the repo you already have. Vercel is described after it as another option.

Nothing is online yet. Publishing is your call, made by you, from your account.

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

`public/` and `.vercel/` are git-ignored, so the built page never goes into the main branch; only `publish.py` puts
a copy on the separate `gh-pages` branch.

## What the public page contains, source by source

| Source | On the public page | Terms, as checked on 2026-12-07 |
| --- | --- | --- |
| SEC EDGAR | filings, numbers, insider trades, quoted lines from filings | US government data, public |
| SEC frames | where each company sits among all large companies | same |
| GDELT | news counts per company, and headline links | free to republish, including commercially, with a citation and a link to gdeltproject.org (the footer has both). The terms don't name the news API specifically, and the headlines and links belong to the news sites they point to |
| FINRA | nothing | personal use only |
| FRED | nothing | see "Adding FRED later" below |

## Free hosting with GitHub Pages (recommended)

The repo is already public on GitHub, and GitHub Pages hosts a public repo's static page for free. No new
account, no new tool.

1. **Build, check and save the page** (no SEC requests; it publishes what the last check saved):

   ```bash
   python3 sec_crawler.py      # a fresh check first, if you want today's data
   python3 publish.py          # builds public/index.html, checks it, saves it on the gh-pages branch
   ```

   `publish.py` stops and saves nothing if the page holds any value from `.env`, a personal email address, a
   `/Users/...` path, FINRA data, the FRED box or the Run panel. The `gh-pages` branch holds only `index.html`
   and an empty `.nojekyll` file: never the code, `data/` or `.env`. Your working folder isn't touched.

2. **Send it to GitHub:** `python3 publish.py --push` (or `git push origin gh-pages`).

3. **Switch Pages on, once:** on GitHub, open the repo's **Settings → Pages**, set **Source** to "Deploy from
   a branch", pick **gh-pages** and **/ (root)**, and save. A minute later the site is at
   `https://<your GitHub name>.github.io/sec-crawler/`.

After that, `python3 publish.py --push` updates the site whenever you want. The page is about 9 MB; GitHub
Pages allows sites up to 1 GB and files up to 100 MB.

## Another option: Vercel

1. **Make a Vercel account** at vercel.com (the free Hobby plan is enough for one static page). Vercel's Hobby
   plan is for non-commercial, personal projects.
2. **Install the Vercel command-line tool**: `npm i -g vercel` (needs Node.js), then `vercel login`.
3. **Build and deploy from your Mac:**

   ```bash
   python3 sec_crawler.py            # a fresh check first
   python3 sec_crawler.py --public   # build public/index.html
   vercel deploy public --prod       # the first time, it asks a few setup questions
   ```

   Vercel prints the site's address. Repeat the last two lines whenever you want the page updated.

That's the whole setup. It runs from your Mac, so your SEC contact details and keys never leave `.env`: no
GitHub secrets and no cloud copy of anything.

## Optional: update it every day

Once the steps above work, the daily scheduled check (`python3 schedule.py install`) could also run the two
deploy lines after each check (`python3 publish.py --push` for GitHub Pages; Vercel needs a token saved on
your Mac). That publishes without you looking first, so it's left for you to decide.

(Running the whole crawler in the cloud, for example on GitHub Actions, would need your SEC contact as a cloud
secret, and the SEC caches, Form 4 history and news would start from zero there. Running from your Mac keeps it
simple.)

## Adding FRED later

FRED's terms allow showing its numbers to other people, with conditions: show the notice ("This product uses
the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis."), link to FRED's terms
of use, and have a privacy policy if the site collects any information about visitors. The project's rule is also
that FRED numbers are never saved, so they'd have to be fetched fresh when someone opens the page. On Vercel that
means a small server function holding your key, not part of the static page. That's a separate step for later.

## Before you publish

- Open `public/index.html` in a browser and look it over.
- The page says "Not investment advice" in the footer, and the findings say what happened, not what to do.
- Anyone with the address will be able to see it. Keeping it on your Mac (`--serve`) stays private.
