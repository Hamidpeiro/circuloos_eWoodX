
@echo off

title eWoodX Web Application

setlocal

REM ==========================================================
REM eWoodX configuration
REM ==========================================================

set "CONDA_ROOT=%USERPROFILE%\anaconda3"
set "CONDA_ENV=circuloos-ewoodx"

set "PROJECT_ROOT=F:\07. IAAC_Internship & Works_2025-2026\16. eWoodX\circuloos_eWoodX"

REM ==========================================================
REM Initialize Conda
REM ==========================================================

if not exist "%CONDA_ROOT%\condabin\conda.bat" (
    echo [eWoodX] Conda installation not found.
    pause
    exit /b 1
)

call "%CONDA_ROOT%\condabin\conda.bat" activate "%CONDA_ENV%"

if errorlevel 1 (
    echo [eWoodX] Failed to activate Conda environment.
    pause
    exit /b 1
)

REM ==========================================================
REM Set working directory
REM ==========================================================

cd /d "%PROJECT_ROOT%"

if errorlevel 1 (
    echo [eWoodX] Repository directory not found.
    pause
    exit /b 1
)

REM ==========================================================
REM Launch eWoodX
REM ==========================================================

echo.
echo Starting eWoodX Web Application...
echo.

python -m projects.ewoodx.entrypoints.design_entrypoint_stream --close-with-browser

set "EXIT_CODE=%ERRORLEVEL%"

REM ==========================================================
REM Application shutdown
REM ==========================================================

if not "%EXIT_CODE%"=="0" (
    echo.
    echo [eWoodX] Application exited with code %EXIT_CODE%.
    pause
)

endlocal & exit /b %EXIT_CODE%