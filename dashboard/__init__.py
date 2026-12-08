"""
dashboard/: the page the crawler builds (dashboard.html).
  template.py  the page itself: layout, styles, the spider and the live crawl (HTML + CSS + JavaScript)
  view.py      the "What stands out" section: charts, overview cards, company deep-dives
  settings.py  the Settings drawer, pop-out windows, pins, filings search (runs only in the browser)
sec_crawler.py's write_dashboard() fills the template in.
"""
