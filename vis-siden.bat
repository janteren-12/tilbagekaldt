@echo off
rem Viser Tilbagekaldt.nu paa din egen computer. Luk vinduet for at stoppe.
cd /d "%~dp0"
start "" http://localhost:8000/
python -m http.server 8000 --bind 127.0.0.1 -d site
