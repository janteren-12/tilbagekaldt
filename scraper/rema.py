"""Kilde: Rema 1000 – tabellen på rema1000.dk/vareinformation.

Siden viser kun de seneste uger. Derfor gemmer vi hver række, vi har set
(data/sources/rema_rows.json), så historikken vokser dag for dag.
Rækker med samme link til Fødevarestyrelsen bliver til én tilbagekaldelse;
rækker uden link står hver for sig (vi gætter ikke på, hvad der hører sammen).
"""
import hashlib
import html
import re
import urllib.parse

from . import classify
from .common import SOURCES_DIR, cutoff_date, fetch, load_json, now_iso, save_json

SOURCE_ID = "rema"
SOURCE_NAME = "Rema 1000"
URL = "https://rema1000.dk/vareinformation"
ROWS_FILE = SOURCES_DIR / "rema_rows.json"
EXPECTED_HEADER = "dato for hvornår varen er trukket tilbage"



def _safe_fvst_link(url):
    """Kun almindelige https-links til Fødevarestyrelsens eget domæne godtages."""
    try:
        p = urllib.parse.urlparse(url)
    except ValueError:
        return False
    return p.scheme == "https" and p.hostname in ("foedevarestyrelsen.dk", "www.foedevarestyrelsen.dk")

def _cell_text(cell: str) -> str:
    s = re.sub(r"<br\s*/?>", " ", cell, flags=re.I)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s)).replace("\xa0", " ")
    s = re.sub(r"\s*\n\s*", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def parse_rows(page: str) -> list[dict]:
    """Læser hovedtabellen. Rejser fejl, hvis tabellen ikke kan findes."""
    for table in re.findall(r"<table.*?</table>", page, flags=re.S | re.I):
        rows = re.findall(r"<tr.*?</tr>", table, flags=re.S | re.I)
        if not rows:
            continue
        header = [_cell_text(c).lower() for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", rows[0], re.S)]
        if not header or EXPECTED_HEADER not in header[0]:
            continue
        out = []
        for r in rows[1:]:
            raw_cells = re.findall(r"<td[^>]*>(.*?)</td>", r, re.S | re.I)
            if len(raw_cells) < 5:
                continue
            c = [_cell_text(x) for x in raw_cells]
            m = re.match(r"(\d{1,2})-(\d{1,2})-(\d{4})", c[0])
            if not m or not c[1]:
                continue
            link = ""
            if len(raw_cells) > 5:
                lm = re.search(r'href="([^"]*foedevarestyrelsen[^"]*)"', raw_cells[5])
                link = html.unescape(lm.group(1)) if lm else ""
                if not _safe_fvst_link(link):
                    link = ""
            out.append({
                "dato": f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}",
                "dato_visning": c[0],
                "navn": c[1],
                "stregkode": c[2],
                "holdbarhed": c[3],
                "batch": c[4],
                "fvst_link": link,
            })
        return out  # første tabel med den rigtige overskrift (de næste er kopier)
    raise RuntimeError("Fandt ikke tabellen med tilbagetrukne varer – siden kan have ændret udseende")


def _row_key(r: dict) -> str:
    return hashlib.sha1(f"{r['dato']}|{r['stregkode']}|{r['navn']}".encode()).hexdigest()[:12]


def _build(rows: list[dict]) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for r in rows:
        key = ("link:" + r["fvst_link"]) if r["fvst_link"] else ("row:" + r["key"])
        groups.setdefault(key, []).append(r)
    out = []
    for key, rs in groups.items():
        rs.sort(key=lambda r: (r["dato"], r["navn"]))
        first = rs[0]
        names = list(dict.fromkeys(r["navn"] for r in rs))
        kilder = [{"navn": SOURCE_NAME, "url": URL}]
        if first["fvst_link"]:
            kilder.append({"navn": "Fødevarestyrelsen", "url": first["fvst_link"]})
        out.append({
            "id": "rema-" + hashlib.sha1(key.encode()).hexdigest()[:10],
            "titel": "Trukket tilbage hos Rema 1000: " + names[0] + (f" m.fl. ({len(names)} varer)" if len(names) > 1 else ""),
            "dato": first["dato"],
            "dato_visning": first["dato_visning"],
            "kategori": classify.kategori(" ".join(names), default="Mad og drikke", rules=classify.FOEDEVARE_KATEGORI_REGLER),
            "aarsag": "Ikke oplyst",
            "risiko": "",
            "raad": "",
            "virksomhed": "",
            "butikker": ["Rema 1000"],
            "solgt_i": "Rema 1000",
            "kilder": kilder,
            "hentet": max(r["sidst_set"] for r in rs),
            "varer": [{
                "navn": r["navn"], "maerke": "", "stregkode": r["stregkode"], "stoerrelse": "",
                "batch": r["batch"], "holdbarhed": r["holdbarhed"], "varenummer": "",
            } for r in rs],
        })
    return out


def run(previous: list[dict], reparse: bool = False) -> list[dict]:
    store: dict[str, dict] = {r["key"]: r for r in load_json(ROWS_FILE, [])}
    page = fetch(URL)
    seen = parse_rows(page)
    if not seen:
        raise RuntimeError("Tabellen var tom")
    now = now_iso()
    for r in seen:
        r["key"] = _row_key(r)
        old = store.get(r["key"])
        r["foerst_set"] = old["foerst_set"] if old else now
        if old and not r["fvst_link"]:
            r["fvst_link"] = old.get("fvst_link", "")  # mist ikke et link, vi allerede har
        r["sidst_set"] = now
        store[r["key"]] = r
    cut = cutoff_date()
    rows = [r for r in store.values() if r["dato"] >= cut]
    save_json(ROWS_FILE, sorted(rows, key=lambda r: (r["dato"], r["key"]), reverse=True))
    return _build(rows)
