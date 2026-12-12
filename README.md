# Marketplace Listing Manager (Listora)

Marketplace Listing Manager is a Windows desktop application for organising
Marketplace listing data locally. The CustomTkinter frontend is connected to
a local SQLite backend (SQLAlchemy); all data stays on your computer in a
per-user data directory.

The app helps you prepare and track listings — it does **not** post to
Facebook, automate a browser, or store Facebook passwords or sessions. The
publishing queue is a manual checklist: you post each listing yourself, then
mark it done.

> **Legacy automation warning:** `main.py` is the old Selenium script. Running it can delete and recreate Marketplace listings and post to groups. The desktop app does not invoke it. Do not run `main.py` unless you understand and explicitly intend those live actions.

## Table of Contents
- [Technologies used](#technologies-used)
- [Functionalities](#functionalities)
- [Installation](#installation)
- [How to Use](#how-to-use)
- [Data storage](#data-storage)

## Technologies Used
- Python
- CustomTkinter (desktop UI)
- SQLite + SQLAlchemy 2.0 (local backend)
- Selenium (legacy `main.py` only — not used by the desktop app)

## Functionalities
- **Dashboard** — live counts of products, vehicles, groups, and pending
  checklist items, recent activity, and renewals due.
- **Products** — add, edit, delete, search, and filter items and vehicles
  (status: draft / ready / published / archived), with group tagging.
  Published listings show their published/renewed dates and a Renew button.
- **Templates** — reusable title/description templates with placeholders
  (`{title}`, `{brand}`, `{price}`, `{year}`, `{make}`, `{model}`, …).
  Three starter templates are seeded on first run; apply one from the
  Products add/edit form or preview it against a listing on the Templates
  page.
- **Renewal tracking** — marking a Publishing Queue item done records the
  listing as published. The Dashboard's Renewals due panel lists published
  listings not renewed within the configured window (Settings → Renewal
  reminder after (days), default 7); renew them yourself on Facebook, then
  mark them renewed here.
- **Bulk Import** — import the bundled `csvs/items.csv` / `csvs/vehicles.csv`
  or your own CSV in the same format. Invalid rows are skipped and reported;
  groups in the `Groups` column are created and linked automatically.
- **Catalogue Export** — generate a Facebook Shops / Meta Commerce Manager
  feed CSV (items or vehicles) from your listings, to upload yourself via
  Commerce Manager → Catalogue → Data sources → Add items. This is Meta's
  official channel; Listora only creates the file. Meta requires a product
  link and a publicly reachable image URL per row, so set the product link
  base URL (and, if your photos are hosted online, the image base URL) on
  the Catalogue Export page first. Rows missing a price or an image URL are
  skipped and reported.
- **Image Library** — register photo files, see whether each file still
  exists, and assign images to products or vehicles. Originals are never
  copied or deleted.
- **Publishing Queue** — a manual checklist of listings to post. Add a
  product or vehicle, post it yourself on Facebook, then mark it done.
- **Publishing History** — local activity log of imports, edits, and
  checklist changes.
- **Facebook Accounts** — account *labels* only, to remind yourself which
  account a listing belongs to. No passwords or sessions are stored or
  checked.
- **Groups** — manage group names and see how many listings use each.
- **Settings** — currency symbol, renewal reminder window, and the
  data directory / database path.

Not implemented: posting or any other Facebook automation, XLSX import,
image previews/thumbnails, and a Windows installer (a packaged .exe build
is available — see below).

## Installation
1. Install Python 3.11+ and [pip](https://pip.pypa.io/en/stable/installation/).
2. Install the required Python packages from the project folder:
    ```
    py -m pip install -r requirements.txt
    ```
3. Install [Google Chrome](https://www.google.com/chrome/) only if you intend to run the legacy Selenium script. Selenium Manager will locate or download the matching ChromeDriver when the script starts; internet access may be required the first time.

## How to Use
1. Open the project folder in a terminal.
2. Launch the desktop app:
    ```
    py desktop_app.py
    ```
3. Add products/vehicles manually, or import your existing CSV files from
   **Bulk Import**. Organise photos and groups, then use the **Publishing
   Queue** as your posting checklist.

### Legacy CSV fields
The CSV files in `csvs/` are examples and import inputs. You can edit them
with programs such as Microsoft Excel or LibreOffice Calc.
CSV notes:
	- `Photos Folder` column you will have to define only the folder path for the photos like this:
	    - Windows `C:\Pictures`
	    - Linux/Mac `/Users/myuser/Pictures`
	- `Photos Names` column should only have the names of photos separated with this symbol `;` like this `Photo 1.JPG; Photo 2.png; Photo3.jpg`
	- Marketplace fields that you have to select an option like `Category`, `Condition`, `Vehicle Type`, `Fuel Type`. You have to type the exact name of the option that you want to choose.
	- `Groups` column can have multiple groups and you will have to type their exact name and separate them by this symbol `;`. Example - `Group name 1; Group name 2; Group name`

## Data storage
The SQLite database (`listora.db`) is created in a per-user data directory:
`%LOCALAPPDATA%\Listora` on Windows, `~/.listora` elsewhere. Set the
`LISTORA_DATA_DIR` environment variable to use a different location. The
exact paths are shown on the app's Settings page. Back up your data by
copying `listora.db` while the app is closed.

## Build the Windows app (.exe)

PyInstaller cannot cross-compile, so the Windows executable is built on
Windows; the same spec is verified on Linux.

1. Install Python 3.11+ from [python.org](https://www.python.org/downloads/)
   and tick **"Add python.exe to PATH"** during installation.
2. Double-click **`build_windows.bat`** in the project folder. It creates a
   build environment (`.venv-build`), installs the dependencies, and runs
   PyInstaller with `listora.spec`. (Selenium is deliberately not installed:
   the packaged app must not contain the legacy automation script.)
3. The result is **`dist\Listora\Listora.exe`**. To share the app, zip the
   whole `dist\Listora` folder — the executable needs the `_internal`
   folder next to it; it is not a single-file program.
4. Your data lives in `%LOCALAPPDATA%\Listora`, outside the app folder, so
   replacing `dist\Listora` with a newer build keeps your database.

Notes:

- The build is unsigned, so Windows SmartScreen may show an "unknown
  publisher" warning on first run (**More info → Run anyway**). Code
  signing requires a paid certificate.
- There is no custom icon yet. To add one, save a multi-size `.ico` as
  `assets\listora.ico` and set the `icon=` line in `listora.spec` (the
  exact line is marked with a comment), then rebuild.
- On Linux, `./build_linux.sh` performs the equivalent build and produces
  `dist/Listora/Listora`.
