@echo off
rem Double-click: download AADE tax statistics (AADE budget execution by tax incl. VAT, monthly
rem revenue reports, KPI workbooks) and, if anything is new, push what we read from them to
rem GitHub (main) so the scheduled workflow rebuilds the data.
rem It does not touch the branch or files you are working on: the commit is made in a
rem temporary worktree of origin/main. The files as published are kept on this PC only.
setlocal
if exist "%~dp0code\greece-nowcast\.git" (
    set "REPO=%~dp0code\greece-nowcast"
    set "CACHE=%~dp0data\raw\aade"
) else (
    set "REPO=%~dp0.."
    set "CACHE=%~dp0..\data\raw\aade\files"
)
set "WT=%TEMP%\greece-nowcast-aade"

set "PY=%REPO%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -c "import pypdf" >nul 2>&1 || "%PY%" -m pip install -q pypdf || goto :failed

cd /d "%REPO%"
git fetch -q origin main || goto :failed
if exist "%WT%" git worktree remove --force "%WT%" >nul 2>&1
git worktree add -q --detach "%WT%" origin/main || goto :failed

echo Downloading AADE statistics (the first run takes several minutes)...
"%PY%" -I "%WT%\scripts\fetch_aade.py" --repo "%WT%" --cache "%CACHE%"
if errorlevel 1 goto :failed

git -C "%WT%" add data/raw/aade
git -C "%WT%" diff --cached --quiet
if not errorlevel 1 (
    echo.
    echo No change: GitHub already has the latest AADE files.
    goto :cleanup
)
git -C "%WT%" commit -q -m "AADE tax statistics (downloaded on PC)" || goto :failed
git -C "%WT%" push -q origin HEAD:main || goto :failed
echo.
echo Done: new AADE data pushed to GitHub. The data update will pick it up.

:cleanup
git worktree remove --force "%WT%" >nul 2>&1
echo.
pause
exit /b 0

:failed
echo.
echo Something went wrong (see the messages above). Nothing was changed on GitHub.
git worktree remove --force "%WT%" >nul 2>&1
pause
exit /b 1
