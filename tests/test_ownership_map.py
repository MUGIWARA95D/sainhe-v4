"""The map of what the companies own (data/ownership_map.json, 24 Dec 2026): its rules, not the figures of the day.
   PYTHONPATH=. python tests/test_ownership_map.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
import config  # noqa: E402

M = json.loads((ROOT / "data/ownership_map.json").read_text(encoding="utf-8")); C, S = M["companies"], M["sources"]; bad = 0


def check(name, wrong):
    global bad
    if wrong: bad += 1
    print(f"{'✗' if wrong else '✓'} {name}{f' — {wrong}' if wrong else ''}")


stakes = [(c, s) for c in C for s in c["stakes"]]
NOT_COMPANIES = {"GLD", "BTC-USD"}      # gold and bitcoin own nothing
check("every company of the watchlist is on the map, and no other", sorted({x.split(".")[0] for x in set(config.WATCHLIST) - NOT_COMPANIES} ^ {c["ticker"] for c in C}))
check("every source has a name and an https address, and serves", [k for k, v in S.items() if not (v["who"] and v["title"] and v["url"].startswith("https://"))] + sorted(set(S) - {k for c in C for k in c["total_sources"]} - {k for _, s in stakes for k in s["sources"]}))
check("every stake says where it was read", [(c["name"], s["company"]) for c, s in stakes if not s["sources"] or not set(s["sources"]) <= set(S)])
check("every total says its date and where it was read", [c["name"] for c in C if c["total_m"] and not (c["total_date"] and c["total_sources"] and abs(sum(p[1] for p in c["total_parts"]) - c["total_m"]) < .01)])
check("a weight has its amount and its total; without them it is said not to be there", [(c["name"], s["company"]) for c, s in stakes if {"amount": not (s["amount_m"] and c["total_m"]), "ceiling": not (s.get("ceiling_m") and c["total_m"]), "not published": False, "consolidated": False, "bought after the total": False}.get(s["weight_from"], True)])
check("the weights of a company do not pass 100%", [c["name"] for c in C if c["total_m"] and sum(s["amount_m"] for s in c["stakes"] if s["weight_from"] == "amount") > c["total_m"] * 1.0001])
check("a stake is a published percentage, or two share counts, or null", [(c["name"], s["company"]) for c, s in stakes if (s.get("stake") is not None and not s["stake"].endswith("%")) or ("shares_held" in s and not 0 < s["shares_held"] <= s["shares_outstanding"])])
twice = {s["company"] for _, s in stakes if sum(x["company"] == s["company"] for _, x in stakes) > 1}
check("five investments at most, plus those shared with another company of the map", [c["name"] for c in C if sum(s["company"] not in twice for s in c["stakes"]) > 5])
check("no company without a stake and without a reason", [c["name"] for c in C if not c["stakes"] and not c["no_stake"]])

# what was published since: said, dated, never replacing a figure
from datetime import date  # noqa: E402
from render_html import newer_accounts  # noqa: E402
one = {"ticker": "XX", "read_on": "2026-12-24", "total_date": "30 Sep 2026", "stakes": [{"date": ""}]}
F = lambda form, day, t="XX": {"ticker": t, "form": form, "date": day, "url": "https://www.sec.gov/x"}
check("a report filed after the reading is announced, the last one", newer_accounts(one, [F("10-Q", "2027-02-03"), F("10-K", "2027-02-20")], date(2027, 3, 1)) != {"form": "10-K", "date": "2027-02-20", "url": "https://www.sec.gov/x"})
check("neither a press release, nor another company, nor a report already read", any(newer_accounts(one, [x], date(2027, 3, 1)) for x in (F("8-K", "2027-02-03"), F("10-K", "2027-02-03", "YY"), F("10-Q", "2026-10-28"))))
check("outside the SEC, a figure older than 400 days is announced, and not before", newer_accounts(one, [], date(2027, 11, 1)) or newer_accounts(one, [], date(2027, 11, 10)) != {"last_figure": "2026-09-30"})
sys.exit(bad > 0)
