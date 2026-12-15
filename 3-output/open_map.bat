@echo off
cd /d "%~dp0"
start "" "http://127.0.0.1:8765/pc07_map.html"
python -m http.server 8765 --bind 127.0.0.1
