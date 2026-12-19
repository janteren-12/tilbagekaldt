"""Henter alle kilder og samler dem til hjemmesiden.

Brug:
    python run.py            henter alle kilder
    python run.py fvst       henter kun én kilde
    python run.py --reparse  læser gemte sider igen med nyeste regler (ingen nye opslag)

Hver kilde kører for sig. Fejler en kilde, eller giver den pludselig 0 resultater,
beholdes de gamle data, og kilden markeres som fejlet i status.json.
"""
import sys
import traceback

from scraper import coop, fvst, netto, produkter, rema
from scraper.merge import merge
from scraper.common import DATA, ROOT, SOURCES_DIR, cutoff_date, load_json, now_iso, save_json

SOURCES = [fvst, rema, produkter, coop, netto]
SITE_DATA = ROOT / "site" / "data"
STATUS_FILE = SITE_DATA / "status.json"


def run_source(mod, status: dict, reparse: bool) -> None:
    path = SOURCES_DIR / f"{mod.SOURCE_ID}.json"
    previous = load_json(path, [])
    st = status.setdefault(mod.SOURCE_ID, {"navn": mod.SOURCE_NAME})
    st["navn"] = mod.SOURCE_NAME
    st["sidst_forsoegt"] = now_iso()
    try:
        records = mod.run(previous, reparse=reparse) if reparse else mod.run(previous)
        if not records and not getattr(mod, "ALLOW_EMPTY", False):
            raise RuntimeError("Kilden gav 0 resultater – de gamle data er beholdt")
        save_json(path, records)
        st.update(ok=True, fejl="", sidst_ok=st["sidst_forsoegt"], antal=len(records))
        print(f"  {mod.SOURCE_NAME}: {len(records)} tilbagekaldelser")
    except Exception as e:  # noqa: BLE001 – én kildes fejl må ikke stoppe resten
        st.update(ok=False, fejl=str(e)[:300], antal=len(previous))
        print(f"  {mod.SOURCE_NAME}: FEJL – {e}")
        traceback.print_exc()


REMOVALS = DATA / "fjernet.json"


def load_removals() -> tuple[set, set, set]:
    """Læs data/fjernet.json: sager og kilder, der ikke må vises (fx efter en henvendelse)."""
    cfg = load_json(REMOVALS, {})
    ids = {x["id"] for x in cfg.get("sager", []) if x.get("id")}
    urls = {x["url"] for x in cfg.get("sager", []) if x.get("url")}
    off = {x["kilde"] for x in cfg.get("kilder_slaaet_fra", []) if x.get("kilde")}
    return ids, urls, off


def build_site_data() -> int:
    cut = cutoff_date()
    ids, urls, off = load_removals()
    allrec = []
    for mod in SOURCES:
        if mod.SOURCE_ID in off:
            continue
        allrec += [r for r in load_json(SOURCES_DIR / f"{mod.SOURCE_ID}.json", []) if (r.get("sortering") or r["dato"]) >= cut]
    n = len(allrec)
    allrec = [r for r in allrec if r["id"] not in ids and not any(k.get("url") in urls for k in r.get("kilder", []))]
    if n != len(allrec):
        print(f"Fjernet efter fjern-listen: {n - len(allrec)} sager.")
    before = len(allrec)
    allrec = merge(allrec)
    print(f"Dubletter: {before - len(allrec)} poster slået sammen med en anden kilde.")
    allrec.sort(key=lambda r: (r.get("sortering") or r["dato"], r["id"]), reverse=True)
    save_json(SITE_DATA / "recalls.json", {"genereret": now_iso(), "tilbagekaldelser": allrec})
    return len(allrec)


def main(argv: list[str]) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    reparse = "--reparse" in argv
    wanted = [a for a in argv if not a.startswith("--")]
    status = load_json(STATUS_FILE, {})
    print("Henter kilder …")
    _, _, off = load_removals()
    for mod in SOURCES:
        if mod.SOURCE_ID in off:
            # Slået fra i data/fjernet.json: hent intet og vis den ikke på siden.
            status.pop(mod.SOURCE_ID, None)
            print(f"  {mod.SOURCE_NAME}: slået fra (se data/fjernet.json)")
            continue
        if wanted and mod.SOURCE_ID not in wanted:
            continue
        run_source(mod, status, reparse)
    save_json(STATUS_FILE, status)
    n = build_site_data()
    print(f"Færdig: {n} tilbagekaldelser i alt på siden.")
    return 0


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    sys.exit(main(sys.argv[1:]))
