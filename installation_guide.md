# Installation guide

How to install PERC Studio on Windows with PowerShell and uv. You do not need to install Python first: uv
downloads the right version (3.13) for you.

If the [Releases page](https://github.com/GreatOwls/Perc_Load_Model/releases) has a portable ZIP, that is the easier
way: extract it, run **Create Desktop Shortcut.cmd** once, and skip this guide. If the page is empty, follow the steps
below.

## What you need

- Windows 10 or 11 (64-bit).
- An internet connection for the installation. It downloads about 300 MB.
- About 2 GB of free disk space.

These are optional. You can build and edit models without them.

| Program | Needed for |
|---|---|
| DIgSILENT PowerFactory 2025 SP4, in its default folder | **Save .pfd...** |
| PSS/E 35 or 36, with a license | Black-box validation, and running the exported `.dyr` file |

## 1. Open PowerShell

Press the **Windows** key, type `PowerShell` and press **Enter**. Do not run it as administrator.

Copy the commands below into this window one block at a time, and press **Enter** after each.

## 2. Install uv

[uv](https://docs.astral.sh/uv/) installs Python and the packages the app needs.

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

This downloads and runs the official uv installer. If your organization blocks it, use WinGet instead:

```powershell
winget install --id=astral-sh.uv -e
```

**Close PowerShell and open it again**, so that it finds uv. Then check:

```powershell
uv --version
```

It should print a version number, such as `uv 0.14.0`.

## 3. Download PERC Studio

Choose one way.

**With Git** (easier to update later). If `git --version` gives an error, install Git with
`winget install --id Git.Git -e` and open PowerShell again.

```powershell
cd $HOME
git clone https://github.com/GreatOwls/Perc_Load_Model.git
cd Perc_Load_Model
```

**Without Git:**

```powershell
cd $HOME
Invoke-WebRequest https://github.com/GreatOwls/Perc_Load_Model/archive/refs/heads/main.zip -OutFile Perc_Load_Model.zip
Expand-Archive Perc_Load_Model.zip -DestinationPath .
cd Perc_Load_Model-main
```

With this way the folder is called `Perc_Load_Model-main`. Use that name wherever this guide says `Perc_Load_Model`.

## 4. Install the app

In the same window:

```powershell
uv sync
```

This downloads Python 3.13 if you do not have it, and puts all packages in a `.venv` folder inside the project. It can
take several minutes. It is finished when the `PS ...>` prompt comes back without a line that starts with `error:`.

Check the installation:

```powershell
uv run perc-studio --version
```

It should print `perc-studio` and a version number.

## 5. Start the app

```powershell
uv run perc-studio
```

Keep the PowerShell window open while you use the app.

Next time, open PowerShell and run:

```powershell
cd $HOME\Perc_Load_Model
uv run perc-studio
```

To learn the app, open its **Documentation** tab or read [Getting started](docs/user/getting_started.md).

## Update

Close the app first.

**Installed with Git:**

```powershell
cd $HOME\Perc_Load_Model
git pull
uv sync
```

**Installed without Git:** move any files you saved out of `Perc_Load_Model-main`, delete that folder and
`Perc_Load_Model.zip`, and repeat steps 3 and 4.

## Problems

| What you see | What to do |
|---|---|
| `uv` or `git` "is not recognized" | Close PowerShell and open it again. If it still happens, repeat the install step for that program. |
| `Failed to download ...` or `operation timed out` | Run `uv sync` again. Packages that are already downloaded are kept. On a slow connection, first run `$env:UV_HTTP_TIMEOUT = 300`. |
| A certificate error, usually on a company network | Run `$env:UV_SYSTEM_CERTS = "true"`, then `uv sync` again. If it still fails, ask your IT department about access to `github.com` and `pypi.org`. |
| ``No `pyproject.toml` found`` or `Failed to spawn: perc-studio` | You are in the wrong folder. Run `cd $HOME\Perc_Load_Model` first. |
| `PowerFactory 2025 SP4 was not found` | **Save .pfd...** needs PowerFactory 2025 SP4 in `C:\Program Files\DIgSILENT\PowerFactory 2025 SP4`. |
| `PowerFactory 2025 SP4 is already open` | Close PowerFactory, then export again. |

For anything else, open an [issue](https://github.com/GreatOwls/Perc_Load_Model/issues) and include the full error text.

## Uninstall

1. Move any files you want to keep out of the `Perc_Load_Model` folder, then delete the folder.
2. To remove the app's settings too, delete `%LOCALAPPDATA%\perc-studio`. Black-box validation results are saved there
   by default, so check it for results you want to keep.
3. If you no longer need uv, follow its
   [uninstall steps](https://docs.astral.sh/uv/getting-started/installation/#uninstallation).
