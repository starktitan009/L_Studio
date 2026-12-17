@echo off
setlocal
cd /d "%~dp0\.."
where py >nul 2>nul
if errorlevel 1 ( echo Python 3.11+ is required. Install it from python.org and tick "Add to PATH". & pause & exit /b 1 )
if not exist ".venv-build" py -3 -m venv .venv-build
call ".venv-build\Scripts\activate.bat"
python -m pip install --upgrade pip
pip install -r requirements.txt pyinstaller
if errorlevel 1 ( echo Could not install the requirements. & pause & exit /b 1 )
pyinstaller --noconfirm --clean build\lawlite.spec
if errorlevel 1 ( echo PyInstaller build failed. & pause & exit /b 1 )
echo.
echo Built: dist\LawliteStudio\LawliteStudio.exe  (zip the whole LawliteStudio folder for a portable copy)
for /f %%v in ('python -c "import sys; sys.path.insert(0,'app'); import config; print(config.APP_VERSION)"') do set VER=%%v
where iscc >nul 2>nul
if errorlevel 1 ( echo Inno Setup not found - skipping the installer. Install it from jrsoftware.org to also build the Setup.exe. ) else ( iscc /DAppVersion=%VER% build\installer.iss )
pause
