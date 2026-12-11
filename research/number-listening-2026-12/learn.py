"""The Learn path: what each step teaches, and what it then asks about.

teach: entries shown before they are asked, "item id" or "item id|style". ask: the entries the closing round draws from
(n of them; all of teach when ask is empty). The rule is the one line shown before the step.
"""


def _n(group: str, *values: int) -> list[str]:
    return [f"{group}:{v}" for v in values]


def steps(items: list[dict]) -> list[dict]:
    def ids(group: str, keep=lambda n: True) -> list[str]:
        return [i["id"] for i in items if i["g"] == group and not i["id"].endswith(":bc") and (group == "sen" or keep(int(i["a"])))]

    return [
        {"k": "1-10", "name": "1–10", "rule": "", "teach": _n("n99", *range(1, 11))},
        {"k": "11-19", "name": "11–19", "rule": "The digit, then ʿashar (ten).", "teach": _n("n99", *range(11, 20))},
        {"k": "tens", "name": "Tens", "rule": "The digit with -īn: khamsa → khamsīn. Only 20 is different.", "teach": _n("n99", *range(20, 100, 10))},
        {"k": "21-99", "name": "21–99", "rule": "The digit comes first: “six and fifty”.", "teach": _n("n99", 21, 35, 56, 79),
         "ask": ids("n99", lambda n: n > 20 and n % 10), "n": 10},
        {"k": "100s", "name": "Hundreds", "rule": "miʾa is 100, miʾatayn 200. From 300: the digit + miʾa.", "teach": _n("n999", *range(100, 1000, 100))},
        {"k": "101-999", "name": "101–999", "rule": "Hundreds first, then digit, then ten: “hundred and six and fifty”.",
         "teach": _n("n999", 101, 150, 256, 375), "ask": ids("n999", lambda n: n % 100), "n": 10},
        {"k": "1000s", "name": "Thousands", "rule": "alf, alfayn (2,000), ālāf for 3–10 thousand, then alf again.",
         "teach": _n("big", 1000, 2000, 3000, 10000, 15000, 25000, 100000, 1000000, 3000000), "ask": ids("big", lambda n: n < 10**9), "n": 8},
        {"k": "1900s", "name": "Years 19__", "rule": "Always alf wa-tisʿumiʾa, so listen for the last two.",
         "teach": _n("y20", 1900, 1918, 1948, 1967), "ask": ids("y20", lambda n: 1900 < n < 2000), "n": 10},
        {"k": "2000s", "name": "Years 20__", "rule": "alfayn (2,000), then the rest.", "teach": _n("y20", 2000, 2001, 2010, 2026),
         "ask": ids("y20", lambda n: 2000 < n <= 2050), "n": 8},
        {"k": "earlier", "name": "Earlier years", "rule": "Thousand, hundreds, digit, ten.", "teach": _n("yold", 622, 1200, 1258, 1492, 1789),
         "ask": ids("yold"), "n": 8},
        {"k": "decades", "name": "Decades", "rule": "The ten with -iyyāt or -āt: at-tisʿīniyyāt, at-tisʿīnāt.",
         "teach": [*_n("dec", *range(20, 100, 10)), "dec:1990"], "ask": ids("dec", lambda n: n < 100 or 1920 <= n < 2000), "n": 8},
        {"k": "cen1", "name": "Centuries 1–10", "rule": "al-qarn (century) + “the third”.", "teach": _n("cen", *range(1, 11))},
        {"k": "cen2", "name": "Centuries 11–21", "rule": "“The third ten” is the 13th.", "teach": _n("cen", 11, 12, 13, 19, 20, 21),
         "ask": ids("cen", lambda n: n > 10), "n": 8},
        {"k": "forms", "name": "Other forms", "rule": "News speech: -ūn for -īn, and endings. Casual speech: miyya for miʾa.",
         "teach": ["n99:20|with endings", "n99:56|with endings", "n999:200|with endings", "n999:150|with endings", "y20:1967|with endings",
                   "y20:2026|with endings", "n999:100|miyya", "n999:200|miyya", "n999:900|miyya", "y20:1948|miyya"],
         "ask": [f"{i}|{s}" for s in ("with endings", "miyya") for g, keep in (("n99", lambda n: n > 20), ("n999", lambda n: n % 50 == 0), ("y20", lambda n: n > 1940))
                 for i in ids(g, keep)], "n": 12},
        {"k": "sentences", "name": "In sentences", "rule": "", "teach": [], "ask": ids("sen"), "n": 12},
    ]
