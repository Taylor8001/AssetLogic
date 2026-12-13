# Setup and launch on Windows

AssetLogic uses Python, Streamlit and SQLite. One computer runs the app and stores its data. Anyone joining that running instance from a second computer only needs a browser and the host's URL.

Run all commands from the project root, the folder containing [requirements.txt](../requirements.txt). You can set up and verify the environment now. Skip the launch and two-computer steps until `app.py` exists.

## Working with two builds

Use separate project folders for Codex and Claude. Give each its own `.venv/`, SQLite database in `data/` and exports in `output/`. Switching branches in the same folder can leave those local files in place.

When running both builds on one computer, use port 8501 for one and append `--server.port 8502` to the other build's single-computer launch command. For the IT and Finance demo, both browsers use the same build and port.

## First time on a new host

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

Open the project folder and a PowerShell terminal. Run this command each time you want to start the app.

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

This command uses the virtual environment directly, so manual activation is optional. Open the local URL printed in the terminal, usually [http://localhost:8501](http://localhost:8501). Keep the terminal open while using the app. Press **Ctrl+C** in that terminal to stop the server.

If you prefer to activate the environment for the current PowerShell session, run `.\.venv\Scripts\Activate.ps1` and then `python -m streamlit run app.py`. Use `deactivate` when finished. If school policy blocks activation scripts, use the direct command above.

## Demonstrate IT and Finance on two computers

1. Choose one host on a trusted network that allows the computers to reach each other. Use fictional demo data. The role selector demonstrates the workflow and provides no access control.
2. On the host, use the following launch command in place of the single-computer command.

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

3. Open the host's **Network URL** on the second computer. For example, if the host's network address is `192.168.1.25`, open `http://192.168.1.25:8501`. Use the actual host address. On the second computer, `localhost` points to that second computer.
4. Open IT on one computer and Finance on the other. Submit a plan, return a spending limit and refresh the IT view to verify that both users see the same saved plan.

Rehearse on the presentation network. If the network blocks connections between devices, use two separate browser sessions on the host, such as a regular window and a private window. Both can open the same local URL. This fallback demonstrates the workflow on one machine.

## After pulling updates

Use **Source Control → … → Pull** in VS Code. If `requirements.txt` changed, rerun the package installation command and restart the app. Keep the existing virtual environment for routine launches.

## Quick troubleshooting

| Symptom | What to check |
|---|---|
| Python cannot find Streamlit | Run the package installation command with the project's `.venv` Python. |
| The terminal cannot find `.venv\Scripts\python.exe` | Open the folder containing `requirements.txt` and check that `.venv` exists there. |
| Streamlit cannot find `app.py` | Check the project folder and branch. The setup files alone contain no application code. |
| The second computer shows different data | Confirm both browsers are connected to the same running host. Each separately launched copy uses its own database. |
