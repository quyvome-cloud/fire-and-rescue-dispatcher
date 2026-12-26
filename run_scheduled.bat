@echo off
rem run_scheduled.bat - duoc Task Scheduler goi (xem setup_daily_task.bat).
rem Dat UNATTENDED=1 roi chay run_daily.bat nopause: khong cho bam phim, khong hoi y/n.
set "UNATTENDED=1"
cd /d "%~dp0"
call "%~dp0run_daily.bat" nopause
exit /b %ERRORLEVEL%
