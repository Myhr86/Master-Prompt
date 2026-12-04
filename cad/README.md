# Parametriske 3D-printmodeller (CadQuery)

Lokal generering av STEP- og STL-filer med geometrisk validering. Alt er gratis og åpen kildekode
(CadQuery og OpenCascade).

## Oppsett (én gang)

Krever Python 3.11–3.13 og [uv](https://docs.astral.sh/uv/).

```bash
cd cad
uv sync
```

## Enklest: CAD-verkstedet i nettleseren

Dobbeltklikk **`Start CAD.bat`** på Windows eller **`Start CAD.command`** på Mac og Linux. Da åpnes en side i
nettleseren der du kan:
- velge en modell eller et lagret oppsett
- endre mål i skjemaet (modellen oppdateres automatisk)
- rotere og zoome i en 3D-visning
- laste ned STL og STEP
- lagre målene som et nytt oppsett i `presets/`

### Nye modeller
**Maler uten AI.** Velg en av disse i nedtrekksmenyen under «Ny fra standardmål», fyll inn mål og lagre som oppsett:
- **Platestativ:** for en rund plate (med buet vugge, så den ikke ruller) eller en firkantet plate, med valgfri vinkel. Passer for dåpsplater, fat og skilt.
- **Veggoppheng:** plate med nøkkelhull for skruer i veggen og valgfrie kroker.
- **Flisstativ, buet (lett):** tynn bunnplate med midje og en buet støtte med hull. Bruker mindre plast.
- **Holder med spor:** ett eller flere skråstilte spor for fliser, kort og skilt.

**«+ Ny modell» (med AI).** Beskriv hva du trenger. Claude Code på PC-en din foreslår hvilke mål som
trengs, og kritiske mål må du fylle inn selv. Deretter skriver og tester Claude modellen, og den
kontrolleres uavhengig før den dukker opp i menyen. Dette bruker Claude-abonnementet ditt, ikke API-et,
og AI brukes bare når en ny modell lages. Claude får bare skrive i `models/`, `presets/` og `tests/`,
og bare kjøre `uv run build.py` og `uv run pytest`. Krever at Claude Code er installert og innlogget.
Valgfritt: `CAD_CLAUDE_MODEL=sonnet` velger modell, og `CAD_CLAUDE_CMD` angir stien til `claude`.

Siden kjører bare på din egen maskin (127.0.0.1). Lukk vinduet for å stoppe den. Første gang tar
oppstarten litt tid, fordi CadQuery lastes ned. 3D-visningen bruker three.js 0.160.0 fra `ui/vendor/` (MIT-lisens).

## Kommandolinjen

```bash
uv run build.py all                                  # alle presets
uv run build.py l_bracket_m4 --set length=60         # overstyr en parameter
uv run build.py flisstativ_liten_20mm --set clearance=0.4
uv run build.py tile_stand --params                  # vis alle parametere
uv run pytest                                        # tester
```

Hver modell gir én linje, for eksempel:
`OK   l_bracket_m4 bbox=40.00x20.00x40.00mm vol=5.73cm3 -> out/l_bracket_m4.{step,stl,svg}`.
Ugyldige mål gir `FEIL …` og avslutningskode 1.

**Forhåndsvisning:** åpne `out/index.html` i nettleseren. Siden viser alle SVG-visningene.
Vil du se modellen interaktivt i 3D, kan du bruke `ocp-vscode` i VS Code, eller åpne STL-filen i sliceren.

## Validering

Hver bygging sjekker at:
- modellen er én enkelt solid, er gyldig (BRepCheck) og er vanntett (ingen frie kanter)
- de ytre målene og volumet stemmer med en uavhengig analytisk beregning
- veggene er minst 3 × dysediameteren tykke, og at det er nok kantavstand og plass til forsenkningene
  (`check()` i hver modell)

## Modeller

| Preset | Modell | Merknad |
|---|---|---|
| `l_bracket_m4` | L-brakett, 2 forsenkede M4-hull per vinge, bredde 20 | Hull 4,5 mm (ISO 273 medium), senk 8,4 mm/90° (ISO 7046-1). Lengde, høyde og tykkelse er eksempelverdier. |
| `clearance_coupon_8mm` | Testbit med spor 8,4–9,2 mm | 1–5 prikker = klaring 0,4–1,2 mm |
| Platestativ / Veggoppheng / Holder med spor | Maler | Fyll inn målene dine i nettsiden |
| `flis_20x20cm` | Kompakt platestativ for flis 20×20 cm, 8 mm, ca. 1 kg, 70° | 60 mm bred. Tåler ca. 17° vipping. Bekreft `clearance` med testbiten. |
| `flis_20x20cm_buet` | Lett, buet stativ for samme flis | Tynn fot med midje, støtte med hull. Ca. 44 g PLA. |
| `flis_20x20cm_buet_uten_hull` | Samme, med hel støtte | Ingen overheng i støtten. Ca. 54 g PLA. |
| `flis_20x20cm_stor` | Stor utgave av samme stativ | 100 mm bred. Tåler ca. 25° bakover og 27° sideveis. |
| `flisstativ_liten_20mm` | Stativ for én flis 20×20×8, som hviler på 70° | 0,6 mm klaring og 1 mm fasing på sporkantene. Sporet vinkles automatisk mer for å kompensere for slark. |

### Flisstativet: slik går du fram
1. Mål flisens tykkeste punkt, med malingen på, med skyvelære. Er den ikke 8,0 mm, endre `tile_thickness` i både
   `presets/clearance_coupon_8mm.toml` og `presets/flisstativ_liten_20mm.toml`.
2. Print `clearance_coupon_8mm`. Det tar noen minutter.
3. Finn det trangeste sporet der flisen glir lett inn uten å skrape. Tell prikkene og sett tilhørende
   `clearance` i `presets/flisstativ_liten_20mm.toml`.
4. Kjør `uv run build.py flisstativ_liten_20mm` og print. Legg stativet med bunnen ned, uten support.
