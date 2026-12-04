"""NSE web addresses, set in backend/.env so a domain move needs no code change (NSE moved .com -> .in, 2026-12; user's request).

    NSE_WWW_URL=https://www.nseindia.in                 # main site: results calendar, FII/DII, event calendar
    NSE_ARCHIVES_URL=https://nsearchives.nseindia.in    # files: daily bhavcopy (live engines), deals, participant OI, RSS

Read on every call, so a script that loads .env after importing this module still gets the .env value.
"""
import os


def www(path: str = "") -> str:
    return os.environ.get("NSE_WWW_URL", "https://www.nseindia.in").rstrip("/") + path


def archives(path: str = "") -> str:
    return os.environ.get("NSE_ARCHIVES_URL", "https://nsearchives.nseindia.in").rstrip("/") + path
