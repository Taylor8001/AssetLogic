@echo off
setlocal EnableExtensions DisableDelayedExpansion

rem Shortcuts and terminals may start outside this folder.
pushd "%~dp0" || (
    echo Could not open the AssetLogic folder. Check the shortcut or extract the project again.
    pause
    exit /b 1
)

if not exist "app.py" (
    echo Cannot find app.py. Keep this launcher in the extracted AssetLogic folder.
    goto failed
)
if not exist ".venv\Scripts\python.exe" (
    echo Missing .venv\Scripts\python.exe. Complete the first installation in docs\setup.md.
    goto failed
)
".venv\Scripts\python.exe" -c "import sqlite3, streamlit"
if errorlevel 1 (
    echo Could not load SQLite or Streamlit. Check the installation using docs\setup.md.
    goto failed
)

echo Starting AssetLogic. Keep this window open and press Ctrl+C here to stop.
if defined ASSETLOGIC_DB_PATH (
    set ASSETLOGIC_DB_PATH
) else (
    echo Using data\assetlogic.sqlite3
)

rem Streamlit opens the browser after binding its local port.
".venv\Scripts\python.exe" -m streamlit run app.py ^
    --server.address 127.0.0.1 --server.headless false --server.showEmailPrompt false ^
    --browser.serverAddress 127.0.0.1 --browser.gatherUsageStats false
if errorlevel 1 (
    echo Streamlit stopped with an error. Check the message above and docs\setup.md.
    goto failed
)
popd
exit /b 0

:failed
popd
pause
exit /b 1
