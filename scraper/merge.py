"""Dubletregler (fra PROMPT.md).

To tilbagekaldelser slås kun sammen, hvis
  1) de har samme link til Fødevarestyrelsen, eller
  2) de har en fælles stregkode, og deres datoer er højst 14 dage fra hinanden.
Er vi i tvivl, står de hver for sig. Alle kilder bevares.

Varer slås kun sammen, hvis stregkoden er ens, og batch og holdbarhed ikke
modsiger hinanden. Forskellige partier (batch/holdbarhed) forsvinder aldrig.
"""
import re
from datetime import date

MAX_DAYS = 14
# Kilder, der er "rigere" vinder, når felter skal vælges (myndigheder først).
PRIORITY = ["fvst", "prod", "coop", "rema", "netto"]


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def _barcodes(rec: dict) -> set[str]:
    out = set()
    for it in rec.get("varer", []):
        for code in re.findall(r"\d[\d ]{6,16}\d", it.get("stregkode") or ""):
            d = _digits(code)
            if 8 <= len(d) <= 14:
                out.add(d)
    return out


def _fvst_links(rec: dict) -> set[str]:
    return {k["url"].rstrip("/").lower() for k in rec.get("kilder", []) if "foedevarestyrelsen.dk" in k["url"]}


def _day(rec: dict) -> date:
    return date.fromisoformat((rec.get("sortering") or rec["dato"])[:10])


def _first_word(name: str) -> str:
    return (re.findall(r"[a-zæøå0-9]+", (name or "").lower()) or [""])[0]


def _covers(big: dict, small: dict) -> bool:
    """Er `small` den samme vare som `big` uden ny information om parti?"""
    a_code, b_code = _digits(small.get("stregkode")), _digits(big.get("stregkode"))
    if a_code and b_code:
        if a_code != b_code:
            return False
    else:
        # Uden stregkode på den ene: kun ved samme holdbarhed og samme første ord i navnet.
        hs, hb = _digits(small.get("holdbarhed")), _digits(big.get("holdbarhed"))
        if not (hs and hs == hb and _first_word(small.get("navn")) == _first_word(big.get("navn"))):
            return False
    for f in ("batch", "holdbarhed"):
        a, b = _digits(small.get(f)), _digits(big.get(f))
        if a and b and a not in b and b not in a:
            return False  # forskellige partier
    return True


def _merge_items(lists: list[list[dict]]) -> list[dict]:
    out: list[dict] = []
    for items in lists:
        for it in items:
            target = next((o for o in out if _covers(o, it) or _covers(it, o)), None)
            if target is None:
                out.append(dict(it))
                continue
            for f, v in it.items():  # udfyld tomme felter; behold det længste ved overlap
                if v and (not target.get(f) or (_digits(v) and len(_digits(v)) > len(_digits(target.get(f))))):
                    target[f] = v
    return out


def _prio(rec: dict) -> int:
    pre = rec["id"].split("-")[0]
    return PRIORITY.index(pre) if pre in PRIORITY else len(PRIORITY)


def _combine(group: list[dict]) -> dict:
    group = sorted(group, key=_prio)
    base = dict(group[0])
    for other in group[1:]:
        for f in ("risiko", "raad", "virksomhed", "solgt_i", "titel"):
            if not base.get(f) and other.get(f):
                base[f] = other[f]
        if base.get("aarsag") in ("Ikke oplyst", "Andet", None) and other.get("aarsag") not in ("Ikke oplyst", "Andet", None):
            base["aarsag"] = other["aarsag"]
    base["butikker"] = list(dict.fromkeys(b for r in group for b in r.get("butikker", [])))
    seen, kilder = set(), []
    for r in group:
        for k in r.get("kilder", []):
            key = k["url"].rstrip("/").lower() + "|" + k["navn"]
            if key not in seen:
                seen.add(key)
                kilder.append(k)
    base["kilder"] = kilder
    base["varer"] = _merge_items([r.get("varer", []) for r in group])
    base["sammenlagt_af"] = [r["id"] for r in group]
    return base


def merge(records: list[dict]) -> list[dict]:
    n = len(records)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(i, j):
        parent[find(i)] = find(j)

    by_link: dict[str, int] = {}
    by_code: dict[str, list[int]] = {}
    for i, r in enumerate(records):
        for link in _fvst_links(r):
            if link in by_link:
                union(i, by_link[link])
            else:
                by_link[link] = i
        for code in _barcodes(r):
            by_code.setdefault(code, []).append(i)
    for idxs in by_code.values():
        for a in range(len(idxs)):
            for b in range(a + 1, len(idxs)):
                i, j = idxs[a], idxs[b]
                if abs((_day(records[i]) - _day(records[j])).days) <= MAX_DAYS:
                    union(i, j)

    groups: dict[int, list[dict]] = {}
    for i, r in enumerate(records):
        groups.setdefault(find(i), []).append(r)
    return [g[0] if len(g) == 1 else _combine(g) for g in groups.values()]
