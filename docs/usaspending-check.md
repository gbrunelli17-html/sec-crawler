# USAspending.gov: a research check (not in the app)

**First pass, 2026-12-07. Research only: nothing here is used by the crawler.**

The question: could the crawler show how much US federal contract money goes to a watched company, from an official
public API? Tried on Lockheed Martin, Boeing and Palantir.

## What was checked

- The endpoint list at <https://api.usaspending.gov/docs/endpoints> (136 `/api/v2/` endpoints). No key, no login.
- Three endpoints with real requests (plain `curl`, a generic client name, no personal details):
  - `POST /api/v2/recipient/`: find a company's recipient records by name.
  - `GET /api/v2/recipient/children/<UEI>/`: the child entities under a parent.
  - `POST /api/v2/search/spending_over_time/`: obligations by fiscal year, filtered by recipient and award type
    (contracts = award type codes A, B, C, D).

## What came back

Searching by name returns several records per company: one **parent** ("P") and child entities ("C"), each with a
UEI (the government's entity ID). The parent's totals include its children: Palantir's parent showed $2.05B over the
latest 12 months, and its two children were $1.47B (Palantir USG Inc) and $0.58B (Palantir Technologies Inc.).
Searching spending by the parent's UEI (FY2026: $2.287B) also came out above the child alone ($1.724B).

Contract obligations by federal fiscal year (October to September), searched by the parent UEI:

| Fiscal year | Lockheed Martin (ZFN2JJXBLZT3) | Boeing (NU2UC8MX6NK1) | Palantir (FSY4LVSBGWB7) |
| --- | --- | --- | --- |
| 2022 | $46.63B | $16.45B | $0.38B |
| 2023 | $35.60B | $23.78B | $0.35B |
| 2024 | $31.65B | $20.73B | $0.54B |
| 2025 | $64.75B | $22.55B | $1.02B |
| 2026 | $52.29B | $30.06B | $2.29B |

## Things that would trip the crawler up

- **Names collide.** Searching "PALANTIR" also finds "PALANTIR.NET INC", a different company. A ticker would need a
  hand-checked parent UEI (for example in `watchlist.txt`), never a name search.
- **Obligations aren't revenue.** An obligation is money the government committed in that year, including changes
  to old contracts; it can be negative (de-obligations), and a multi-year contract can land in one year. Lockheed's
  jump from $31.65B to $64.75B is the kind of swing that comes from timing, not a change in the business.
- **Different calendar.** Federal fiscal years end September 30, not the company's quarter ends.
- **Lag.** Recent months fill in late, so the latest fiscal year is likely incomplete.
- **Parent records change.** Mergers and re-registrations move child entities between parents.

## Would it fit?

It meets the project's rules: an official, free, public API with no login and no paywall, and the numbers could be
saved. A possible future step is a "government contracts" panel per company (yearly obligations from a hand-checked
parent UEI, with the caveats above). Whether that's worth adding is Gio's call; it wasn't added to the app.
