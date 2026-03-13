@echo off
setlocal

set "APP_NAME=17zwd_scraper"
set "SCRIPT=scrape_17zwd_final.py"

REM Build a Windows GUI exe (no console).
python -m PyInstaller --onefile --windowed --name %APP_NAME% %SCRIPT%

REM Copy installed Playwright browsers if present
set "PW_PATH=%LOCALAPPDATA%\ms-playwright"
if exist "%PW_PATH%" (
  if not exist "dist\playwright-browsers" mkdir "dist\playwright-browsers"
  xcopy "%PW_PATH%\*" "dist\playwright-browsers\" /E /I /Y >nul
  echo Copied Playwright browsers to dist\playwright-browsers
) else (
  echo Playwright browsers not found at %PW_PATH%
)

echo.
echo Build finished. Check the dist\ folder for %APP_NAME%.exe
