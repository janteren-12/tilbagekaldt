"""Kilde: Fødevarestyrelsen.

Henter RSS-feedet med tilbagekaldte fødevarer og læser derefter hver sag.
Sager, vi allerede har læst, hentes ikke igen.
"""
import hashlib
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from . import classify
from .common import ROOT, clean, cutoff_date, fetch, html_to_lines, now_iso, shorten

SOURCE_ID = "fvst"
SOURCE_NAME = "Fødevarestyrelsen"
RSS_URL = "https://www.foedevarestyrelsen.dk/handlers/DynamicRss.ashx?id=8c2cdc12-6a58-43d1-8b4e-97aa96dedd0c"
CACHE = ROOT / ".cache" / "fvst"  # rå sider (kun lokalt, til at forbedre læseren uden nye opslag)

# ---------------------------------------------------------------- felter i varelisten

_V = r"(?:[\s-]*(?:nummer|numre|nr\.?|kode|koder)\b)?"
_FIELD_PATTERNS = [
    ("stregkode", r"(?:ean|gtin)(?:[\s/-]*(?:gtin|stregkode))?" + _V + r"(?:\s*/\s*stregkode)?(?:\s+(?:på|karton)\b[^:]{0,30}?)?"
                  r"|stregkode(?:nummer)?(?:\s+på\b[^:]{0,30}?)?"),
    ("holdbarhed", r"(?:bedst[\s-]*før|mindst holdbar til|holdbarhedsdato|holdbarhedsudløb|holdbarhed|sidste anvendelses[\s-]?dato|anvendes senest)"
                   r"(?:[\s-]*(?:dato(?:er|en)?))?(?:\s+den)?"),
    ("batch", r"(?:batch|lot|parti|l-kode|clips[\s-]?kode|chip[\s-]?kode|produktionskode|ref\.?)" + _V + r"(?:\s*#)?"),
    ("varenummer", r"(?:varenummer|varenumre|varenr\.?|artikel\s?nummer|artikelnr\.?|item no\.?)"),
    ("stoerrelse", r"(?:netto[\s-]?(?:vægt|indhold)|vægt|størrelse|indhold)"),
    ("maerke", r"(?:varemærke|brand|mærket|mærke)"),
    ("navn", r"(?:produktnavn|varenavn|produkt)"),
    ("_ignorer", r"(?:mærkning|oprindelsesland|pakkedato|produktionsdato|tappet|markedsført[^:]{0,20}|solgt (?:i|til)|følgende tidspunkter)"),
]
_LABEL_RE = re.compile(
    r"(?:(?<=^)|(?<=[\s,;(]))(?P<label>" + "|".join(f"(?P<{n.strip('_')}>{p})" for n, p in _FIELD_PATTERNS) + r")"
    r"(?P<sep>\s*[:.]\s*|\s+(?=(?-i:[0-9#L]|[A-ZÆØÅ])))",
    re.I,
)
_NOTE_RE = re.compile(r"(^produkt(?:et|erne)\b|^samt$|^solgt\b|^eller$|gælder|omfattet|følgende|læs mere|udvidet|tilbagekald|bemærk|^pakket (?:af|i|for)|^produceret (?:af|for)|^kun\b|samt\b.*:$)", re.I)
_SIZE_ONLY = re.compile(r"^\d+(?:[,.]\d+)?\s*(?:x\s*\d+\s*)?(?:g|gr|gram|kg|ml|cl|l|liter|stk)\.?$", re.I)
_DATEISH = re.compile(r"^[\d\s./,\-og]+$|^\d{1,2}\.\s*\w+\s*\d{4}", re.I)
_EAN_START = re.compile(r"^(\d{8,14})\b\s*(.*)$")

ITEM_FIELDS = ["navn", "maerke", "stregkode", "stoerrelse", "batch", "holdbarhed", "varenummer"]


def _empty_item() -> dict:
    return {f: "" for f in ITEM_FIELDS}


def _tidy(value: str) -> str:
    v = clean(value).strip(" ,;–-:").strip()
    if v.endswith(")") and v.count(")") > v.count("("):
        v = v[:-1].rstrip()
    return re.sub(r"\s+(?:med|og|samt)$", "", v, flags=re.I).strip(" ,;–-:")


def _split_fields(line: str) -> tuple[str, list[tuple[str, str]]]:
    """Deler en linje i (tekst før første felt, [(felt, værdi), ...])."""
    matches = []
    for m in _LABEL_RE.finditer(line):
        field = next(n for n in ("stregkode", "holdbarhed", "batch", "varenummer", "stoerrelse", "maerke", "navn", "ignorer") if m.group(n))
        has_colon = ":" in m.group("sep")
        before = line[: m.start()]
        if field == "ignorer" and before.count("(") > before.count(")"):
            continue  # fx "(kun solgt i Rema 1000)" hører til varenavnet
        if field == "navn" and not has_colon:
            continue  # "Produktet er ..." er ikke et felt
        if field == "maerke" and not has_colon and not m.group("label").lower().startswith("mærket"):
            continue
        if field == "stoerrelse" and not has_colon and not re.match(r"\s*\d", line[m.end():]):
            continue
        matches.append((m, field))
    if not matches:
        return line, []
    pre = line[: matches[0][0].start()]
    out = []
    for i, (m, field) in enumerate(matches):
        end = matches[i + 1][0].start() if i + 1 < len(matches) else len(line)
        out.append((field, line[m.end():end]))
    return pre, out


def parse_items(lines: list[str]) -> list[dict]:
    """Læser varelisten fra afsnittet 'Hvilken fødevare tilbagekaldes'.
    Felter, der ikke står i kilden, forbliver tomme."""
    items: list[dict] = []
    cur = _empty_item()
    last_field = None

    def has_data(it):
        return any(it[f] for f in ITEM_FIELDS)

    def new_item(copy_from: dict | None = None, keep=("navn", "maerke", "stoerrelse", "stregkode", "varenummer")):
        nonlocal cur
        if has_data(cur):
            items.append(cur)
        cur = _empty_item()
        if copy_from:
            for f in keep:
                cur[f] = copy_from[f]

    for raw in lines:
        line = clean(raw)
        if not line:
            continue
        if line.lower().startswith("alle ") and re.search(r"batch|lot|dato|før|holdbar", line, re.I):
            field = "batch" if re.search(r"batch|lot", line, re.I) else "holdbarhed"
            if cur[field]:
                new_item(cur)
            cur[field] = _tidy(line)
            last_field = field
            continue
        m = _EAN_START.match(line)
        if m and (not cur["stregkode"] or cur["stregkode"] == m.group(1)):
            pre, fields = "", [("stregkode", m.group(1))] + _split_fields(m.group(2))[1]
        elif m:
            pre, fields = "", [("stregkode", m.group(1))] + _split_fields(m.group(2))[1]
            new_item(cur, keep=("navn", "maerke", "stoerrelse", "varenummer", "holdbarhed"))
        else:
            pre, fields = _split_fields(line)
        pre = _tidy(pre)
        if line.rstrip().endswith(":") and all(not _tidy(v) for _, v in fields) and (
                not pre or re.match(r"(?i)^(lot|batch|ean|stregkode|bedst|holdbar|parti)", pre)):
            last_field = None
            continue  # en overskrift som "LOT-numre og bedst før-datoer:"

        if pre and fields and pre.lower() == "alle":
            fields = [(fields[0][0], "Alle " + fields[0][1].strip())] + fields[1:]
            pre = ""
        if pre and not fields and _SIZE_ONLY.match(pre) and not cur["stoerrelse"]:
            cur["stoerrelse"] = pre
            last_field = "stoerrelse"
            continue
        if pre:
            if fields == [] and last_field in ("holdbarhed", "batch", "stregkode") and _DATEISH.match(pre):
                cur[last_field] = (cur[last_field] + ", " + pre).strip(", ")  # fortsat liste af datoer
                continue
            if _NOTE_RE.search(pre) or pre.endswith(":") or len(pre) > 140:
                if not fields:
                    continue  # en bemærkning, ikke en vare
                pre = ""
            if pre:
                pre = re.sub(r"\s+af$", "", pre, flags=re.I).rstrip(" (")
                if cur["navn"] or has_data(cur):
                    new_item()
                cur["navn"] = pre
                last_field = "navn"

        for field, value in fields:
            if field == "ignorer":
                last_field = None
                continue
            value = _tidy(value)
            if field == "stregkode":
                bm = re.match(r"^(\d[\d ]{6,16}\d)\W*(.*)$", value)
                if bm:
                    value, rest = bm.group(1), _tidy(bm.group(2))
                    if rest and _SIZE_ONLY.match(rest) and not cur["stoerrelse"]:
                        cur["stoerrelse"] = rest
            if value and value in cur.get(field, ""):
                continue  # samme oplysning to gange
            if field == "maerke" and value.lower().startswith("af "):
                value = value[3:]
            if field == "navn":
                if cur["navn"] or has_data(cur):
                    new_item()
                cur["navn"] = value
            elif cur[field] and field in ("batch", "holdbarhed", "stregkode"):
                # Samme felt igen: et nyt parti af samme vare. Begge partier bevares.
                if field == "holdbarhed" and not cur["batch"]:
                    cur[field] = f"{cur[field]}, {value}" if value else cur[field]
                else:
                    keep = ("navn", "maerke", "stoerrelse", "varenummer") + (("stregkode",) if field != "stregkode" else ("holdbarhed",))
                    new_item(cur, keep=keep)
                    cur[field] = value
            elif cur[field]:
                cur[field] = f"{cur[field]}, {value}" if value else cur[field]
            else:
                cur[field] = value
            last_field = field
    if has_data(cur):
        items.append(cur)
    # En linje, der kun er et butiksnavn (fx "Netto" over en vare), er ikke en vare.
    return [it for it in items if not (
        not any(it[f] for f in ITEM_FIELDS if f != "navn")
        and len(it["navn"]) <= 20 and classify.butikker(it["navn"]))]


# ---------------------------------------------------------------- en hel sag

_SECTION_KEYS = [
    ("varer", r"^hvilke[nt]?\b"),
    ("solgt", r"^hvor\b"),
    ("hvorfor", r"^hvorfor\b"),
    ("raad", r"^hvad\b"),
    ("hvem", r"^hvem\b"),
]


def _sections(rich: str) -> dict[str, list[str]]:
    parts = re.split(r"<h[1-4][^>]*>(.*?)</h[1-4]>", rich, flags=re.S | re.I)
    out: dict[str, list[str]] = {}
    current = None
    for heading, body in zip(parts[1::2], parts[2::2]):
        h = clean(re.sub(r"<[^>]+>", "", heading)).lower()
        for key, pat in _SECTION_KEYS:
            if re.search(pat, h) and key not in out:
                current = key
                out[key] = html_to_lines(body)
                break
        else:
            # En "overskrift", der ikke er en kendt sektion, er indhold (fx en vareliste
            # formateret som overskrift). Den hører til afsnittet før.
            if current:
                out[current] += html_to_lines(heading) + html_to_lines(body)
    return out


def _company(line: str) -> str:
    """Kun virksomhedens navn – adressen skæres fra."""
    line = clean(line)
    m = re.match(r"^(.+?),\s*(?=.*\d)", line)
    return m.group(1) if m else line


def parse_page(page: str, url: str) -> dict:
    i = page.find('class="news-page"')
    body = page[i: page.find("<footer", i)] if i >= 0 else page
    title = clean(re.sub(r"<[^>]+>", "", re.search(r"<h1[^>]*>(.*?)</h1>", body, re.S).group(1)))
    dm = re.search(r'data-date="([^"]+)"', body)
    date_iso = dm.group(1)[:10] if dm else ""
    rich_m = re.search(r'<div class="rich-text">(.*)', body, re.S)
    sec = _sections(rich_m.group(1) if rich_m else "")

    varer_lines = sec.get("varer", [])
    items = parse_items(varer_lines)
    hvorfor = " ".join(l for l in sec.get("hvorfor", []) if not l.lower().startswith("læs mere"))
    raad = " ".join(l for l in sec.get("raad", []) if not l.lower().startswith("læs mere"))
    solgt = " ".join(sec.get("solgt", []))
    solgt = re.sub(r"^(?:produkt(?:et|erne)\s+(?:er|har været)\s+solgt\s+(?:i|til)\s*:?\s*)", "", solgt, flags=re.I)
    hvem = sec.get("hvem", [])

    for it in items:
        if not it["maerke"]:
            bm = re.search(r"\baf mærket\s+(.+)$", it["navn"], re.I)
            if bm:
                it["maerke"] = _tidy(bm.group(1))

    text_for_cat = title + " " + " ".join(it["navn"] for it in items)
    return {
        "id": "fvst-" + hashlib.sha1(url.encode()).hexdigest()[:10],
        "titel": title,
        "dato": date_iso,
        "dato_visning": datetime.fromisoformat(date_iso).strftime("%d-%m-%Y") if date_iso else "",
        "kategori": classify.kategori(text_for_cat, default="Mad og drikke", rules=classify.FOEDEVARE_KATEGORI_REGLER),
        "annulleret": bool(re.match(r"^\s*annuller", title, re.I)),
        "aarsag": classify.aarsag(title, hvorfor),
        "risiko": shorten(hvorfor, 300),
        "raad": shorten(raad, 250),
        "virksomhed": _company(hvem[0]) if hvem else "",
        "butikker": classify.butikker(solgt + " " + " ".join(l for l in varer_lines if re.match(r"^\s*solgt", l, re.I))),
        "solgt_i": shorten(solgt, 250),
        "kilder": [{"navn": SOURCE_NAME, "url": url}],
        "hentet": now_iso(),
        "varer": items,
    }


# ---------------------------------------------------------------- kørsel

REFRESH_DAYS = 7


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _days_ago(n: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=n)).date().isoformat()


def _cache_path(url: str) -> Path:
    return CACHE / (hashlib.sha1(url.encode()).hexdigest()[:16] + ".html")


def run(previous: list[dict], reparse: bool = False) -> list[dict]:
    """Returnerer alle sager fra de seneste 12 måneder.
    `previous` er sidste kørsels resultat; kendte sager hentes ikke igen."""
    known = {r["kilder"][0]["url"]: r for r in previous}
    rss = fetch(RSS_URL)
    root = ET.fromstring(rss.encode("utf-8"))
    cut = cutoff_date()
    out = []
    for item in root.iter("item"):
        url = (item.findtext("link") or "").strip()
        pub = parsedate_to_datetime(item.findtext("pubDate")).date().isoformat()
        if not url or pub < cut:
            continue
        cp = _cache_path(url)
        old = known.get(url)
        # Nye sager (under REFRESH_DAYS dage) hentes igen højst én gang i døgnet,
        # fordi Fødevarestyrelsen nogle gange tilføjer varer til en sag.
        refresh = bool(old) and not reparse and pub >= _days_ago(REFRESH_DAYS) and old["hentet"][:10] < _today()
        if old and not refresh and not (reparse and cp.exists()):
            out.append(old)
            continue
        if cp.exists() and not refresh:
            page = cp.read_text(encoding="utf-8")
        else:
            page = fetch(url)
            CACHE.mkdir(parents=True, exist_ok=True)
            cp.write_text(page, encoding="utf-8")
        rec = parse_page(page, url)
        if old and not refresh:
            rec["hentet"] = old["hentet"]
        rec["dato"] = rec["dato"] or pub
        out.append(rec)
    return out
