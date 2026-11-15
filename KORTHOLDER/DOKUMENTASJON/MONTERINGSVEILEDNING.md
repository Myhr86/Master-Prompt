# Monteringsveiledning – Premium kortholder «Spar»

Kortholder i valnøttbeiset kryssfiner med matt svarte 3D-printede endestykker.
To rader, 13 + 13 = **26 kort**. Mål: **250 × 112 × 90 mm** (L × D × H).

![Produkt](../RENDER/01_produkt_perspektiv.png)

---

## 1. Oversikt over delene

![Eksplodert visning](../RENDER/06_eksplodert_montering.png)

| Del | Navn | Antall | Mål (L × B × T) | Materiale | Fil |
|---|---|---|---|---|---|
| **F** | Frontpanel / front-lepp | 1 | 238,0 × 27,1 × 6 | Kryssfiner | `SVG_LIGHTBURN/kortholder_1sett.svg` |
| **S1** | Hylle 1 (fremre rad) | 1 | 238,0 × 8,0 × 6 | Kryssfiner | ″ |
| **R1** | Ryggstø 1 / midtpanel | 1 | 238,0 × 54,0 × 6 | Kryssfiner | ″ |
| **S2** | Hylle 2 (bakre rad) | 1 | 238,0 × 44,0 × 6 | Kryssfiner | ″ |
| **R2** | Ryggstø 2 / bakpanel | 1 | 238,0 × 81,8 × 6 | Kryssfiner | ″ |
| **EV** | Endestykke VENSTRE | 1 | 112 × 90 × 14 | PETG matt svart | `STL/endestykke_VENSTRE.stl` |
| **EH** | Endestykke HØYRE (speilvendt) | 1 | 112 × 90 × 14 | PETG matt svart | `STL/endestykke_HOYRE.stl` |
| **ST** | Stålstang Ø10 × 237 mm (skjult vekt) | 1 | Ø10 × 237 | Blank stål / rustfritt | kjøpes |
| **FØ** | Silikonføtter Ø8 × 2–2,5 mm | 4 | Ø8 | Silikon, selvklebende | kjøpes |

Målene gjelder for **6,00 mm** plate. Bredden på S2, R1, F og R2 endres litt med
faktisk platetykkelse – bruk alltid filene for *din* tykkelse (se punkt 3).

> Endestykkene er speilvendte, ikke like. VENSTRE og HØYRE må printes hver for seg.

## 2. Materialliste (per kortholder)

| Materiale | Mengde | Kommentar |
|---|---|---|
| 6 mm kryssfiner (bjørk, laserkvalitet) | ca. 250 × 240 mm (2 sett per 400 × 400 mm plate) | Velg plate med pen finérside. Fiberretning langs lengden (238 mm). |
| PETG matt svart (alt. PLA+ / «PLA Matte») | ca. 100 g (2 × 49 g) | PETG anbefales: tåler varme (bil/sol) og slag bedre. |
| Stålstang Ø10 mm | 237 mm | Gir +146 g vekt og dobbel tippestabilitet. Kan sløyfes. |
| Trelim D3 (f.eks. Casco Trelim Ekstra / Titebond II) | litt | Tre mot tre. |
| 2-komponent epoxy, 5–30 min | litt | Endestykker og stang. Alternativ: CA-lim i gel-form. |
| Valnøttbeis + hardvoksolje | litt | Se punkt 7. |
| Silikonføtter Ø8 mm | 4 stk | Selvklebende. |
| Sandpapir P120/P180/P240, slipekloss, malertape, strammestropp eller kraftige strikker | | |

## 3. Først: test material og toleranser (viktig!)

Ingen «6 mm» kryssfiner er nøyaktig 6,00 mm. Lommene i endestykkene har
**0,20 mm klaring per side**, og konstruksjonsanalysen viser at passformen tåler
ca. **−0,1 / +0,1 mm** avvik mellom fil og faktisk plate (se `toleranseanalyse.txt`).
Derfor:

1. **Mål platetykkelsen** med skyvelære 5–6 steder. Bruk snittet.
2. **Skjær testfilen** `SVG_LIGHTBURN/test_kerf_tykkelse_passform.svg`.
   - **Kerf:** mål kvadratene K1–K3 (nominelt 20,00 mm). `kerf = 20,00 − målt`.
     Filene er kompensert for kerf = **0,15 mm**. Avviker målt kerf, sett
     LightBurn *Kerf Offset* = (målt kerf − 0,15) / 2 på skjærelaget, eller regenerer filene.
   - **Tykkelsesmåler (kam):** sporet der en reststrimmel glir stramt inn = faktisk tykkelse.
3. **Velg riktig filsett:** bruk varianten som er **nærmest, men ikke tynnere enn** platen din:

   | Målt tykkelse | Bruk filer fra |
   |---|---|
   | 5,50 – 5,60 | `…/varianter_tykkelse/T5.60/` |
   | 5,61 – 5,80 | `…/varianter_tykkelse/T5.80/` |
   | 5,81 – 6,00 | hovedmappene (`STL/`, `SVG_LIGHTBURN/`) |
   | 6,01 – 6,20 | `…/varianter_tykkelse/T6.20/` |
   | 6,21 – 6,40 | `…/varianter_tykkelse/T6.40/` |

   Eller generer eksakt: `python3 CAD_SOURCE/kortholder.py --tykkelse 5.74`
4. **Print `STL/TEST_passformramme.stl`** (ca. 15 g, ca. 1,5 t) og sett sammen de fem korte
   testpanelene (40 mm) fra testfilen i den. Alt skal gli inn med fingertrykk.
5. Valgfritt: **`STL/TEST_klaring_spor.stl`** – 5 spor med klaring +0,05 til +0,25 mm per side
   (1–5 prikker). Viser hvilken klaring *din* printer gir. Standard (0,20) = 4 prikker.
   Endre med `--klaring`.

## 4. Laserskjæring (Creality Falcon 2, LightBurn)

* Importer SVG (File → Import). Mål er i mm; sjekk at delen er 238 mm lang.
* **Rød (#FF0000, lag 02) = SKJÆR (Line).** **Blå (#0000FF, lag 01) = GRAVER (Fill).**
* Kjør **graveringslaget først**, deretter skjæring (LightBurn: lagrekkefølge). Den graverte
  siden blir *synlig* side: F → forsiden, R2 → baksiden (mot motspillerne), spissen mot
  panelets toppkant.
* Legg platen med **pen finérside opp**, fiberretning langs x-aksen.
* Startverdier (må verifiseres på testfilen – de er **ikke testet** på din maskin/plate):

  | Falcon 2 | Skjæring 6 mm bjørk | Gravering (Fill, 0,1 mm linjeavstand) |
  |---|---|---|
  | 12 W | 100 %, 150–200 mm/min, 2–3 pass | 3000 mm/min, 30–40 % |
  | 22 W | 100 %, 300–400 mm/min, 1–2 pass | 4000 mm/min, 20–30 % |
  | 40 W | 100 %, 500–700 mm/min, 1 pass | 6000 mm/min, 15–25 % |

* **Air assist på** ved skjæring (renere kant, mindre brent). Fokus: midt i platen eller
  på overflaten etter Creality-anbefaling for din modell.
* Filer: `kortholder_2sett_400x400.svg` (2 komplette sett på én 400 × 400-plate),
  `kortholder_1sett.svg`, `kortholder_1sett_KUN_SKJAERING.svg` (uten gravering),
  `deler_med_gravering_F_R2.svg` (kun panelene som graveres).

## 5. 3D-print av endestykkene

| Innstilling | Anbefaling |
|---|---|
| Materiale | **PETG matt svart** (235–245 °C / seng 75–85 °C). PLA+ matt går fint innendørs. |
| Orientering | **Innerflaten ned** (lommene ned mot platen, sparsymbolet opp). STL-ene er allerede lagt riktig. |
| Byggeplate | Teksturert PEI gir matt, jevn innerflate. Lim-stift/separasjon for PETG på glatt PEI. |
| Lagtykkelse | 0,20 mm (0,16 mm for finere avrunding) |
| Vegger / topp / bunn | **4 vegger**, 6 topplag, 4 bunnlag |
| Infill | 30 % gyroid |
| Støtte | **Ingen.** Lommetakene er korte brospenn (≈6,5 mm). Verifisert i PrusaSlicer 2.7. |
| Elefantfot-kompensasjon | 0,1–0,2 mm (delen har også 0,6 mm fas mot platen) |
| Søm | Bak / «aligned» |
| Forbruk | 49 g per endestykke (PrusaSlicer; ca. 4 t 45 min ved forsiktige hastigheter – raskere på moderne printere) |

Etter print: fjern eventuell streng i lommene. **Ikke** fil i lommeveggene før testmontering.

## 6. Montering

### 6.1 Forbered treverket
1. Pusse alle flater lett med P180 → P240 i fiberretningen.
2. Rund av **kun synlige toppkanter** (topp av F, R1 og R2) med slipekloss, ca. R1.
   **Ikke** rund av panelendene (går inn i lommene) eller kanter som skal limes.
3. Laserbrente kanter: puss lett hvis du vil ha lysere kant – mørk kant passer godt til valnøtt.

### 6.2 Tørrmontering (uten lim)
1. Legg venstre endestykke med lommen opp.
2. Stikk inn R2, S2, R1, S1 og F i sine spor. Stålstanga i det runde hullet.
3. Trykk høyre endestykke på. Alle deler skal bunne i lommene (8 mm).
4. Sjekk at holderen står plant og at kortene glir lett inn.

### 6.3 Liming av trestammen (endestykkene som jigg)
1. Ta av høyre endestykke. Trekk ut panelene ett og ett og påfør **tynn stripe trelim** på
   limflatene: S1 mot R1 og F, S2 mot R1 og R2 (kantene som butter mot flatene).
2. Sett alt sammen igjen med **begge endestykkene som jigg – uten lim i lommene**.
3. Spenn sammen på langs med strammestropp. Tørk bort limsøl straks med fuktig klut
   (spesielt i kortkanalene). La herde 1 time.
4. Trekk av endestykkene. Trelim fester dårlig til PETG, så de løsner.

### 6.4 Overflatebehandling (se punkt 7) – før endestykkene limes
Tape over de siste **8 mm** i hver ende (de skal limes med epoxy).

### 6.5 Endelig montering
1. Rubb opp lommeveggene lett med P180 og tørk med isopropanol.
2. Bland epoxy. Påfør **tynt** på lommeveggene og panelendene (for mye presses ut).
   Litt epoxy i stanghullene.
3. Sett stanga inn, press endestykkene på. Spenn sammen, plasser på **plan flate** slik at
   alle fire hjørner står. Tørk overskudd med isopropanol.
4. Herdetid etter produsent (vanligvis 24 t før full styrke).
5. Fest silikonføttene i de 4 forsenkningene under endestykkene.

## 7. Overflatebehandling av treverket

**Valnøttfarge på bjørk:**
1. Puss P180 → P240. Støvfri.
2. Fukt lett med vann, tørk, puss P240 (hindrer at fibrene reiser seg etter vannbasert beis).
3. **Valnøttbeis** (vann- eller spritbasert). Test alltid på reststykke fra samme plate –
   bjørk kan bli flekkete; en tynn «pre-stain/sealer» eller fortynnet første strøk hjelper.
4. **Hardvoksolje** (f.eks. Osmo Polyx-Oil matt/silkematt eller tilsvarende), 2 tynne strøk,
   lett mellompuss med P320/grå slipesvamp. Gir et eksklusivt, matt og slitesterkt resultat.

**Mer eksklusivt alternativ:** kjøp kryssfiner med **ekte valnøttfinér** (laserkvalitet).
Da trengs bare olje – gir den mest premium følelsen og jevn farge.

**Sparsymbolet:** står tone-i-tone som standard. For et luksuspreg kan forsenkningen
(1,0 mm) fylles med gull-/messingvoks (f.eks. «Rub ’n Buff») eller akrylmaling – tørk av
overflaten med klut før det tørker.

## 8. Bruk og stell
* Fremre rad: kortene settes ned i kanalen bak frontleppen og lener seg mot midtpanelet.
* Bakre rad: kortene settes på hylle 2 og lener seg mot bakpanelet.
* Kortene glir av seg selv inn mot ryggstøtten (hyllene heller 20° bakover) – de klemmes ikke.
* Plasser holderen 30–60 cm foran deg: hele indeksen (verdi + farge) på alle 26 kort er synlig.
* Tørk av med lett fuktig klut. Unngå sol/varme over 70 °C (PETG) / 55 °C (PLA).
