@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo  Building Listora for Windows
echo ============================================
echo.

REM --- Create the build virtual environment if needed ---
if not exist ".venv-build\Scripts\python.exe" (
    echo Creating build environment in .venv-build ...
    py -3 -m venv .venv-build
    if errorlevel 1 (
        echo.
        echo ERROR: Could not create the virtual environment.
        echo Make sure Python 3.11+ is installed from https://www.python.org
        echo and that "Add python.exe to PATH" was ticked during install.
        pause
        exit /b 1
    )
)

call ".venv-build\Scripts\activate.bat"

echo Installing build dependencies ^(this can take a few minutes^) ...
python -m pip install --upgrade pip
REM Note: selenium is intentionally NOT installed - the packaged app
REM must not contain the legacy automation script.
python -m pip install customtkinter "sqlalchemy>=2.0" pyinstaller
if errorlevel 1 (
    echo.
    echo ERROR: Dependency installation failed. Check your internet
    echo connection and try again.
    pause
    exit /b 1
)

echo.
echo Building Listora.exe with PyInstaller ...
python -m PyInstaller --noconfirm --clean listora.spec
if errorlevel 1 (
    echo.
    echo ERROR: PyInstaller build failed. See the output above.
    pause
    exit /b 1
)

echo.
echo ============================================
echo  Build succeeded!
echo.
echo  App:  %~dp0dist\Listora\Listora.exe
echo.
echo  To share it, zip the whole dist\Listora folder -
echo  Listora.exe needs the _internal folder next to it.
echo  Your data is stored in %%LOCALAPPDATA%%\Listora,
echo  so replacing the app folder keeps your data.
echo ============================================
pause
endlocal
