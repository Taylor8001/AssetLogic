# Setup and launch on Windows

AssetLogic runs locally on one computer. Install the dependencies before the presentation. Both presenters use the same browser, app and SQLite file. Use fictional data. **Demo role** changes the view and provides no access control.

Run commands in PowerShell from the folder containing [requirements.txt](../requirements.txt). For comparison, use a separate terminal, virtual environment, database and exports per worktree. Check that `ASSETLOGIC_DB_PATH` points to different test files. Run one copy at a time or give the second a different local port.

## First installation

1. Run `py -0p` in PowerShell to list Python installations. If the launcher is unavailable or lists no versions, run `python --version`. The team suggests Python 3.12. If you only have another version, you can install 3.12 alongside it to follow these steps. For the VS Code workflow, install VS Code and Microsoft's Python extension. The initial package installation requires internet access.
2. If you already have the project, use that folder. Otherwise, clone the repository using **Source Control → Clone Repository**, or download the project ZIP from GitHub and extract it.
3. In VS Code, choose **File → Open Folder** and select the folder containing `requirements.txt`. If you downloaded a ZIP, check that you opened the inner project folder.
4. Press **Ctrl+Shift+P**, run **Python: Create Environment**, choose **Venv**, and select Python 3.12. Choose `requirements.txt` when prompted to install dependencies. Use the default environment name, `.venv`.
5. Run **Python: Select Interpreter** from the Command Palette and select the project's `.venv`. Open **Terminal → New Terminal** and use PowerShell.

If you already have a working `.venv` in this folder, keep it. Each host creates its own environment. Keep `.venv/` in `.gitignore`.

### Alternative setup from PowerShell

If you prefer the terminal or the VS Code environment wizard is unavailable, open PowerShell in the project folder. Run the first command only when creating a new environment. If the wizard created `.venv` but skipped package installation, run just the second command.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If `py` cannot find Python 3.12 but `python --version` shows 3.12, use `python -m venv .venv` for the first command.

## Check the installation

Run these commands in the project folder after setup or when troubleshooting.

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -c "import streamlit, sqlite3; print('Streamlit', streamlit.__version__, 'SQLite', sqlite3.sqlite_version)"
```

Expect no broken requirements and a version number for each component. This project currently specifies Streamlit 1.68.0. Python supplies the `sqlite3` module. An optional browser check is `.\.venv\Scripts\python.exe -m streamlit hello`. Press **Ctrl+C** to stop the demo.

## Launch AssetLogic on one computer

After installation, double-click **Launch AssetLogic.bat** beside `app.py`. The launcher uses the project's `.venv`, binds to this computer only and disables usage reporting. It opens the app in your default browser. If the browser stays closed, open the URL printed in the launcher window, usually [http://127.0.0.1:8501](http://127.0.0.1:8501).

Keep the window open while you work. To stop the app, press **Ctrl+C** there and confirm if Windows asks. Closing the browser tab alone leaves the server running. Relaunch to reopen the same data. The default file is `data/assetlogic.sqlite3`. If dependencies change, repeat the installation step before going offline.

For a manual start without opening a browser automatically, run this command in PowerShell from the project folder and open the URL it prints.

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --browser.gatherUsageStats false --server.headless true
```

## Rehearse on one computer

For a fresh rehearsal, open a new PowerShell terminal in the project folder. Run these lines **once before launching** to use an unused temporary database and print its path.

```powershell
$env:ASSETLOGIC_DB_PATH = Join-Path $env:TEMP ("assetlogic-" + [guid]::NewGuid() + ".sqlite3")
$env:ASSETLOGIC_DB_PATH
```

1. Run `& '.\Launch AssetLogic.bat'` **in that same PowerShell window**. Check that the launcher shows the temporary database path. Double-clicking from File Explorer will miss this terminal's override. For the offline check, keep these instructions available on the computer.
2. From **IT → Annual plan**, choose **2027** and submit. Switch **Demo role** to **Finance** and refresh. Confirm **Revision 1 · Submitted**. Return `2500` with a recognizable reason. The screen should now show **Revision 2 · Returned**.
3. Switch back to **IT**. **Annual plan** should reopen on **2027**. Refresh and check the $500 balance and $700 gap. Under **Revise selections**, choose **Defer** for LAP-001 / L1, retain 2028 and **Save changes**. This update keeps revision 2 and its cap.
4. Switch to **Finance** again. Refresh and use **View history** to compare **Latest** and **Revision 2 · Returned**. Choose **Download plan CSV** for each. See [prompt 19](prompts/DEVELOPMENT_PROMPTS.md#19-rehearse-on-one-computer) for the full check.
5. Close the app tab, press **Ctrl+C** in PowerShell and confirm if asked. Rerun **only** `& '.\Launch AssetLogic.bat'` in that same terminal. Check the path again and verify the saved decisions and history. Generating another filename starts a new demo. Closing the terminal ends the temporary override. The file remains until removed or cleaned up by Windows.

## Quick troubleshooting

| Symptom | What to check |
|---|---|
| Python cannot find Streamlit | Run the package installation command with the project's `.venv` Python. |
| The terminal cannot find `.venv\Scripts\python.exe` | Open the folder containing `requirements.txt` and check that `.venv` exists there. |
| Streamlit cannot find `app.py` | Open the extracted project folder containing `app.py` and `requirements.txt`. |
| Changes appear to be missing | Check `$env:ASSETLOGIC_DB_PATH` in the launch terminal and the selected year. Choose **Latest** under **View history** if available. Refresh. IT drafts appear in IT only. |
