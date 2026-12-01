@echo off
rem Dobbeltklikk for å starte CAD-verkstedet i nettleseren.
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUNBUFFERED=1
set PYTHONUTF8=1
where uv >nul 2>nul || (
  echo uv er ikke installert. Installer det fra https://docs.astral.sh/uv/getting-started/installation/
  echo og dobbeltklikk denne filen igjen.
  pause
  exit /b 1
)
echo Steg 1/3: Sjekker Python-pakker (forste gang lastes CadQuery ned, ca. 200 MB) ...
uv sync
if errorlevel 1 (
  echo.
  echo Klarte ikke a installere pakkene. Se feilmeldingen over.
  pause
  exit /b 1
)
uv run --no-sync python ui/server.py
echo.
echo CAD-verkstedet stoppet.
pause
