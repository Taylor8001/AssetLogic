# AssetLogic on Windows

Use this guide to install AssetLogic once, run it locally and rehearse the IT and Finance handoff without changing your usual records. For details on each screen, see the [user guide](../README.md).

## First installation

**Online preparation.** Have a writable project folder, Windows PowerShell, a browser and Python with `venv`, `pip` and `sqlite3`. The Windows checks used Python 3.14.7, SQLite 3.50.4 and [Streamlit 1.68.0](../requirements.txt). Python supplies SQLite. You can use PowerShell without VS Code or Git.

### Get the project

If you already have the build, use its project folder. Otherwise, download the project ZIP from the link supplied for your build. Choose **Extract All** and open the extracted folder. Go one level deeper if necessary until you see these files together.

- `app.py`, `requirements.txt` and `Launch AssetLogic.bat`
- `views`, `sample_data` and `tests` folders

Open PowerShell in that folder. One way is to enter `powershell` in the File Explorer address bar and press **Enter**. In VS Code, open the same folder and use **Terminal → New Terminal** with PowerShell.

**Public download check for submission.** Open the submitted link in a signed-out browser, download the ZIP, extract it to a new folder and repeat the installation and launch below. This check is pending. The public link distributes the project files. The localhost address only opens the running app on your computer.

### Create the environment and install packages

Check which Python PowerShell will use.

```powershell
python --version
```

If it reports Python 3.14, run the following commands from the project folder. If a working `.venv` already exists there, skip the first line.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If `python` is unavailable or selects another installation, try `py -0p`. If it lists Python 3.14, use `py -3.14 -m venv .venv` for the environment step. You can also use the full path to the installed Python executable in PowerShell. If Python is missing, install it before continuing.

The commands below use the environment's Python directly. You do not need to activate it or change your PowerShell execution policy.

## Check the installation

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -c "import sys, streamlit, sqlite3; print('Python', sys.version.split()[0], 'Streamlit', streamlit.__version__, 'SQLite', sqlite3.sqlite_version)"
```

Look for `No broken requirements found.` and the three version numbers. Resolve package errors before disconnecting. Keep the extracted files, the environment and these instructions on the computer.

## Launch AssetLogic on one computer

**After installation, you can work offline.** For a separate practice run, [choose a temporary database](#rehearse-on-one-computer) before launching. For ordinary use, run this command in the project folder.

```powershell
& '.\Launch AssetLogic.bat'
```

1. Keep the launcher window open. Check the database path it prints.
2. Use the browser tab for the printed address, usually [http://127.0.0.1:8501](http://127.0.0.1:8501). If no tab opens, paste the exact printed URL into your browser.
3. Use **Demo role** in the same tab to switch between **IT** and **Finance**. **Refresh** reads saved changes from the same database. Anyone using the app can switch roles.
4. Save your work, then press **Ctrl+C** in the launcher window. If prompted to terminate the batch job, enter **Y**. Closing only the browser tab leaves the server running.

For a manual start that leaves opening the browser to you, use this command in place of the launcher.

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --browser.gatherUsageStats false --server.headless true
```

### Where your data lives

The default database is `data\assetlogic.sqlite3` under the project folder. The first launch with a new database loads [fictional North Bend Printing records](../README.md#fictional-demo-history). Reopening that file preserves saved edits and history. A separate extracted folder has its own default database.

For a full copy use **IT → Backup & restore → Download backup**. Backups contain unencrypted records. **Restore backup replaces the destination data.** Review the [restore and recovery steps](../README.md#backup-and-restore) first. The [equipment and Finance CSVs](../README.md#csv-files) contain selected records or reports.

## Rehearse on one computer

Keep this checklist open locally before going offline. Start in a **new PowerShell window** in the project folder. Use a temporary file for fictional data. Run this block **once**.

```powershell
$env:ASSETLOGIC_DB_PATH = Join-Path $env:TEMP ("assetlogic-" + [guid]::NewGuid() + ".sqlite3")
$env:ASSETLOGIC_DB_PATH
& '.\Launch AssetLogic.bat'
```

Check the printed file path against the one the launcher reports. Keep this terminal for the restart. The override applies to programs started from this window. Launching from File Explorer would bypass it.

| Step | Action and check |
| --- | --- |
| 1. Check the starting data | In **IT → Priority queue**, look for five records, one at each priority. Open **Annual plan** and choose **2027**. The fresh plan is `PLAN-2027`, revision 1, with a prior cap. Leave the router and laptop as the only plan items. |
| 2. Submit | Choose **Submit 2027 plan**. Switch **Demo role** to **Finance** and **Refresh**. Check **2027**, **Latest** and **Revision 1 · Submitted**. The cap form appears for a pending submission. |
| 3. Return the cap | Enter `2500` and a recognizable reason such as `Router first`. Choose **Return cap**. Look for **Revision 2 · Returned**. |
| 4. Check IT's view | Switch to **IT → Annual plan**, check **2027** and **Refresh**. Verify the same cap and reason, $2,000 planned, $3,200 with contingencies, $500 remaining and a $700 upper gap. |
| 5. Defer the laptop | Turn on **Revise selections**, choose **Defer** for **LAP-001 · L1**, keep **2028** and choose **Save changes**. Both 2027 totals are now $2,000, leaving $500 and zero gaps. Look for a single $1,200 laptop in 2028. |
| 6. Compare reports | Switch to **Finance** and **Refresh**. Under **View history**, choose **Latest** and **Revision 2 · Returned** separately. Use **Download plan CSV** for each. Only the returned version retains the 2027 laptop contingency. Both show Finance revision 2. |

**Restart check.** Stop the server with **Ctrl+C** and confirm if prompted. In the same PowerShell window run only the following command.

```powershell
& '.\Launch AssetLogic.bat'
```

Verify the same database path, five queue records, the revised IT plan, Finance reason and both saved schedules. Only a new Finance return advances the revision. Record any discrepancy. This checklist describes expected results for a full offline rehearsal.

After stopping the server, close that temporary PowerShell window to end the override. Starting from a new window uses the default path unless you have separately configured one. The temporary file may remain in the Windows temporary folder.

## Run the tests

Use a separate PowerShell window in the same project folder. After installation the suite uses the local environment and temporary SQLite files.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Look for `OK` at the end. See the [test record](context/PROGRESS.md#results-and-evidence) for coverage and the distinction between automation and human checks.

## Quick troubleshooting

| Symptom | What to check |
| --- | --- |
| Missing `app.py` or `requirements.txt` | Extract the entire ZIP. Open PowerShell in the folder containing both files. |
| Missing `.venv\Scripts\python.exe` or Streamlit | Check the project folder and complete [installation](#create-the-environment-and-install-packages) there. |
| Address unavailable | Check that the terminal is still running. Use the URL it printed. To select another local port, set `$env:STREAMLIT_SERVER_PORT = '8507'` before launching in that same window. |
| Finance has no cap form | Submit the saved plan from IT first. In Finance, select the pending year and **Latest**, then **Refresh**. Drafts are visible only in IT. |
| Saved changes seem missing | Check the launcher’s database path, **Plan year** and **View history → Latest**. Choose **Refresh**. Keep the existing database while investigating. |
