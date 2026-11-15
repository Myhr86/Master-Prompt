# Konstruksjonsrapport og kvalitetskontroll

Alle tall i denne rapporten er beregnet av `CAD_SOURCE/kortholder.py` på den faktiske
CAD-geometrien (rådata: `qc_rapport.json`). Rapporten gjelder standardvarianten
**T = 6,00 mm, kerf 0,15 mm, klaring 0,20 mm/side**.

## 1. Konseptvalg

**Rotert, ortogonal trestamme.** Hele tverrsnittet er bygget i et hjelpesystem som er
vippet θ = 20° bakover. Alle fem trepanelene er **rene rektangler** som står 90° på
hverandre i dette systemet. Det gir:

* Alle tre-mot-tre-skjøter blir rette **90° buttskjøter** (stor limflate, ingen gjæring).
* Laseren skjærer bare rette, rektangulære deler – minimal feilrisiko, minimalt svinn.
* **Alle vinkler ligger i det 3D-printede endestykket**, som dermed også er jigg ved liming.
* Hyllene står vinkelrett på ryggstøttene, dvs. de heller 20° bakover: kortene glir av seg
  selv inn i hjørnet mot ryggstøtten. Ingen klemming, ingen spor som må treffe korttykkelsen.

**Skjult innfesting.** Panelendene stikker 8 mm inn i blinde lommer i endestykkene. Det
eneste synlige er overgangen tre → svart plast. Ingen skruer, ingen gjennomgående tapper.
Lommene har 0,5 mm innføringsfas og hjørneavlastning (R0,7) slik at skarpe laserhjørner
passer selv om printeren runder innvendige hjørner.

**Skjult stålstang Ø10** i hulrommet under hylle 2 gir vekt lavt og bakpå, og kobler
endestykkene sammen. Den er usynlig forfra og bakfra.

**Hvorfor 6 mm og ikke 4 mm?** Vurdert og beholdt:
* 6 mm kant gir 6 × 238 mm limflate i buttskjøtene (4 mm gir 33 % mindre, og 4 mm-kant er
  skjør å lime i butt).
* Paneler over 238 mm fritt spenn: 6 mm er stivt nok til å være «premium»-stivt med kort i;
  4 mm vil kunne bøyes merkbart når kort presses ned i midten.
* Vekt og visuell tyngde (proporsjoner mot 14 mm endestykker).
* Falcon 2 (22/40 W) skjærer 6 mm bjørk i 1–2 pass.
Ulempe: laserkanten blir litt skrå og mer brent på 6 mm → kompensert med kerf-parameter
og klaring i lommene.

## 2. Kortgeometri – beregning

Standard kort 63 × 88 mm (parametrisk: `--kort-bredde`, `--kort-hoyde`).

| Parameter | Verdi | Begrunnelse |
|---|---|---|
| Kortvinkel θ | 20° fra loddrett | Ved typisk siktvinkel 30–55° ned (sittende ved bord, 30–60 cm avstand) ser man kortene nesten vinkelrett. Mer vinkel = mer dybde; mindre = dårligere lesbarhet ovenfra. |
| Nivåforskjell ΔU | 42 mm langs kortet | Bakre rads indeks må stikke opp over fremre rad. |
| Radavstand D | 50 mm | Gir parallakse: jo høyere blikk, jo mer av bakre rad vises. |
| Kort per rad | 13 (totalt 26) | Innvendig lengde 222 mm − 2 × 1,5 mm luft. |
| Deling (pitch) | **13,0 mm** synlig per kort | Indeks (rang + farge) er ca. 8–10 mm bred → leses fullt ut. |
| Kanal fremre rad | 8 mm | Maks stabel 13 × 0,30 = 3,9 mm (konservativ stiv modell) → **4,1 mm reserve**. |
| Støtte fremre kort | 48 mm = **55 %** av korthøyden | Kort kan ikke tippe forover/bakover. |
| Støtte bakre kort | 52 mm = **59 %** | |
| Frontlepp over hylle 1 | 16 mm | Skjuler kun nederste del av fremre kort (ikke indeksen). |

**Synlig del av bakre rads kort** over toppen av fremre rad, som funksjon av blikkvinkel
(`synlighetsstudie.png`). Indeks krever ≈ 25 mm.

| Blikk ned (°) | 15 | 20 | 25 | 30 | 35 | 40 | 45 | 50 | 55 |
|---|---|---|---|---|---|---|---|---|---|
| Synlig (mm) | 37 | 42 | 47 | **52** | 56 | 62 | **67** | 73 | 80 |

Selv ved svært lavt blikk (15°) er 37 mm synlig → indeksen er alltid lesbar.

![Sideprofil](maaltegning_sideprofil.png)

## 3. Hovedmål

| | Verdi |
|---|---|
| Lengde × dybde × høyde (holder) | **250,0 × 112,3 × 89,7 mm** |
| Høyeste punkt med kort | 119,6 mm |
| Trepanelenes lengde | 238,0 mm (8 mm inn i hver lomme) |
| Endestykke | 14 mm tykt, 5 mm gods rundt treverket, R4 profil, R2 ytterkant |
| Tre over bord | 5,5 mm (endestykkene bærer) |

## 4. Toleranser og passform

| Grensesnitt | Nominelt | Kontroll |
|---|---|---|
| Panel ↔ lomme (tykkelse) | T + 2 × 0,20 mm | min. luft rundt hele tverrsnittet = **0,200 mm** ✔ |
| Panel ↔ lomme (bredde/posisjon) | 0,20 mm/side | ✔ (samme offset) |
| Hjørneavlastning | R0,7 i alle 11 ytre trehjørner | ✔ |
| Lommedybde / panel-innstikk | 8,0 / 8,0 mm | panelet bunner → lengde 250,0 mm |
| Stang ↔ hull | Ø10,50 (0,25/side) | ✔ |
| Stang ↔ treverk | 2,2 mm luft | ✔ |
| Minste vegg rundt lomme | **4,3 mm** | krav ≥ 3,5 ✔ |
| Vegg stanghull ↔ lomme | 1,75 mm | krav ≥ 1,5 ✔ (var 1,05 i første versjon – forbedret) |
| Gods under stanghull | 3,0 mm | ✔ |
| Kerf-kompensasjon | 0,15 mm full kerf (0,075 utover) i SVG | parameter `--kerf` |

**Følsomhet for platetykkelse** (`toleranseanalyse.txt`): lomme laget for 6,00 mm, treverk
med annen faktisk tykkelse:

| Faktisk T | 5,6 | 5,7 | 5,8 | 5,9 | **6,0** | 6,1 | 6,2 |
|---|---|---|---|---|---|---|---|
| Min. luft (mm) | −0,07 | +0,04 | +0,08 | +0,13 | **+0,20** | +0,05 | −0,24 |

Konklusjon: **mål platen og bruk riktig variant** (ferdige sett for 5,6 / 5,8 / 6,0 / 6,2 / 6,4,
eller generer eksakt). Grunnen til at også *tynnere* plate gir problemer er at
posisjonen til bakpanelet bestemmes av S2-bredden (= D − T), ikke bare av tykkelsen.

## 5. Digital sammenstilling – kontrollresultater

| Kontroll | Metode | Resultat |
|---|---|---|
| Lukkede, gyldige volum | trimesh `is_watertight` på alle 8 deler + 2 testdeler | **Alle vanntette** ✔ |
| Kollisjon mellom deler | Boolsk snitt (manifold3d), alle 28 par | **0 mm³** ✔ |
| Kollisjon kort ↔ holder | 26 kort × 8 deler | **0 mm³** ✔ |
| Kollisjon kort ↔ kort | innen rad + fremre mot bakre rad | **0 mm³** ✔ |
| Treverk inne i lomme | Shapely `contains` | ✔ |
| Montering mulig | Alle deler settes inn aksialt (x) i blinde lommer; ingen underskjæringer | ✔ |
| Printbarhet | PrusaSlicer 2.7.2 CLI, uten støtte | slices OK, 49 g / endestykke ✔ |
| OpenSCAD ↔ CadQuery | Boolsk symmetrisk differanse | 0,36 % (kun avrundingsmetode); volum 0,08 % ✔ |
| Venstre/høyre | Speilvendt; kryssjekk med kun rotasjoner | riktig håndhet ✔ |
| Laserfiler | alle konturer lukket, gyldige, ingen overlapp/doble linjer, innenfor 400 × 400 | ✔ (2 sett: 387 × 328 mm) |

## 6. Stabilitet

| | Uten stang | **Med stang (standard)** |
|---|---|---|
| Totalvekt inkl. 26 kort | 359 g | **505 g** |
| Tyngdepunkt (y, z) | – | 52,6 / 29,5 mm |
| Fotavtrykk (y) | 8,3 – 103,6 mm | 8,3 – 103,6 mm |
| Tippevinkel forover | – | **56°** |
| Tippevinkel bakover | 49° | **60°** |
| Kraft på øverste kortkant for å velte bakover | 1,27 N | **2,1 N** |

Vurdering: Uten stanga tipper holderen bakover ved et lite dytt på toppen av et kort (≈ 130 g
kraft). Det ble vurdert som for svakt for et premiumprodukt → **stålstang innført**.
Med silikonføtter vil holderen i praksis heller skli enn velte.

Massedata: bjørk 680 kg/m³, PETG 1270 kg/m³ × 0,62 effektiv fylling, stål 7850 kg/m³,
kort 1,8 g.

## 7. Kjente begrensninger / ikke verifisert

* Ingen fysisk prototype er laget i dette arbeidet. Passform, laserinnstillinger og
  printinnstillinger er **beregnet og digitalt kontrollert, ikke fysisk testet**. Kjør
  testfilene (kerf, tykkelse, passformramme) før serieproduksjon.
* Kortstabelen er modellert som stive kort (konservativt: 3,9 mm). Ekte kort bøyer seg og
  gir tynnere stabel.
* Laserskjært 6 mm har svak konisitet (kanten er ikke helt vinkelrett). Det gir litt mer
  luft på én side i lomma – epoxy fyller dette.
* Lommeklaring 0,20 mm er valgt for PETG. Bruk klaringstesten for din printer.
* Det nevnte referansebildet fulgte ikke med forespørselen; designet er utviklet fra den
  skriftlige beskrivelsen.

## 8. Parametere (endres i `kortholder.py` eller via kommandolinje)

`T` platetykkelse · `KERF` · `CLR` lommeklaring · `L` lengde · `THETA` kortvinkel ·
`CARD_W/H/T` · `N_ROW` · `C1, LIP1, DU, LIP2, D, H2` tverrsnitt · `M, T_CAP, POCKET` endestykke ·
`SPADE_H, SPADE_DEPTH` · `ROD_D` (0 = uten stang) · `FOOT_D` (0 = uten føtter).
