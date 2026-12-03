@echo off
setlocal
cd /d "%~dp0" || goto failed
if exist ".venv\Scripts\python.exe" goto dependencies
where py >nul 2>nul
if errorlevel 1 (
    python -m venv .venv || goto failed
) else (
    py -3 -m venv .venv || goto failed
)
:dependencies
".venv\Scripts\python.exe" -c "import flask, openpyxl, docx, pypdf, waitress" >nul 2>nul
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto failed
)

if /i "%~1"=="--prepare" exit /b 0
".venv\Scripts\python.exe" run.py --open-browser || goto failed
exit /b 0
:failed
echo ArborSynapse kunne ikke starte. Kontroller at Python 3.10 eller nyere er installert.
if /i not "%~1"=="--prepare" pause
exit /b 1
