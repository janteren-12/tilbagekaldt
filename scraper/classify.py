"""Faste lister og enkle nøgleordsregler for kategori, årsag og butikker.
Ingen AI: kan en post ikke placeres, bliver den "Andet" (eller "Ikke oplyst" for årsag)."""
import re

KATEGORIER = [
    "Mad og drikke", "Legetøj og børn", "Elektronik", "Bolig og have",
    "Tøj", "Transport", "Fyrværkeri", "Andet",
]

AARSAGER = [
    "Bakterier og skimmel", "Allergener", "Fremmedlegemer", "Kemi og giftstoffer",
    "Brand og stød", "Kvælning og skader", "Andet", "Ikke oplyst",
]

# Rækkefølgen betyder noget: første regel, der passer, vinder.
_AARSAG_REGLER = [
    ("Allergener", r"allerg|udeklarer|ikke deklarer|ikke er deklarer|manglende (?:allergen)?mærkning af (?:allergen|mælk|gluten|nød|sesam|æg|soja|selleri|sennep|jordnød|peanut)"),
    ("Bakterier og skimmel", r"salmonella|listeria|e\.? ?coli|stec\b|bacillus|cereus|clostridi|botulin|bakterie|campylobacter|norovirus|hepatitis|\bvirus|skimmel|\bmug\b|mugne|gærings?"),
    ("Kemi og giftstoffer", r"pesticid|chlorpyrifos|dimethoat|ethylenoxid|mykotoks|aflatoks|ochratoks|toksin|alkaloid|opium|giftig|rengøringsmiddel|mineralolie|moah|mosh|\bbly\b|kadmium|cadmium|kviksølv|arsen|tungmetal|melamin|formaldehyd|aromatiske aminer|\bpaa\b|dioxin|\bpcb\b|histamin|cyanid|nitrit|akrylamid|kemisk|asbest|nikkel|phthalat|ftalat|\bbpa\b|pfas|aluminium|glycerol|tilsætningsstof|\be ?\d{3}\b|for højt indhold|forhøjet indhold|grænseværdi|anthraquinon|rester af stoffet|glycidyl|danthron|kræftfremkaldende"),
    ("Fremmedlegemer", r"glas|metal(?!lisk smag)|plast|fremmedlegeme|\bsten\b|træstykke|insekt|biller|\bmøl\b|skadedyr|gnaver|\bspind|knoglestykke|benstykke"),
    ("Allergener", r"mælk|laktose|gluten|hvede|\bnød|nødder|mandel|mandler|hasselnød|peanut|jordnød|sesam|\bæg\b|\bægge|soja|selleri|sennep|lupin|bløddyr|krebsdyr|sulfit"),
    ("Brand og stød", r"\bbrand|brændstof|elektrisk stød|\bstød\b|overophed|eksplo|kortslutning|gaslæk|antænd|varmeudvikling"),
    ("Kvælning og skader", r"kvæl|kvalt|vælte|løsne|smådele|små dele|skarpe|skære|klem|styrt|\bfald|magnet|strangul|snor|personskade|kvæstelse|ulykke|alvorlige skader|skader på|bremse|airbag|sele\b|seler\b|styretøj|hjul"),
]

_KATEGORI_REGLER = [
    ("Andet", r"\bkatte?\b|\bhunde?\b|kæledyr|dyrefoder|\bfoder\b"),
    ("Fyrværkeri", r"fyrværkeri|raket|batteri med skud|romerlys|knaldperle|bombe"),
    ("Transport", r"\bbil(?:er|en)?\b|køretøj|motorcykel|\bbus\b|lastbil(?!.*legetøj)|\bknallert|scooter|el-løbehjul|løbehjul|cykel|cykler|\bdæk\b|anhænger|campingvogn|traktor|\bmodel:"),
    ("Legetøj og børn", r"legetøj|bamse|dukke|baby|\bbarn|børn|sut|slyngevugge|barnevogn|klapvogn|autostol|squishy|slime|figur|puslespil|julekalender|magnetkugler|magnetisk samlesæt"),
    ("Elektronik", r"oplader|batteri|stikdåse|ledningssæt|lampe|lyskæde|elektrisk|usb|adapter|strømforsyning|powerbank|høretelefon|\bled\b|el-produkt|varmeapparat|hårtørrer"),
    ("Tøj", r"tøj|\bbh\b|bh'er|jakke|bukser|kjole|sko\b|støvle|hue|vante|trøje|t-shirt|sokker|badetøj|metcon"),
    ("Bolig og have", r"møbel|stol|seng|køkken|gryde|pande|tallerken|\bskål|krus|\bkop\b|spisepind|bestik|\bske\b|grill|pizzaovn|havemøbel|haveslange|ukrudt|plæneklipper|stige|værktøj|gasregulator|regulator|brænder"),
]


def _first_match(rules, text: str) -> str | None:
    t = text.lower()
    for name, pattern in rules:
        if re.search(pattern, t):
            return name
    return None


# Ting, der ikke er mad: "glas" og "plast" er materialer, ikke fremmedlegemer.
_NONFOOD_ORDER = ["Kemi og giftstoffer", "Brand og stød", "Kvælning og skader", "Bakterier og skimmel"]


def aarsag(title: str, reason_text: str, nonfood: bool = False) -> str:
    """Årsag: tjek først titlen, derefter begrundelsen."""
    if not (title or reason_text):
        return "Ikke oplyst"
    rules = _AARSAG_REGLER
    if nonfood:
        d = dict(_AARSAG_REGLER)
        rules = [(n, d[n]) for n in _NONFOOD_ORDER]
    return _first_match(rules, title or "") or _first_match(rules, reason_text or "") or (
        "Andet" if reason_text else "Ikke oplyst"
    )


# Fødevarestyrelsen: alt er mad og drikke, undtagen køkkengrej og dyrefoder.
FOEDEVARE_KATEGORI_REGLER = [
    ("Andet", r"\bkatte?\b|\bhunde?\b|kæledyr|dyrefoder|fuldfoder|\bfoder\b"),
    ("Bolig og have", r"spisepind|spaghetti-ske|\bske\b|drikkeglas|drikkedunk|bestik|tallerken|køkkenredskab|termokrus"),
]


def kategori(text: str, default: str = "Andet", rules=None) -> str:
    return _first_match(rules if rules is not None else _KATEGORI_REGLER, text or "") or default


# Butikker, vi genkender i "solgt i"-tekster. Navn som vist på siden -> mønster.
_BUTIKKER = [
    ("Netto", r"\bnetto\b(?!\s*(?:vægt|indhold))"),
    ("Føtex", r"\bf(?:ø|oe)tex"),
    ("Bilka", r"\bbilka"),
    ("Salling", r"\bsalling (?:butikker|aarhus|århus|aalborg|ålborg)|\bsalling\b(?! ?(?:group|øko|økologi))"),
    ("Rema 1000", r"\brema ?1000"),
    ("Lidl", r"\blidl"),
    ("Aldi", r"\baldi\b"),
    ("Kvickly", r"\bkvickly"),
    ("SuperBrugsen", r"\bsuper ?brugsen"),
    ("Dagli'Brugsen", r"\bdagli.?brugsen"),
    ("Brugsen", r"(?<![a-zæøå'’])brugsen"),
    ("365discount", r"\b365 ?discount|\bcoop ?365"),
    ("Irma", r"\birma\b"),
    ("Coop.dk", r"\bcoop\.dk"),
    ("Meny", r"\bmeny\b"),
    ("Spar", r"\bspar\b"),
    ("Min Købmand", r"\bmin købmand"),
    ("Letkøb", r"\bletkøb"),
    ("Løvbjerg", r"\bløvbjerg"),
    ("ABC Lavpris", r"\babc\b"),
    ("Nemlig.com", r"\bnemlig"),
    ("Wolt Market", r"\bwolt"),
    ("Matas", r"\bmatas"),
    ("Normal", r"\bnormal\b(?!t)"),
    ("Harald Nyborg", r"harald nyborg"),
    ("Jem & Fix", r"jem ?& ?fix"),
    ("Bauhaus", r"\bbauhaus"),
    ("Silvan", r"\bsilvan"),
    ("Jysk", r"\bjysk\b"),
    ("BR", r"\bbr\b|\bbr\.dk"),
    ("Flying Tiger", r"flying tiger"),
    ("Søstrene Grene", r"søstrene grene"),
    ("Superland", r"\bsuperland"),
    ("Coop (kæden generelt)", r"\bcoop(?:-butikker|s butikker)?\b(?!\s*(?:\.dk|365|danmark))"),
    ("Salling Group (kæden generelt)", r"salling group(?:s)?\b(?:\s*(?:-|s)?\s*butikker)?"),
    ("Dagrofa (kæden generelt)", r"\bdagrofa"),
]


def butikker(text: str) -> list[str]:
    t = (text or "").lower()
    return [name for name, pattern in _BUTIKKER if re.search(pattern, t)]
