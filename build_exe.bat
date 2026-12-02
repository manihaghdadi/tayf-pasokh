@echo off
REM Build a standalone Windows executable with PyInstaller.
REM The result is dist\TayfPasokh\TayfPasokh.exe (no Python needed on the target PC).
setlocal
cd /d "%~dp0"

echo [1/4] Creating the build environment...
if not exist ".venv_build" python -m venv .venv_build
call ".venv_build\Scripts\activate.bat"

echo [2/4] Installing dependencies...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto :error

echo [3/4] Building the executable (may take a few minutes)...
pyinstaller --noconfirm --clean --windowed --name TayfPasokh --onedir --add-data "rs_analyzer/data;rs_analyzer/data" main.py
if errorlevel 1 goto :error

echo.
echo [4/4] Done.
echo Executable: %CD%\dist\TayfPasokh\TayfPasokh.exe
pause
exit /b 0

:error
echo.
echo Build failed. Read the messages above.
pause
exit /b 1
