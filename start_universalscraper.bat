@echo off
setlocal

set "APP_EXE=%~dp0dist\UniversalScraper\UniversalScraper.exe"

if not exist "%APP_EXE%" (
    echo UniversalScraper executable was not found:
    echo %APP_EXE%
    echo.
    pause
    exit /b 1
)

start "UniversalScraper" "%APP_EXE%"
endlocal
