"""
findings/: spots what stands out in the data the crawler saved.
  rules.py        filing and insider rules, how rare each finding is, build_findings() that runs them all
  accounting.py   checks over each company's quarterly history
  convergence.py  when several independent kinds of source line up (runs last)
Print the findings from saved data with:  python3 -m findings
"""
