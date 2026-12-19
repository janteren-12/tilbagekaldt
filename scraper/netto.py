"""Kilde: Netto – Salling Groups side sallinggroup.com/tilbagekaldelser (kun nonfood).

Vi medtager kun tilbagekaldelser, hvor Netto står som butik.
Datoer: Står der "tidspunkt for tilbagekaldelse: april 2023", bruger vi den og viser
den, som kilden skriver den. Ellers viser vi salgsperioden og sorterer efter den dag,
vi første gang så sagen (det står tydeligt på kortet).
"""
import hashlib
import re

from . import classify
from .common import clean, cutoff_date, fetch, html_to_lines, now_iso, shorten

SOURCE_ID = "netto"
SOURCE_NAME = "Netto (Salling Group)"
URL = "https://sallinggroup.com/tilbagekaldelser"
ALLOW_EMPTY = True  # 0 Netto-sager kan være normalt; men siden skal kunne læses

MAANEDER = ["januar", "februar", "marts", "april", "maj", "juni", "juli", "august",
            "september", "oktober", "november", "december"]

_LABELS = [
    ("navn", r"produktnavn"),
    ("producent", r"producent"),
    ("varenummer", r"varenummer|artikelnummer|varenr\.?"),
    ("ean", r"ean(?:[- ]?(?:kode|koder|nummer|numre))?|stregkode"),
    ("batch", r"batch(?:nummer|nr\.?)?"),
    ("butikker", r"solgt i følgende butikker|varen er solgt hos"),
    ("periode", r"solgt i tidsrummet|salgsperiode"),
    ("aarsag", r"årsag[^:]*"),
    ("raad", r"hvad gør jeg[^?]*\?|råd til (?:kunder|forbrugere)"),
    ("tekst", r"tilbagekaldelsen (?:gælder|vedrører)[^:]*|følgende produkter tilbagekaldes|der er tale om[^;:]*"),
]
_LABEL_RE = re.compile(r"^\s*(?:" + "|".join(f"(?P<{k}>{p})" for k, p in _LABELS) + r")\s*[:;]?\s*(?P<rest>.*)$", re.I)


def parse_blocks(page: str) -> list[dict]:
    blocks = re.split(r'<h3 class="px-4 text-display2[^"]*">', page)[1:]
    if not blocks:
        raise RuntimeError("Fandt ingen tilbagekaldelser på siden – den kan have ændret udseende")
    out = []
    for b in blocks:
        head_lines = html_to_lines(b[: b.find("</h3>")])
        m = re.search(r'<div class="ui-text[^"]*"[^>]*>(.*?)</div>', b, re.S)
        if not head_lines or not m:
            continue
        fields: dict[str, list[str]] = {}
        current = "tekst"
        for line in html_to_lines(m.group(1)):
            lm = _LABEL_RE.match(line)
            if lm:
                current = next(k for k, _ in _LABELS if lm.group(k))
                line = lm.group("rest")
            if line.strip():
                fields.setdefault(current, []).append(clean(line))
                if current in ("butikker", "periode", "producent"):
                    current = "tekst"  # felter på én linje; næste linje er almindelig tekst
        out.append({"overskrift": head_lines[0], "felter": fields})
    return out


def _date_from_text(text: str) -> tuple[str, str] | None:
    m = re.search(r"tidspunkt for tilbagekaldelse:\s*(" + "|".join(MAANEDER) + r")\s+(\d{4})", text, re.I)
    if not m:
        return None
    month = MAANEDER.index(m.group(1).lower()) + 1
    return f"{m.group(2)}-{month:02d}-01", f"{m.group(1).lower()} {m.group(2)}"


def to_record(block: dict, first_seen: str) -> dict:
    f = block["felter"]
    alltext = " ".join(v for vals in f.values() for v in vals)
    names = f.get("navn", [])
    eans = re.findall(r"\b\d{8,14}\b", " ".join(f.get("ean", [])))
    varenr = re.findall(r"\b[\w-]{4,}\b", " ".join(f.get("varenummer", [])))
    items = []
    if names and (len(eans) in (0, len(names))) and (len(varenr) in (0, len(names))):
        for i, n in enumerate(names):  # kilden lister navne, varenumre og EAN i samme rækkefølge
            items.append({"navn": n, "maerke": "", "stregkode": eans[i] if eans else "", "stoerrelse": "",
                          "batch": ", ".join(f.get("batch", [])), "holdbarhed": "",
                          "varenummer": varenr[i] if varenr else ""})
    else:
        # Kan vi ikke parre dem sikkert, lister vi navne og stregkoder hver for sig.
        for n in names:
            items.append({"navn": n, "maerke": "", "stregkode": "", "stoerrelse": "", "batch": "", "holdbarhed": "", "varenummer": ""})
        for e in eans:
            items.append({"navn": "", "maerke": "", "stregkode": e, "stoerrelse": "", "batch": "", "holdbarhed": "", "varenummer": ""})

    dated = _date_from_text(alltext)
    period = " ".join(f.get("periode", []))
    period = re.sub(r"^produktet har været til salg i perioden\s*", "", period, flags=re.I)
    if dated:
        dato, visning, note = dated[0], dated[1], ""
    else:
        dato = first_seen[:10]
        visning = ("Solgt " + period) if period else "Dato ikke oplyst"
        d = first_seen[:10]
        note = f"Kilden oplyser ingen dato for tilbagekaldelsen. Vi så den første gang {d[8:10]}-{d[5:7]}-{d[:4]}."
    reason = " ".join(f.get("aarsag", []))
    raad = " ".join(f.get("raad", []))
    butik_text = " ".join(f.get("butikker", []))
    company = (f.get("producent") or [""])[0]
    if not company:
        cm = re.search(r"^(.+?)\s+tilbagekalder\b", " ".join(f.get("tekst", [])))
        company = cm.group(1) if cm else ""
    key = block["overskrift"] + "|" + (eans[0] if eans else (names[0] if names else alltext[:80]))
    return {
        "id": "netto-" + hashlib.sha1(key.encode()).hexdigest()[:10],
        "titel": block["overskrift"],
        "dato": dato,
        "dato_visning": visning,
        "dato_note": note,
        "sortering": dato,
        "kategori": classify.kategori(block["overskrift"] + " " + " ".join(names), default="Andet"),
        "aarsag": classify.aarsag(block["overskrift"], reason, nonfood=True),
        "risiko": shorten(reason, 300),
        "raad": shorten(raad, 250),
        "virksomhed": clean(company),
        "butikker": classify.butikker(butik_text),
        "solgt_i": shorten(butik_text, 250),
        "kilder": [{"navn": SOURCE_NAME, "url": URL}],
        "hentet": now_iso(),
        "varer": items,
    }


def run(previous: list[dict], reparse: bool = False) -> list[dict]:
    first_seen = {r["id"]: r.get("foerst_set", r["hentet"]) for r in previous}
    now = now_iso()
    cut = cutoff_date()
    out = []
    for block in parse_blocks(fetch(URL)):
        if "netto" not in " ".join(block["felter"].get("butikker", [])).lower():
            continue
        tmp = to_record(block, now)
        seen = first_seen.get(tmp["id"], now)
        rec = to_record(block, seen)
        rec["foerst_set"] = seen
        if rec["sortering"] >= cut:
            out.append(rec)
    return out
