"""Fælles hjælpefunktioner til alle kilder: hentning, tekstrens og filer."""
import html
import json
import re
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SOURCES_DIR = DATA / "sources"

USER_AGENT = "Tilbagekaldt.nu/0.1 (uofficiel, ikke-kommerciel samling af tilbagekaldte varer)"
MIN_DELAY = 2.0  # sekunder mellem opslag på samme side (krav fra PROMPT.md)
DAYS_BACK = 365  # seneste 12 måneder

_last_request: dict[str, float] = {}


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def cutoff_date() -> str:
    """Ældste dato (ÅÅÅÅ-MM-DD), vi medtager."""
    return (datetime.now(timezone.utc) - timedelta(days=DAYS_BACK)).date().isoformat()


def fetch(url: str, *, data: bytes | None = None, headers: dict | None = None, timeout: int = 30) -> str:
    """Henter en adresse som tekst. Venter mindst MIN_DELAY sekunder mellem opslag på samme vært.
    Prøver op til 3 gange ved netværksfejl. Følger aldrig login eller CAPTCHA."""
    host = urlparse(url).netloc
    wait = MIN_DELAY - (time.monotonic() - _last_request.get(host, -1e9))
    if wait > 0:
        time.sleep(wait)
    hdrs = {"User-Agent": USER_AGENT, "Accept-Language": "da"}
    hdrs.update(headers or {})
    last_err = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, data=data, headers=hdrs)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                charset = resp.headers.get_content_charset() or "utf-8"
                body = resp.read().decode(charset, errors="replace")
            _last_request[host] = time.monotonic()
            return body
        except Exception as e:  # noqa: BLE001 – vi prøver igen og rejser til sidst
            last_err = e
            _last_request[host] = time.monotonic()
            time.sleep(MIN_DELAY * (attempt + 1))
    raise RuntimeError(f"Kunne ikke hente {url}: {last_err}")


def html_to_lines(fragment: str) -> list[str]:
    """Gør et stykke HTML til rene tekstlinjer (én pr. afsnit/linjeskift)."""
    s = re.sub(r"<(script|style)\b.*?</\1>", "", fragment, flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>|</p>|</li>|</tr>|</h\d>|</div>", "\n", s, flags=re.I)
    s = re.sub(r"</t[dh]>", " | ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("\xa0", " ").replace("​", "")
    lines = []
    for line in s.split("\n"):
        line = re.sub(r"\s+", " ", line).strip(" |")
        if line:
            lines.append(line)
    return lines


def clean(text: str | None) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", html.unescape(text).replace("\xa0", " ")).strip()


def shorten(text: str, limit: int = 300) -> str:
    """Korter tekst af ved en sætningsgrænse, så vi ikke kopierer hele tekster."""
    text = clean(text)
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "))
    if end > limit * 0.5:
        return cut[: end + 1]
    return cut.rsplit(" ", 1)[0] + " …"


def load_json(path: Path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def save_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)
