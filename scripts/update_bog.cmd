@echo off
rem Double-click: download the Bank of Greece monthly balance of payments file and, if it
rem changed, push it to GitHub (main) so the scheduled workflow rebuilds the data.
rem It does not touch the branch or files you are working on: the commit is made in a
rem temporary worktree of origin/main.
setlocal
set "URL=https://www.bankofgreece.gr/RelatedDocuments/BPM6_Basic_data_of_Balance_of_Payments-Monthly_data.xlsx"
if exist "%~dp0code\greece-nowcast\.git" (set "REPO=%~dp0code\greece-nowcast") else (set "REPO=%~dp0..")
set "REL=data\manual\bog_bop_monthly.xlsx"
set "NEW=%TEMP%\bog_bop_monthly.xlsx"
set "WT=%TEMP%\greece-nowcast-bog"

echo Downloading the Bank of Greece balance of payments file...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Invoke-WebRequest -UseBasicParsing -UserAgent 'Mozilla/5.0' -Uri '%URL%' -OutFile '%NEW%'"
if errorlevel 1 goto :failed

cd /d "%REPO%"
git fetch -q origin main || goto :failed
if exist "%WT%" git worktree remove --force "%WT%" >nul 2>&1
git worktree add -q --detach "%WT%" origin/main || goto :failed
fc /b "%NEW%" "%WT%\%REL%" >nul 2>&1
if not errorlevel 1 (
    echo.
    echo No change: GitHub already has the latest Bank of Greece file.
    goto :cleanup
)
copy /y "%NEW%" "%WT%\%REL%" >nul
copy /y "%NEW%" "%REPO%\%REL%" >nul
git -C "%WT%" add "%REL%"
git -C "%WT%" commit -q -m "Bank of Greece monthly balance of payments (downloaded on PC)" || goto :failed
git -C "%WT%" push -q origin HEAD:main || goto :failed
echo.
echo Done: new Bank of Greece file pushed to GitHub. The data update will pick it up.

:cleanup
git worktree remove --force "%WT%" >nul 2>&1
del "%NEW%" >nul 2>&1
echo.
pause
exit /b 0

:failed
echo.
echo Something went wrong (see the messages above). Nothing was changed on GitHub.
git worktree remove --force "%WT%" >nul 2>&1
pause
exit /b 1
