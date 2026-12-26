@echo off
rem ============================================================
rem  setup_daily_task.bat - cai lich chay tu dong hang ngay (1 lan)
rem  Tao tac vu "PC07 Daily Report" trong Windows Task Scheduler,
rem  chay run.bat moi ngay o che do khong can nguoi truc (UNATTENDED=1).
rem
rem  Cach dung:
rem    setup_daily_task.bat          -> chay luc 07:15 moi ngay
rem    setup_daily_task.bat 07:15    -> chay luc gio tu chon (HH:MM, 24 gio)
rem
rem  Gio mac dinh 07:15: nam trong khung project_v4.py cho phep
rem  (ALLOWED_START_TIME 07:05 den ALLOWED_END_TIME 22:00). Truoc 07:05
rem  script se thoat ma khong chay.
rem  Go lich: remove_daily_task.bat
rem ============================================================
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "TASKNAME=PC07 Daily Report"
set "RUNTIME=%~1"
if "%RUNTIME%"=="" set "RUNTIME=07:15"

rem --- kiem tra dang HH:MM ---
echo %RUNTIME%| findstr /r /c:"^[0-2][0-9]:[0-5][0-9]$" >nul
if errorlevel 1 (
    echo [LOI] Gio khong hop le: %RUNTIME%  (can dang HH:MM, vi du 07:15)
    goto :fail
)

rem --- tac vu goi cmd de dat UNATTENDED=1 truoc khi chay run.bat ---
schtasks /Create /TN "%TASKNAME%" /SC DAILY /ST %RUNTIME% /F /TR "\"%~dp0run_scheduled.bat\""
if errorlevel 1 (
    echo [LOI] Khong tao duoc tac vu. Thu chuot phai -> Run as administrator.
    goto :fail
)
echo.
echo [OK] Da cai "%TASKNAME%": moi ngay luc %RUNTIME%, chay %~dp0run.bat
echo      Sau khi chay, lich truc duoc ghi vao dispatcher\duty_schedule.json.
echo      Xem / chay thu: schtasks /Query /TN "%TASKNAME%"   hoac   schtasks /Run /TN "%TASKNAME%"
echo      Go lich: remove_daily_task.bat
pause
endlocal & exit /b 0

:fail
pause
endlocal & exit /b 1
