# Tilbagekaldt.nu

En gratis og uofficiel hjemmeside, der samler tilbagekaldte varer i Danmark fra de seneste 12 måneder. Man kan søge på varenavn, mærke, virksomhed eller stregkode og filtrere på kategori, butik, årsag og dato.

Siden bruger ingen cookies og ingen sporing og har intet login.

## Kilder

| Kilde | Hvad vi henter |
|---|---|
| Fødevarestyrelsen | Tilbagekaldte fødevarer (RSS-feed + den enkelte sag) |
| Rema 1000 | Rema's liste over varer, der er trukket tilbage |
| Erhvervsstyrelsen (produkter.dk) | Tilbagekaldte produkter, der ikke er mad – fx legetøj, elektronik og biler |
| Coop | Coops pressemeddelelser om tilbagekaldelser |
| Netto (Salling Group) | Salling Groups liste over tilbagekaldte varer, der er solgt i Netto |

Vi gemmer kun korte, faktuelle felter og linker altid til kilden.

## Sådan opdaterer siden sig selv

Hver morgen kl. ca. 6–7 henter GitHub alle kilder, gemmer de nye data og lægger siden ud igen. Du skal ikke gøre noget.

- **Se om det virker:** Gå til repositoryet på GitHub og klik på fanen **Actions**. Et grønt flueben betyder, at det gik godt.
- **Opdater nu:** Fanen **Actions** → **Opdater siden** (i venstre side) → knappen **Run workflow** → **Run workflow**.
- Nederst på hjemmesiden står det, hvornår hver kilde sidst blev hentet.

## Sådan ser du siden på din egen computer

1. Åbn projektmappen.
2. Dobbeltklik på **vis-siden.bat**.
3. Siden åbner i din browser på http://localhost:8000. Luk det sorte vindue, når du er færdig.

## Sådan opdaterer du i hånden på din egen computer

Åbn en terminal i projektmappen (i VS Code: menuen **Terminal** → **New Terminal**) og skriv:

```
python run.py
```

Vil du kun hente én kilde, skriv dens navn bagefter: `fvst`, `rema`, `produkter`, `coop` eller `netto`. Fx `python run.py rema`.

## Hvis en kilde fejler

Fejler en kilde, eller giver den pludselig 0 resultater, beholder siden de gamle data, og kilden bliver markeret med **⚠ Fejler lige nu** nederst på siden. Resten af siden virker videre.

Typiske årsager:
- **Kilden er nede et øjeblik.** Det retter sig som regel selv næste morgen.
- **Kilden har lavet sin side om.** Så skal koden til den kilde rettes. Åbn Claude Code i projektmappen og skriv fx: *"Netto fejler på siden. Find ud af hvorfor og ret det."*

Fejlbeskeden kan ses på GitHub: fanen **Actions** → klik på den seneste kørsel → **opdater** → **Hent kilder**.

## Hvis nogen beder om at få noget rettet eller fjernet

**Fjern først, diskutér bagefter.** Det er den sikreste måde at undgå uenigheder på.

1. Åbn filen `data/fjernet.json`.
2. **En enkelt sag:** Tilføj sagen under `"sager"` med kildens link, grunden og datoen:
   ```json
   "sager": [
     {"url": "https://www.foedevarestyrelsen.dk/...", "grund": "Virksomheden bad om det", "dato": "2027-01-05"}
   ]
   ```
3. **En hel kilde** (fx hvis en butik beder os stoppe): Tilføj den under `"kilder_slaaet_fra"`:
   ```json
   "kilder_slaaet_fra": [
     {"kilde": "rema", "grund": "Rema 1000 bad os stoppe", "dato": "2027-01-05"}
   ]
   ```
   Så hentes der heller ikke mere fra den kilde.
4. Gem filen og læg den op på GitHub (eller bed Claude Code om det). Siden er opdateret få minutter efter.

Du kan også bede Claude Code: *"Fjern sagen om X fra siden via fjernet.json."*

## Hvor ligger hvad

| Mappe/fil | Indhold |
|---|---|
| `run.py` | Starter hentningen af alle kilder og bygger data til siden |
| `scraper/` | Én fil pr. kilde + regler for kategorier, årsager og dubletter |
| `data/sources/` | Alle hentede data pr. kilde (historikken) |
| `data/fjernet.json` | Sager og kilder, der ikke må vises |
| `site/` | Selve hjemmesiden (HTML, CSS, JavaScript og de færdige data) |
| `.github/workflows/opdater.yml` | Den daglige automatiske opdatering |

Programmet bruger kun Python – der skal ikke installeres andet.

## Regler for hentning

- Vi tjekker robots.txt og bruger RSS eller åbne data, før vi henter websider.
- Mindst 2 sekunder mellem opslag på samme side, og sider, vi allerede har, hentes ikke igen (undtagen Fødevarestyrelsens sager under 7 dage gamle, én gang i døgnet, da de nogle gange bliver opdateret).
- Vi omgår aldrig blokeringer, login eller CAPTCHA.
- Vi opfinder aldrig data. Mangler et felt i kilden, står det tomt.
