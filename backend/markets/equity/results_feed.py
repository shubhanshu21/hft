"""Board-meeting notices from NSE's and BSE's public RSS feeds -> var/archive/nse/results_feed.csv.gz (2026-12-04, READ-ONLY TRIAL).

Why: since 2026-12-03 NSE's main site (www.nseindia.in) refused this server, and the results-gap calendar came from
there. The feeds keep only the latest filings, so they are read every 10 minutes (hft-results-feed.timer) and every notice is saved.
Nothing trades on this file yet: after a week it is checked (dated? complete?) before results gap may use it.
Polite by design: honest client name, "only if changed" requests, and on the first refusal (401/403/429) it stops for good and sends
one Telegram -- the NSE archive host also serves the daily price file the live engines need, so it must never be pushed.
Restart after a stop: delete "stopped" from var/db/results_feed_state.json.

    python3 -m markets.equity.results_feed
"""
from __future__ import annotations

import html
import re
from datetime import datetime
from pathlib import Path

import pandas as pd

from core.atomic_io import read_json, write_json
from services.utils import nse_urls
from core.paths import ARCHIVE_ROOT, DB_DIR

NSE_FEED = "/content/RSS/Board_Meetings.xml"                                                # on nse_urls.archives(): board-meeting notices only
FEEDS = {"bse": "https://www.bseindia.com/data/xml/announcements.xml"}                       # every filing: board meetings kept
OUT = ARCHIVE_ROOT / "nse" / "results_feed.csv.gz"
STATE = DB_DIR / "results_feed_state.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; paper-trading RSS reader)", "Accept": "application/rss+xml, application/xml"}
BSE_KEEP = re.compile(r"board meeting|financial result", re.I)
REFUSED = (401, 403, 429)
COLS = ["source", "fetched", "pubdate", "title", "link", "description"]


def read_state(path: Path = STATE) -> dict:
    return read_json(path)


def parse_items(xml: str) -> list[dict]:
    """RSS <item>s as plain text fields (regex, not an XML parser: BSE's feed is not always well-formed)."""
    def field(it, tag):
        m = re.search(rf"<{tag}[^>]*>(.*?)</{tag}>", it, re.S)
        return html.unescape(re.sub(r"\s+", " ", re.sub(r"<!\[CDATA\[|\]\]>", "", m.group(1)))).strip() if m else ""
    return [{k: field(it, t) for k, t in (("title", "title"), ("link", "link"), ("description", "description"), ("pubdate", "pubDate"))}
            for it in re.findall(r"<item>(.*?)</item>", xml, re.S)]


def collect(get=None, out: Path = OUT, state_path: Path = STATE, notify=None, log=print) -> int:
    """One pass over both feeds; returns how many new notices were saved."""
    st = read_state(state_path)
    if st.get("stopped"):
        log(f"results feed: stopped since {st['stopped']} -- not reading")
        return 0
    if get is None:
        import requests
        get = lambda url, headers: requests.get(url, headers=headers, timeout=30)   # noqa: E731
    if notify is None:
        from services.utils import telegram
        notify = telegram.send
    now, rows, lm = datetime.now().isoformat(timespec="seconds"), [], dict(st.get("last_modified") or {})
    for src, url in {"nse": nse_urls.archives(NSE_FEED), **FEEDS}.items():
        try:
            r = get(url, {**HEADERS, **({"If-Modified-Since": lm[src]} if lm.get(src) else {})})
        except Exception as exc:                                        # network trouble is not a refusal: try again next time
            log(f"results feed {src}: {exc!s:.120}")
            continue
        if r.status_code in REFUSED:
            st["stopped"] = f"{now} ({src} answered {r.status_code})"
            write_json(state_path, st)
            from services.utils import telegram
            notify(telegram.problem("Results feed stopped", f"{src.upper()} refused the board-meeting feed (HTTP {r.status_code}). "
                                    "The collector stopped itself and will not ask again; trading is not affected (read-only trial).",
                                    "markets/equity/results_feed.py"))
            log(f"results feed: {src} answered {r.status_code} -- stopped")
            return 0
        if r.status_code != 200:                                        # 304 = not changed
            continue
        if r.headers.get("Last-Modified"):
            lm[src] = r.headers["Last-Modified"]
        rows += [{"source": src, "fetched": now, **it} for it in parse_items(r.text) if src == "nse" or BSE_KEEP.search(it["title"] + it["description"])]
    st["last_modified"] = lm
    write_json(state_path, st)
    if not rows:
        return 0
    old = pd.read_csv(out, dtype=str) if out.exists() else pd.DataFrame(columns=COLS)
    both = pd.concat([old, pd.DataFrame(rows, columns=COLS)]).drop_duplicates(["source", "title", "link", "description", "pubdate"])
    out.parent.mkdir(parents=True, exist_ok=True)
    both.to_csv(out, index=False, compression="gzip")
    added = len(both) - len(old)
    log(f"results feed: +{added} notices (now {len(both)})")
    return added


if __name__ == "__main__":
    import engine.config  # noqa: F401  (loads backend/.env: Telegram)
    collect()
