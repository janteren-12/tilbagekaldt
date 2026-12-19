"""Kilde: Sikkerhedsstyrelsen – i dag Erhvervsstyrelsens database på produkter.dk.

sik.dk/farlige-produkter blev lukket i 2021. Sagerne ligger nu på produkter.dk,
som henter dem fra et åbent JSON-API. Vi medtager kun sager, hvor teksten nævner
"tilbagekald", eller hvor myndigheden har påbudt tilbagekaldelse (kode PB-TKALD).
"""
import html
import json
import re

from . import classify
from .common import clean, cutoff_date, fetch, now_iso, shorten

SOURCE_ID = "produkter"
SOURCE_NAME = "Erhvervsstyrelsen (produkter.dk)"
API = "https://pfp-public-productdb-api.azurewebsites.net/api/product/search"
CASE_URL = "https://produkter.dk/mangelfuldeprod/produkt/{id}"
PAGE_SIZE = 100

# produkter.dk's kategorikoder -> vores faste kategorier
KATEGORI_KODER = {
    "MOKOTOEJ": "Transport", "TTRKOER": "Transport", "SMOTKOER": "Transport", "CYKLER": "Transport",
    "DAEKMRK": "Transport", "SIKBOEBI": "Transport", "FRIFART": "Transport", "STYRTHJM": "Transport",
    "LEGETOEJ": "Legetøj og børn",
    "LVD": "Elektronik", "EL-PU50V": "Elektronik", "RED": "Elektronik",
    "FYRVPYAR": "Fyrværkeri",
    "TEXTIL": "Tøj", "FODTOEJ": "Tøj",
    "MASKINER": "Bolig og have", "LSTRAKTR": "Bolig og have", "GASAPPA": "Bolig og have",
    "PERVAERN": "Andet", "ELEVATOR": "Andet",
}

_ADVICE_RE = re.compile(r"[^.!?]*\b(skal du|bør du|du skal|du bør|stop(?:pe)? med at|kontakt(?:e)?|returner|aflever|lever(?:e)? (?:det|den|produktet)|kassér|kassere)\b[^.!?]*[.!?]?", re.I)
_SOLD_RE = re.compile(r"[^.!?]*\bsolgt\b[^.!?]*[.!?]?", re.I)


def _text(reason: str | None) -> str:
    s = re.sub(r"<(br|/p|/li)[^>]*>", " ", reason or "", flags=re.I)
    s = clean(html.unescape(re.sub(r"<[^>]+>", " ", s)))
    s = re.sub(r"^\s*-\s*$", "", s)
    # Sagsnummer og interne koder er ikke interessante for forbrugeren
    s = re.sub(r"Sagsnummer:\s*\S+\s*", "", s)
    s = re.sub(r"^\s*\d{4}/\d+/[A-Z]{2}\s*", "", s)                       # EU-sagsnummer
    s = re.sub(r"Tilbagekaldelseskode:\s*[^\s]+(?:,\s*[^\s]+)*\s*", "", s)  # fabrikantens kode
    s = re.sub(r"Teknisk fejl og konsekvenser:\s*", "", s)
    s = re.sub(r"(tilbagekaldt produktet)\s+(?=[A-ZÆØÅ])", r"\1. ", s)
    return s.strip()


def is_recall(r: dict) -> bool:
    reaction = (r.get("reaction") or {}).get("name") or ""
    return reaction == "PB-TKALD" or bool(re.search(r"tilbagekald", _text(r.get("reason")), re.I))


def _numbers(r: dict, kind: str) -> str:
    vals = [clean(n.get("number")) for n in r.get("productNumbers") or [] if (n.get("productNumberType") or {}).get("name") == kind]
    return ", ".join(dict.fromkeys(v for v in vals if v))


def _kategori(r: dict, text: str) -> str:
    for rel in r.get("productCategoryRelations") or []:
        code = (rel.get("productCategoryType") or {}).get("name")
        if code in ("MASKINER", "LSTRAKTR") and re.search(r"køretøj|traktor|\batv\b|model:", r.get("name", "") + " " + text, re.I):
            return "Transport"
        if code in KATEGORI_KODER:
            return KATEGORI_KODER[code]
    return classify.kategori(r.get("name", "") + " " + text, default="Andet")


def to_record(r: dict) -> dict:
    text = _text(r.get("reason"))
    advice = _ADVICE_RE.search(text)
    sold = _SOLD_RE.search(text)
    parties = [p.get("company", {}).get("name") for p in r.get("responsibleParties") or [] if p.get("company")]
    batch = _numbers(r, "Batch")
    serial = _numbers(r, "Serial")
    if serial:
        batch = (batch + "; " if batch else "") + "Serienr.: " + serial
    date = (r.get("publicDate") or "")[:10]
    return {
        "id": f"prod-{r['id']}",
        "titel": clean(r.get("name")),
        "dato": date,
        "dato_visning": f"{date[8:10]}-{date[5:7]}-{date[:4]}" if date else "",
        "kategori": _kategori(r, text),
        "aarsag": classify.aarsag(r.get("name", ""), text, nonfood=True),
        "risiko": shorten(text, 300),
        "raad": shorten(advice.group(0), 250) if advice else "",
        "virksomhed": clean(parties[0]) if parties else "",
        "butikker": classify.butikker(text),
        "solgt_i": shorten(sold.group(0), 250) if sold else "",
        "kilder": [{"navn": SOURCE_NAME, "url": CASE_URL.format(id=r["id"])}],
        "hentet": now_iso(),
        "varer": [{
            "navn": clean(r.get("name")),
            "maerke": "",
            "stregkode": _numbers(r, "EAN"),
            "stoerrelse": "",
            "batch": batch,
            "holdbarhed": "",
            "varenummer": _numbers(r, "Product"),
        }],
    }


def fetch_all() -> list[dict]:
    """Henter sager side for side, nyeste først, indtil vi er forbi 12 måneder."""
    cut = cutoff_date()
    out = []
    for page in range(1, 50):
        body = json.dumps({"page": page, "pageSize": PAGE_SIZE, "searchText": "",
                           "productCategoryTypeIds": [], "complianceTypeIds": [], "sourceTypeIds": []}).encode()
        data = json.loads(fetch(API, data=body, headers={"Content-Type": "application/json"}))
        results = data.get("results") or []
        out += results
        if not results or (results[-1].get("publicDate") or "")[:10] < cut:
            break
    return [r for r in out if (r.get("publicDate") or "")[:10] >= cut]


def run(previous: list[dict], reparse: bool = False) -> list[dict]:
    known = {r["id"]: r for r in previous}
    out = []
    for r in fetch_all():
        if not is_recall(r):
            continue
        rec = to_record(r)
        old = known.get(rec["id"])
        if old:
            rec["hentet"] = old["hentet"]
        out.append(rec)
    return out
