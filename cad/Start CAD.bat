@echo off
rem Dobbeltklikk for å starte CAD-verkstedet i nettleseren.
cd /d "%~dp0"
where uv >nul 2>nul || (
  echo uv er ikke installert. Installer det fra https://docs.astral.sh/uv/getting-started/installation/
  echo og dobbeltklikk denne filen igjen.
  pause
  exit /b 1
)
echo Starter CAD-verkstedet. Forste gang tar det litt tid (laster ned CadQuery).
uv run ui/server.py
pause
