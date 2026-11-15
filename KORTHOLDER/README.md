# KORTHOLDER «Spar» – produksjonspakke

Premium kortholder for 26 spillekort i to nivåer. Valnøttbeiset 6 mm kryssfiner
(Creality Falcon 2) + matt svarte 3D-printede endestykker med sparsymbol.
**250 × 112 × 90 mm**, 505 g inkl. kort og skjult stålstang.

![](RENDER/01_produkt_perspektiv.png)

## Mappestruktur
| Mappe | Innhold |
|---|---|
| `STL/` | `endestykke_VENSTRE.stl`, `endestykke_HOYRE.stl` (speilvendte, lagt i printorientering), `TEST_passformramme.stl`, `TEST_klaring_spor.stl`, PrusaSlicer-profil, `varianter_tykkelse/T5.60 … T6.40` |
| `SVG_LIGHTBURN/` | `kortholder_2sett_400x400.svg`, `kortholder_1sett.svg`, `kortholder_1sett_KUN_SKJAERING.svg`, `deler_med_gravering_F_R2.svg`, `test_kerf_tykkelse_passform.svg`, `varianter_tykkelse/` |
| `CAD_SOURCE/` | `kortholder.py` (parametrisk hovedmodell, CadQuery), `endestykke.scad` (OpenSCAD), STEP-filer (endestykker + hel sammenstilling), render-oppsett |
| `RENDER/` | 9 visninger: perspektiv, spillerens synsvinkel, forfra, siden, ovenfra, eksplodert, bakfra, uten kort, detalj |
| `DOKUMENTASJON/` | `MONTERINGSVEILEDNING.md/.pdf`, `KONSTRUKSJONSRAPPORT.md/.pdf`, måltegning, synlighetsstudie, lommedetalj, toleranseanalyse, `qc_rapport.json` |

## Kom i gang
1. Mål platetykkelsen → velg filsett (se monteringsveiledning pkt. 3).
2. Skjær `test_kerf_tykkelse_passform.svg`, print `TEST_passformramme.stl`, prøv passform.
3. Skjær `kortholder_2sett_400x400.svg`, print endestykkene, monter.

## Regenerere for egen plate / kortstørrelse
```bash
pip install -r CAD_SOURCE/requirements.txt
python3 CAD_SOURCE/kortholder.py --tykkelse 5.74 --kerf 0.18 --klaring 0.20
python3 CAD_SOURCE/kortholder.py --kort-bredde 57 --kort-hoyde 89   # bridgekort
```
Scriptet skriver alle STL/STEP/SVG på nytt og kjører hele konstruksjonskontrollen
(`DOKUMENTASJON/qc_rapport.json`, `"ALL_OK": true` når alt består).

Fargekoder i SVG: **rød #FF0000 = skjær**, **blå #0000FF = graver (fill)**. Kerf 0,15 mm er kompensert.
