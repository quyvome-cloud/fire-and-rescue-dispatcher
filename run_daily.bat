@echo off
rem ============================================================
rem  run.bat - chay 2-scripts\project_v4.py, sau do tu xuat lich truc
rem  sang Dispatcher (dispatcher\duty_schedule.json canh FireRescueDispatcher.exe)
rem
rem    1-input   : DAU VAO  account.txt, weekly_schedule_YYYY.MM.DD.xlsx
rem                processed_data\ : DU LIEU DA XU LY  daily_entry_data.xlsx (tab people, phone_numbers),
rem                filling_values.xlsx
rem    2-script  : MA NGUON
rem    3-output  : DAU RA (chi ghi)  actual_duty.xlsx (thuc te truc, gom moi ngay)
rem    dispatcher: FireRescueDispatcher.exe + duty_schedule.json (tu tao)
rem    Desktop   : bao cao .docx/.xlsx (khong phai output chinh)
rem
rem  Cach dung:
rem    run.bat            chay binh thuong (cuoi cung cho bam phim)
rem    run.bat nopause    chay, khong cho bam phim (dung cho Task Scheduler)
rem    run.bat setup      cai thu vien Python (chi can lam 1 lan)
rem    Task Scheduler dat UNATTENDED=1 -> khong cho bam phim, project_v4.py khong hoi y/n.
rem
rem  DISPATCHER_DIR: thu muc chua FireRescueDispatcher.exe, noi ghi duty_schedule.json.
rem ============================================================
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "EXITCODE=0"
if not defined DISPATCHER_DIR set "DISPATCHER_DIR=%~dp03-output"

rem --- tim Python ---
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
    echo [LOI] Khong tim thay Python. Hay cai Python 3 va tick "Add Python to PATH".
    set "EXITCODE=1"
    goto :end
)

rem --- che do cai thu vien ---
if /i "%~1"=="setup" (
    echo [~] Cai thu vien tu 2-scripts\requirements.txt ...
    %PY% -m pip install -r "2-scripts\requirements.txt"
    set "EXITCODE=%ERRORLEVEL%"
    goto :end
)

rem --- kiem tra dau vao ---
if not exist "1-input\account.txt" (
    echo [LOI] Thieu 1-input\account.txt
    echo       Xem mau: 1-input\account.example.txt
    set "EXITCODE=1"
    goto :end
)
dir /b "1-input\weekly_schedule_*.xlsx" >nul 2>nul
if errorlevel 1 (
    echo [LOI] Khong co file weekly_schedule_YYYY.MM.DD.xlsx trong 1-input
    set "EXITCODE=1"
    goto :end
)

echo ------------------------------------------------------------
echo  DAU VAO : %CD%\1-input
echo  DA XU LY: %CD%\1-input\processed_data  (daily_entry_data.xlsx, filling_values.xlsx)
echo  DAU RA  : %CD%\3-output  (actual_duty.xlsx)
echo  DISPATCHER: %DISPATCHER_DIR%\duty_schedule.json
echo  BAO CAO : Desktop\Bao cao ngay dd.mm.yyyy
echo ------------------------------------------------------------

%PY% "2-scripts\project_v4.py"
set "EXITCODE=%ERRORLEVEL%"

rem --- xuat lich truc cho Dispatcher (ghi tam + thay the, khong bao gio ghi do file) ---
echo.
echo [~] Xuat lich truc sang Dispatcher ...
if not exist "%DISPATCHER_DIR%" mkdir "%DISPATCHER_DIR%"
%PY% "2-scripts\dispatcher_bridge\export_schedule_to_dispatcher.py" --out-sidecar "%DISPATCHER_DIR%\duty_schedule.json"
if errorlevel 1 (
    echo [!] Khong xuat duoc duty_schedule.json. Dispatcher van dung lich cu / lich mac dinh.
) else (
    echo [OK] Dispatcher se tu nap %DISPATCHER_DIR%\duty_schedule.json khi mo.
)

echo.
echo [i] Ket thuc (ma thoat %EXITCODE%). Du lieu: 1-input\processed_data ; dau ra: 3-output ; bao cao: Desktop
:end
rem Chi cho bam phim khi chay tay: bo qua neu UNATTENDED=1 hoac tham so nopause.
if "%UNATTENDED%"=="1" goto :done
if /i "%~1"=="nopause" goto :done
pause
:done
endlocal & exit /b %EXITCODE%
