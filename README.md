# Marketplace Listing Manager

Marketplace Listing Manager is being developed as a Windows desktop application for organizing Marketplace listing data.

The current desktop app is an initial dashboard that reads listing counts from the legacy CSV files. Product editing, imports, image management, account management, and publishing are not implemented yet.

> **Legacy automation warning:** `main.py` is the old Selenium script. Running it can delete and recreate Marketplace listings and post to groups. The desktop app does not invoke it. Do not run `main.py` unless you understand and explicitly intend those live actions.

## Table of Contents
- [Technologies used](#technologies-used)
- [Functionalities](#functionalities)
- [Installation](#installation)
- [How to Use](#how-to-use)

## Technologies Used
- Python
- CustomTkinter
- Selenium
- Python standard library

## Functionalities
- Read item and vehicle row counts from the existing CSV files.
- View the initial desktop navigation and dashboard.
- Other screens are placeholders while their implementation phases are pending.

## Installation
1. Install Python 3.11+ and [pip](https://pip.pypa.io/en/stable/installation/).
2. Install the required Python packages from the project folder:
    ```
    py -m pip install -r requirements.txt
    ```
3. Install [Google Chrome](https://www.google.com/chrome/) only if you intend to run the legacy Selenium script. Selenium Manager will locate or download the matching ChromeDriver when the script starts; internet access may be required the first time.

## How to Use
1. Open the project folder in a terminal.
2. Launch the desktop dashboard:
    ```
    py desktop_app.py
    ```
3. The dashboard reads `csvs/items.csv` and `csvs/vehicles.csv` to show the current row counts and unique group references.

### Legacy CSV fields
The existing CSV files remain as examples and inputs for planned import support. You can edit them with programs such as Microsoft Excel or LibreOffice Calc.
CSV notes:
	- `Photos Folder` column you will have to define only the folder path for the photos like this:
	    - Windows `C:\Pictures`
	    - Linux/Mac `/Users/myuser/Pictures`
	- `Photos Names` column should only have the names of photos separated with this symbol `;` like this `Photo 1.JPG; Photo 2.png; Photo3.jpg`
	- Marketplace fields that you have to select an option like `Category`, `Condition`, `Vehicle Type`, `Fuel Type`. You have to type the exact name of the option that you want to choose.
	- `Groups` column can have multiple groups and you will have to type their exact name and separate them by this symbol `;`. Example - `Group name 1; Group name 2; Group name`
