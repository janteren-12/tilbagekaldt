"""Kilde: Coop – pressemeddelelser på coop.dk.

Coop har ingen egentlig tilbagekaldelsesside. Vi gennemgår oversigten over
pressemeddelelser og medtager kun dem, hvor titlen nævner "tilbagekald".
Hver pressemeddelelse hentes kun én gang.
"""
import hashlib
import re

from . import classify
from .common import clean, cutoff_date, fetch, html_to_lines, now_iso, shorten
from .fvst import _company, parse_items

SOURCE_ID = "coop"
SOURCE_NAME = "Coop"
BASE = "https://coop.dk"
LIST_URL = BASE + "/kontakt/pressekontakt/pressemeddelelser/"
MAX_PAGES = 5
ALLOW_EMPTY = True  # 0 tilbagekaldelser kan være normalt for Coop  # oversigten har ca. 20 pr. side; 5 sider dækker mere end et år

_HEADINGS = [
    ("aarsag", r"årsag"),
    ("solgt", r"hvor er produkt(?:et|erne) solgt|solgt i"),
    ("virksomhed", r"virksomhed,? der (?:informerer|tilbagekalder)"),
    ("varer", r"hvilke(?:n|t)? (?:fødevare[r]?|produkt(?:er)?) (?:tilbagekaldes|tilbagekaldt)"),
    ("risiko", r"risiko"),
    ("raad", r"råd til forbrugerne"),
]
_HEAD_RE = re.compile("|".join(f"(?P<{k}>{p})" for k, p in _HEADINGS) + r"", re.I)


def list_recalls() -> list[tuple[str, str]]:
    """(url, titel) for pressemeddelelser, hvis titel nævner tilbagekald."""
    found: dict[str, str] = {}
    for page in range(1, MAX_PAGES + 1):
        url = LIST_URL + (f"?page={page}" if page > 1 else "")
        html = fetch(url)
        links = re.findall(r'<a[^>]+href="(/kontakt/pressekontakt/pressemeddelelser/[^"?#]+)"[^>]*>(.*?)</a>', html, re.S)
        if not links:
            if page == 1:
                raise RuntimeError("Fandt ingen pressemeddelelser på oversigtssiden – siden kan have ændret udseende")
            break
        for href, inner in links:
            title = clean(re.sub(r"<[^>]+>", " ", inner))
            if re.search(r"tilbagekald|kalder .* tilbage", title + " " + href, re.I):
                found.setdefault(BASE + href, title)
        if f"?page={page + 1}" not in html:
            break
    return list(found.items())


def _sections(lines: list[str]) -> tuple[list[str], dict[str, list[str]]]:
    """Deler teksten op efter Coops faste overskrifter ("Årsag:", "Risiko:" …)."""
    text = "\n".join(lines)
    marks = []
    for m in re.finditer(r"(?:^|\n|(?<=[a-zæøå.)]))\s*(" + _HEAD_RE.pattern + r")\s*:", text, re.I):
        key = next(k for k, _ in _HEADINGS if m.group(k))
        marks.append((m.start(1), m.end(), key))
    lead = text[: marks[0][0]] if marks else text
    out: dict[str, list[str]] = {}
    for i, (start, end, key) in enumerate(marks):
        stop = marks[i + 1][0] if i + 1 < len(marks) else len(text)
        if key not in out:
            out[key] = [l.strip() for l in text[end:stop].split("\n") if l.strip()]
    return [l.strip() for l in lead.split("\n") if l.strip()], out


def parse_page(page: str, url: str, list_title: str) -> dict | None:
    i = page.find("<h1")
    j = page.find("<footer", i)
    body = re.sub(r"<p\b", "\n<p", page[i:j] if i >= 0 else page, flags=re.I)
    lines = html_to_lines(body)
    if not lines:
        return None
    title = lines[0]
    dm = re.search(r"\b(\d{2})\.(\d{2})\.(\d{2})\b", "\n".join(lines[1:3]))
    if not dm:
        return None
    date = f"20{dm.group(3)}-{dm.group(2)}-{dm.group(1)}"
    rest = [l for l in lines[2:] if l.lower() not in ("del",)]
    lead, sec = _sections(rest)

    item_lines = sec.get("varer") or [l for l in lead if not l.lower().startswith(title.lower()[:40])]
    items = parse_items(item_lines)
    reason = " ".join(sec.get("aarsag", []) + sec.get("risiko", []))
    raad = " ".join(sec.get("raad", []))
    if not raad:
        m = re.search(r"[^.]*\b(bør kasseres|leveres tilbage|kassere|lever(?:e)? (?:den|det|varen|produktet) tilbage)\b[^.]*\.?", " ".join(rest), re.I)
        raad = m.group(0) if m else ""
    solgt = " ".join(sec.get("solgt", []))
    solgt = re.sub(r"^produkt(?:et|erne)\s+er\s+solgt\s+i\s*", "", solgt, flags=re.I)
    company = sec.get("virksomhed", [""])
    return {
        "id": "coop-" + hashlib.sha1(url.encode()).hexdigest()[:10],
        "titel": title or list_title,
        "dato": date,
        "dato_visning": f"{dm.group(1)}-{dm.group(2)}-20{dm.group(3)}",
        "kategori": classify.kategori(title + " " + " ".join(it["navn"] for it in items), default="Mad og drikke",
                                      rules=classify.FOEDEVARE_KATEGORI_REGLER),
        "aarsag": classify.aarsag(title, reason),
        "risiko": shorten(reason, 300),
        "raad": shorten(raad, 250),
        "virksomhed": _company(company[0]) if company and company[0] else "",
        "butikker": classify.butikker(solgt),
        "solgt_i": shorten(solgt, 250),
        "kilder": [{"navn": SOURCE_NAME, "url": url}],
        "hentet": now_iso(),
        "varer": items,
    }


def run(previous: list[dict], reparse: bool = False) -> list[dict]:
    known = {r["kilder"][0]["url"]: r for r in previous}
    cut = cutoff_date()
    out = []
    for url, title in list_recalls():
        if url in known and not reparse:
            rec = known[url]
        else:
            rec = parse_page(fetch(url), url, title)
            if rec and url in known:
                rec["hentet"] = known[url]["hentet"]
        if rec and rec["dato"] >= cut:
            out.append(rec)
    return out
