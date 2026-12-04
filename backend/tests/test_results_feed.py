"""markets/equity/results_feed (2026-12-04, read-only trial): NSE's main-site results calendar is refused since 2026-12-03, so the
board-meeting notices are collected from NSE's and BSE's public RSS feeds. Nothing trades on them yet; on any refusal it stops itself."""
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from markets.equity import results_feed as F

NSE_XML = """<rss><channel><title>NSE News - Board Meetings</title>
<item><title>Infosys Limited</title><link>https://nsearchives.nseindia.com/corporate/INFY_1.pdf</link>
<description>INFY|Board Meeting on 15-Jan-2027|Purpose: Financial Results</description><pubDate>04-Dec-2026 18:01:00</pubDate></item>
</channel></rss>"""
BSE_XML = """<rss><channel>
<item><title>Tata Steel Ltd (500470)</title><link>https://www.bseindia.com/a.pdf</link>
<description>Board Meeting Intimation for Financial Results on 20-Jan-2027 &amp; dividend</description><pubDate>04-Dec-2026 18:02:00</pubDate></item>
<item><title>Some ETF (544196)</title><link>https://www.bseindia.com/b.pdf</link><description>NAV as of 03-12-2026</description>
<pubDate>04-Dec-2026 00:45:45</pubDate></item>
</channel></rss>"""


class Resp:
    def __init__(self, status, text="", last_modified=None):
        self.status_code, self.text = status, text
        self.headers = {"Last-Modified": last_modified} if last_modified else {}


class Base(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp())
        self.out, self.state, self.sent, self.calls = d / "feed.csv.gz", d / "state.json", [], []

    def run_once(self, answers):
        def get(url, headers):
            self.calls.append((url, headers))
            return answers["nse" if "nseindia" in url else "bse"]
        return F.collect(get=get, out=self.out, state_path=self.state, notify=self.sent.append, log=lambda *_: None)


class TestCollect(Base):
    def test_keeps_nse_notices_and_bse_board_meetings_only_once(self):
        answers = {"nse": Resp(200, NSE_XML, "Fri, 04 Dec 2026 12:40:00 GMT"), "bse": Resp(200, BSE_XML)}
        self.assertEqual(self.run_once(answers), 2)
        self.assertEqual(self.run_once(answers), 0)                        # same items again: nothing new
        df = pd.read_csv(self.out)
        self.assertEqual(sorted(df["source"]), ["bse", "nse"])
        self.assertIn("20-Jan-2027", df[df["source"] == "bse"]["description"].iloc[0])
        self.assertIn("&", df[df["source"] == "bse"]["description"].iloc[0])   # entities decoded
        nse_headers = [h for u, h in self.calls if "nseindia" in u]
        self.assertEqual(nse_headers[1].get("If-Modified-Since"), "Fri, 04 Dec 2026 12:40:00 GMT")

    def test_not_changed_adds_nothing(self):
        self.assertEqual(self.run_once({"nse": Resp(304), "bse": Resp(304)}), 0)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.sent, [])

    def test_refusal_stops_it_for_good_and_tells_once(self):
        self.run_once({"nse": Resp(403, "Access Denied"), "bse": Resp(200, BSE_XML)})
        self.assertEqual(len(self.sent), 1)
        self.assertIn("stopped", self.sent[0])
        n = len(self.calls)
        self.assertEqual(self.run_once({"nse": Resp(200, NSE_XML), "bse": Resp(200, BSE_XML)}), 0)
        self.assertEqual(len(self.calls), n)                              # stopped: no more requests at all
        self.assertEqual(len(self.sent), 1)

    def test_network_error_is_not_a_refusal(self):
        def boom(url, headers):
            raise OSError("timeout")
        self.assertEqual(F.collect(get=boom, out=self.out, state_path=self.state, notify=self.sent.append, log=lambda *_: None), 0)
        self.assertEqual(self.sent, [])
        self.assertFalse(F.read_state(self.state).get("stopped"))


if __name__ == "__main__":
    unittest.main()
