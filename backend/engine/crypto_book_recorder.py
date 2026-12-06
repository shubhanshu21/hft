"""Crypto order-book recorder (2026-12-06, user's yes: "go for option 4"). RECORD ONLY: places no orders, touches no account.

Every 30 s, at second 05 and 35 of each minute (so one snapshot lands 5 s after every 5-minute candle close -- the moment the dip_reversal
engine decides), the top LEVELS levels of Delta Exchange India's public order book for every dip_reversal coin are appended to
var/archive/crypto/book/<YYYY-MM-DD>.csv (UTC days; finished days are gzipped). Later question: does the book at a dip signal (bid/ask
imbalance, spread, depth) tell good buys from bad ones? Size: ~10 coins x 2,880 rows a day ~ 6 MB raw, ~2 MB gzipped.

Disk guard: the disk is small, so nothing is written while free space is under MIN_FREE_GB (one log line, retried every minute).

    python3 -m engine.crypto_book_recorder           # systemd: hft-crypto-book-recorder.service
"""
from __future__ import annotations

import csv
import gzip
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import requests

from core.paths import ARCHIVE_ROOT
from markets.crypto.strategies.tf_5min.dip_reversal.strategy import COINS
from services.utils.logger import get_logger

log = get_logger("crypto_book_recorder")
BOOK_DIR = ARCHIVE_ROOT / "crypto" / "book"
URL = "https://api.india.delta.exchange/v2/l2orderbook/{coin}USD"
LEVELS = 5
SECONDS = (5, 35)
MIN_FREE_GB = 2.0
COLUMNS = ["t_ms", "coin", "book_ms"] + [f"{side}{k}_{lvl}" for lvl in range(1, LEVELS + 1) for side in ("bid", "ask") for k in ("p", "q")]


def parse_book(coin: str, res: dict, t_ms: int) -> dict | None:
    """Delta's l2orderbook result -> one flat row (prices as numbers, sizes in contracts); None when either side is empty."""
    buy, sell = res.get("buy") or [], res.get("sell") or []
    if not buy or not sell:
        return None
    row = {"t_ms": t_ms, "coin": coin, "book_ms": int(res["last_updated_at"]) // 1000 if res.get("last_updated_at") else ""}
    for lvl in range(1, LEVELS + 1):
        for side, lv in (("bid", buy), ("ask", sell)):
            x = lv[lvl - 1] if len(lv) >= lvl else {}
            row[f"{side}p_{lvl}"] = float(x["price"]) if x.get("price") is not None else ""
            row[f"{side}q_{lvl}"] = x.get("size", "")
    return row


def fetch(coin: str, t_ms: int, get=requests.get) -> dict | None:
    try:
        r = get(URL.format(coin=coin), params={"depth": LEVELS}, timeout=8)
        if r.status_code != 200:
            log.warning("%s book: HTTP %s", coin, r.status_code)
            return None
        return parse_book(coin, (r.json() or {}).get("result") or {}, t_ms)
    except Exception as e:                                         # one coin failing must not stop the others
        log.warning("%s book: %s", coin, e)
        return None


def append(rows: list[dict], day: str, book_dir: Path = BOOK_DIR) -> Path:
    book_dir.mkdir(parents=True, exist_ok=True)
    p = book_dir / f"{day}.csv"
    new = not p.exists()
    with p.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        if new:
            w.writeheader()
        w.writerows(rows)
    return p


def gzip_old_days(today: str, book_dir: Path = BOOK_DIR) -> None:
    """Finished days -> .csv.gz; the plain file is removed only after its gzip copy is complete."""
    for p in sorted(book_dir.glob("*.csv")):
        if p.stem < today:
            gz = p.with_suffix(".csv.gz")
            tmp = gz.with_suffix(".gz.part")
            with p.open("rb") as src, gzip.open(tmp, "wb") as dst:
                shutil.copyfileobj(src, dst)
            tmp.replace(gz)
            p.unlink()


def disk_ok(path: Path = ARCHIVE_ROOT, min_gb: float = MIN_FREE_GB) -> bool:
    return shutil.disk_usage(path).free / 1e9 >= min_gb


def next_tick(now: float) -> float:
    """The next second-05 or second-35 mark after `now` (epoch seconds)."""
    base = int(now // 60) * 60
    for s in SECONDS + (60 + SECONDS[0],):
        if base + s > now:
            return base + s
    return base + 60 + SECONDS[0]


def snapshot(now_s: float, pool, get=requests.get, book_dir: Path = BOOK_DIR) -> int:
    t_ms = int(now_s * 1000)
    rows = [r for r in pool.map(lambda c: fetch(c, t_ms, get), COINS) if r]
    if rows:
        append(rows, datetime.fromtimestamp(now_s, timezone.utc).strftime("%Y-%m-%d"), book_dir)
    return len(rows)


def main() -> None:
    log.info("recording %d coins' top %d book levels every 30 s to %s", len(COINS), LEVELS, BOOK_DIR)
    warned = False
    with ThreadPoolExecutor(max_workers=len(COINS)) as pool:
        while True:
            time.sleep(max(0.0, next_tick(time.time()) - time.time()))
            now = time.time()
            if not disk_ok():
                if not warned:
                    log.warning("free disk under %.0f GB: not recording until space is freed", MIN_FREE_GB)
                    warned = True
                continue
            warned = False
            try:
                gzip_old_days(datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d"))
                snapshot(now, pool)
            except OSError as e:                                   # a full or failing disk: log and keep the loop alive
                log.warning("write failed: %s", e)


if __name__ == "__main__":
    main()
