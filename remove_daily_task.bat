@echo off
rem remove_daily_task.bat - go tac vu chay tu dong hang ngay "PC07 Daily Report".
rem Cai lai: setup_daily_task.bat [HH:MM]
chcp 65001 >nul
setlocal
set "TASKNAME=PC07 Daily Report"
schtasks /Query /TN "%TASKNAME%" >nul 2>nul
if errorlevel 1 (
    echo [i] Khong co tac vu "%TASKNAME%". Khong can go.
    pause
    endlocal & exit /b 0
)
schtasks /Delete /TN "%TASKNAME%" /F
if errorlevel 1 (
    echo [LOI] Khong go duoc tac vu.
    pause
    endlocal & exit /b 1
)
echo [OK] Da go tac vu "%TASKNAME%". run.bat van chay tay duoc binh thuong.
pause
endlocal & exit /b 0
