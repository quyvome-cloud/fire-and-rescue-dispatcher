@echo off
cd /d "%~dp0"
python -c "import ziglang, openpyxl" 2>nul || python -m pip install ziglang openpyxl
python "%~dp02-scripts\build_map.py"
pause
