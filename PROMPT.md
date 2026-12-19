# Opgave: Hjemmeside med tilbagekaldte varer i Danmark

Du skal bygge en offentlig og gratis hjemmeside sammen med mig. Den samler tilbagekaldte varer fra danske myndigheder og butikker ét sted, så man kan søge og filtrere i dem.

## Sådan arbejder vi

- Jeg er ikke udvikler. Forklar hvert trin i almindeligt dansk, og fortæl mig præcist, hvad jeg skal klikke på eller skrive.
- Stil mig spørgsmål undervejs, få ad gangen og med dit eget forslag til svar. Bliv ved, til du mener, at vi er færdige. Gæt ikke på noget, der ændrer resultatet.
- Arbejd i etaperne nedenfor. Stop efter hver etape, vis mig resultatet, og vent på mit ok.
- Spørg mig, før du opretter noget på GitHub, uploader kode eller gør siden offentlig.
- Opfind aldrig data. Mangler et felt i kilden, skal det stå tomt.

## Allerede besluttet

| Emne | Valg |
|---|---|
| Målgruppe | Offentlig og gratis, intet login |
| Historik | Seneste 12 måneder |
| Funktioner i version 1 | Søgning og filtre |
| Filtre | Kategori, butik, årsag, dato |
| Drift | Online, opdaterer sig selv |
| Værktøjer | VS Code, Claude Code og GitHub |
| Sprog | Dansk |

Ikke med i version 1: mail-beskeder, stregkodescanner, login, EU Safety Gate og andre butikker.

## Kilder

Undersøg hver kilde, før du skriver kode til den. Adresserne er fundet via søgning, så bekræft, at de virker.

| Kilde | Adresse | Det ved vi |
|---|---|---|
| Fødevarestyrelsen | https://foedevarestyrelsen.dk/handlers/DynamicRss.ashx?id=8c2cdc12-6a58-43d1-8b4e-97aa96dedd0c | RSS-feed med titel, link, dato og afkortet beskrivelse. Detaljerne skal hentes fra hver enkelt side. |
| Sikkerhedsstyrelsen | https://www.sik.dk/farlige-produkter | Arkiv fordelt på flere sider (`?page=1` osv.) |
| Rema 1000 | https://rema1000.dk/vareinformation | Tabel med dato, produkt, stregkode, holdbarhed, batch og link til Fødevarestyrelsen |
| Netto | https://sallinggroup.com/tilbagekaldelser | Salling Groups side, kun nonfood. Medtag kun varer, hvor Netto står som butik. Nogle har kun måned og år. |
| Coop | https://coop.dk/kontakt/pressekontakt/pressemeddelelser/ | Pressemeddelelser. Medtag kun dem om tilbagekaldelser. Find selv den rigtige oversigtsside. |

Regler for hentning:

- Tjek robots.txt og vilkår for hver kilde. Er hentning ikke tilladt, så stop og spørg mig.
- Brug RSS eller andre officielle data, før du scraper.
- Vent mindst 2 sekunder mellem opslag på samme side, og hent ikke detaljesider igen, som vi allerede har.
- Omgå aldrig blokeringer, login eller CAPTCHA.
- Skriv korte, faktuelle felter, og link altid til kilden. Kopiér ikke hele tekster eller billeder.

## Data

Gem én post pr. tilbagekaldelse med en liste af varer, fordi én tilbagekaldelse kan dække flere varer.

- **Tilbagekaldelse:** id, titel, dato, kategori, årsag, risiko, råd til forbrugeren, virksomhed, butikker, kilder med link, hentet-tidspunkt
- **Vare:** navn, mærke, stregkode, størrelse, batchnummer, holdbarhedsdato

Regler:

- **Dubletter:** Samme vare kan ligge hos både myndighed og butik. Slå kun sammen ved samme link til Fødevarestyrelsen, eller ved samme stregkode og datoer højst 14 dage fra hinanden. Behold alle kilder. Er du i tvivl, så lad dem stå hver for sig.
- **Samme vare, nyt parti:** Forskellige batchnumre eller holdbarhedsdatoer må aldrig forsvinde ved sammenlægning.
- **Stregkoder:** Gem dem som tekst, så foranstillede nuller ikke forsvinder.
- **Kategori og årsag:** Brug faste lister og enkle nøgleordsregler, ingen betalt AI. Kan en post ikke placeres, hedder den "Andet" eller "Ikke oplyst".
- **Upræcise datoer:** Vis dem, som kilden gør, fx "april 2026".

Startforslag, som du skal afstemme med de rigtige data:

- Kategorier: Mad og drikke, Legetøj og børn, Elektronik, Bolig og have, Tøj, Transport, Fyrværkeri, Andet
- Årsager: Bakterier, Allergener, Fremmedlegemer, Kemi og giftstoffer, Brand og stød, Kvælning og skader, Andet, Ikke oplyst

## Teknik

- Python henter og renser data og gemmer dem som JSON.
- Hjemmesiden er simpel HTML, CSS og JavaScript uden framework.
- GitHub Actions henter nye data hver dag og kan også startes manuelt. GitHub Pages viser siden.
- Én fil pr. kilde, så en fejl ét sted ikke stopper resten.
- Fejler en kilde, eller giver den pludselig 0 resultater, så behold de gamle data og markér kilden som fejlet.
- Ingen adgangskoder eller nøgler i koden.

Foreslår du noget andet, så forklar hvorfor, før du gør det.

## Hjemmesiden

- Søgefelt øverst, der finder på varenavn, mærke, virksomhed og stregkode
- Filtre, der kan kombineres, og en knap til at nulstille dem
- Nyeste først, med antal resultater
- Hvert kort viser vare, dato, butik, årsag og hvad man skal gøre. Klik viser stregkode, batch, holdbarhed og links til kilder.
- Synligt pr. kilde: hvornår den sidst blev opdateret, og om den fejler
- Virker først og fremmest godt på mobil, og kan bruges med tastatur og skærmlæser
- Ingen cookies eller tracking
- Ved ingen resultater: skriv "Ingen match i vores data", aldrig at varen er sikker
- Tydelig tekst om, at siden er uofficiel, kan mangle varer, og at man altid skal tjekke kilden
- Brug ikke myndigheders eller butikkers logoer, og lad ikke siden ligne en officiel side

## Etaper

1. **Undersøg:** Tjek alle kilder. Vis en tabel med, hvad der kan hentes, hvad der mangler, og hvad der driller. Byg intet endnu.
2. **Fødevarestyrelsen:** Byg den første kilde, og vis mig 10 rigtige poster ved siden af deres links.
3. **Hjemmesiden:** Byg siden med data fra etape 2, og vis den på min computer.
4. **Resten af kilderne:** Tilføj dem én ad gangen i rækkefølgen Rema 1000, Sikkerhedsstyrelsen, Coop, Netto. Tilføj derefter dubletreglerne.
5. **Online:** Sæt GitHub op sammen med mig, og få den daglige opdatering til at køre.
6. **Slutkontrol:** Gå listen nedenfor igennem, og vis mig resultatet.

## Færdig når

- Alle 5 kilder er med, eller jeg har godkendt, at en udgår
- 5 tilfældige poster pr. kilde stemmer med originalen (eller alle, hvis der er færre)
- Søgning og alle fire filtre virker, også på mobil
- Den daglige opdatering har kørt uden fejl på GitHub
- En test viser, at siden stadig virker, når én kilde fejler
- README forklarer i almindeligt dansk, hvordan jeg starter, opdaterer og retter siden

## Start nu

Læs alt ovenfor. Stil mig først disse spørgsmål sammen med dem, du selv mangler svar på:

1. Hvad skal siden hedde?
2. Hvilken stil skal den have, fx enkel og rolig eller mere avisagtig?
3. Må koden ligge offentligt på GitHub? Det kræver gratis GitHub Pages normalt.
4. Bruger jeg Windows eller Mac, og er Python og Git installeret? Hjælp mig med at tjekke det.

Gå derefter i gang med etape 1.
