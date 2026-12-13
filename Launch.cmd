@echo off
setlocal
cd /d "%~dp0"
rem The game's libraries publish ready-made packages for Python 3.10 to 3.13
rem (NEWEST_PYTHON in bootstrap.py). Keep the local environment when it was
rem made with one of them; otherwise prefer one of them, with Tk, as Launch.sh
rem does: bootstrap.py makes the environment again if it cannot work.
if not exist ".venv\Scripts\python.exe" goto choose_python
".venv\Scripts\python.exe" -c "import sys; sys.exit(not (3, 10) <= sys.version_info[:2] <= (3, 13))" >nul 2>nul
if errorlevel 1 goto choose_python
".venv\Scripts\python.exe" bootstrap.py %*
goto finish

:choose_python
where py >nul 2>nul
if errorlevel 1 goto use_python
for %%c in ("import tkinter" "pass") do for %%v in (3.13 3.12 3.11 3.10) do (
    py -%%v -c %%c >nul 2>nul
    if not errorlevel 1 (
        py -%%v bootstrap.py %*
        goto finish
    )
)
rem None of them: the newest, which bootstrap.py warns about.
py -3 bootstrap.py %*
goto finish

:use_python
where python >nul 2>nul
if errorlevel 1 goto missing_python
python bootstrap.py %*
goto finish

:missing_python
echo Python 3.10 or newer is required (3.13 recommended). Download it from https://www.python.org/.
pause
exit /b 1

:finish
if errorlevel 1 (
    pause
    exit /b 1
)
exit /b 0
