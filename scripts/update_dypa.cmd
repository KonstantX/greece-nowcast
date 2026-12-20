@echo off
rem Double-click: download the DYPA monthly registered-unemployment press releases and, if
rem anything is new, push their text to GitHub (main) so the scheduled workflow rebuilds the data.
rem It does not touch the branch or files you are working on: the commit is made in a
rem temporary worktree of origin/main. The PDFs as published are kept on this PC only.
setlocal
if exist "%~dp0code\greece-nowcast\.git" (
    set "REPO=%~dp0code\greece-nowcast"
    set "CACHE=%~dp0data\raw\dypa"
) else (
    set "REPO=%~dp0.."
    set "CACHE=%~dp0..\data\raw\dypa\files"
)
set "WT=%TEMP%\greece-nowcast-dypa"

set "PY=%REPO%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -c "import pypdf" >nul 2>&1 || "%PY%" -m pip install -q pypdf || goto :failed

cd /d "%REPO%"
git fetch -q origin main || goto :failed
if exist "%WT%" git worktree remove --force "%WT%" >nul 2>&1
git worktree add -q --detach "%WT%" origin/main || goto :failed

echo Downloading DYPA releases (the first run takes a few minutes)...
"%PY%" -I "%WT%\scripts\fetch_dypa.py" --repo "%WT%" --cache "%CACHE%"
if errorlevel 1 goto :failed

git -C "%WT%" add data/raw/dypa
git -C "%WT%" diff --cached --quiet
if not errorlevel 1 (
    echo.
    echo No change: GitHub already has the latest DYPA releases.
    goto :cleanup
)
git -C "%WT%" commit -q -m "DYPA registered unemployment (downloaded on PC)" || goto :failed
git -C "%WT%" push -q origin HEAD:main || goto :failed
echo.
echo Done: new DYPA data pushed to GitHub. The data update will pick it up.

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
