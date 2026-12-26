@echo off
rem ============================================================
rem  tao_bao_cao_tu_dispatcher.bat - bam 1 cai ra du bao cao
rem  Tu file dispatch_incident_*.json (nut "Xuat JSON dieu dong" cua Dispatcher) tao:
rem    PC10_*.docx, Mau08_*.docx,
rem    daily_report_incident_*.xlsx / .json, short_report_incident_*.txt
rem
rem  Cach dung:
rem    - Keo file dispatch_incident_*.json tha vao file bat nay, HOAC
rem    - Bam dup: tu lay file dispatch_incident_*.json moi nhat trong
rem      %%USERPROFILE%%\Downloads, neu khong co thi trong 3-output\dispatcher_incidents\
rem
rem  Danh sach xe: 1-input\station_vehicles_full.json (neu co).
rem  Ket qua: Desktop\Bao cao ngay dd.mm.yyyy\  (giong project_v4.py)
rem ============================================================
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
    echo [LOI] Khong tim thay Python.
    goto :fail
)

rem --- 1. file JSON: keo tha, hoac file moi nhat ---
set "JSON=%~1"
if defined JSON (
    if not exist "%JSON%" (
        echo [LOI] Khong thay file: %JSON%
        goto :fail
    )
    echo [i] Dung file keo tha: %JSON%
) else (
    for /f "delims=" %%F in ('dir /b /a-d /o-d "%USERPROFILE%\Downloads\dispatch_incident_*.json" 2^>nul') do (
        if not defined JSON set "JSON=%USERPROFILE%\Downloads\%%F"
    )
    if defined JSON echo [i] File moi nhat trong Downloads: !JSON!
)
if not defined JSON (
    for /f "delims=" %%F in ('dir /b /a-d /o-d "%~dp03-output\dispatcher_incidents\dispatch_incident_*.json" 2^>nul') do (
        if not defined JSON set "JSON=%~dp03-output\dispatcher_incidents\%%F"
    )
    if defined JSON echo [i] File moi nhat trong 3-output\dispatcher_incidents: !JSON!
)
if not defined JSON (
    echo [LOI] Khong thay file dispatch_incident_*.json.
    echo       Trong Dispatcher bam "Xuat JSON dieu dong", roi bam lai file nay.
    goto :fail
)

rem --- 2. danh sach xe ---
set "VEHARG="
if exist "%~dp01-input\station_vehicles_full.json" (
    set "VEHARG=--vehicles "%~dp01-input\station_vehicles_full.json""
    echo [i] Danh sach xe: 1-input\station_vehicles_full.json
) else (
    echo [!] Khong co 1-input\station_vehicles_full.json: bao cao dung xe co trong file JSON dieu dong.
)

rem --- 3. thu muc ket qua tren Desktop: Bao cao ngay dd.mm.yyyy ---
rem Thu muc do Python tinh (tranh loi dau tieng Viet trong file .bat)
set "OUTDIR="
for /f "usebackq delims=" %%O in (`%PY% -c "import os,datetime;from pathlib import Path;h=Path.home();c=[h/'Desktop']+[Path(os.environ[k])/'Desktop' for k in ('OneDrive','OneDriveConsumer','OneDriveCommercial') if os.environ.get(k)];d=next((p for p in c if p.is_dir()), None);print(str(d/('B\u00e1o c\u00e1o ng\u00e0y '+datetime.date.today().strftime('%%d.%%m.%%Y'))) if d else '')"`) do set "OUTDIR=%%O"
if not defined OUTDIR set "OUTDIR=%~dp03-output\reports"
if not exist "!OUTDIR!" mkdir "!OUTDIR!"

echo ------------------------------------------------------------
%PY% "%~dp02-scripts\dispatcher_bridge\import_dispatch_and_report.py" --dispatch "!JSON!" !VEHARG! --out-dir "!OUTDIR!"
if errorlevel 1 (
    echo [LOI] Tao bao cao that bai.
    goto :fail
)
echo ------------------------------------------------------------
echo [OK] Bao cao nam trong: !OUTDIR!
start "" explorer "!OUTDIR!"
pause
endlocal & exit /b 0

:fail
pause
endlocal & exit /b 1
