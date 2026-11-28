# CAD-mappen: regler for Claude

Målet er lavt tokenforbruk. Brukeren justerer parametere og bygger selv.

- Les **aldri** filer i `out/` (STL, STEP, SVG, HTML). Bruk bare én-linjes utdata fra `build.py`.
- Bygg: `uv run -q build.py <preset|modell|all> [--set k=v]`. Test: `uv run -q pytest`.
- Kritiske mål (skruer, flismål, klaring, vinkler) skal komme fra brukeren eller fra en navngitt
  standard i en kommentar. Ikke gjett dem. Spør heller.
- Ny modell = `models/<navn>.py` med `Params` (dataclass), `check`, `build`, `expected_bbox`,
  `expected_volume` (analytisk), valgfritt `VIEWS` og `info`, + preset i `presets/` + test.
- Nettsiden: `ui/server.py` + `ui/index.html`. Skjemaet lages automatisk fra `Params`, `TITLE`, `LABELS`
  og `ADVANCED` i hver modell. Ikke les `ui/vendor/`.
- Veiviseren (`ui/ai.py`) kaller `claude -p`. Kjøres du derfra: skriv bare i models/, presets/, tests/.
- Malene `plate_stand`, `wall_hanger`, `slot_holder` er gode mønstre for nye modeller.
- Endre mål i `presets/*.toml`. Ikke endre standardverdiene i modellene for én bestemt jobb.
