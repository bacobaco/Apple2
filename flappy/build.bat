@echo off
cd /d "%~dp0"
echo ========================================================
echo   Compilation et injection de Flappy Bird pour Apple II
echo ========================================================
echo.

echo [1/3] Generation des graphismes HGR (flappy_data.asm)...
python build_flappy_assets.py
if %ERRORLEVEL% NEQ 0 (
    echo [ERREUR] Echec de la generation des assets !
    exit /b %ERRORLEVEL%
)

echo [2/3] Assemblage Flappy Bird (Parallax HGR Double Buffer @ $6000)...
64tass -b flappy.asm -o flappy.bin
if %ERRORLEVEL% NEQ 0 (
    echo [ERREUR] Echec de l'assemblage de flappy.asm !
    exit /b %ERRORLEVEL%
)
echo       Binaire genere : flappy.bin

echo.
echo [3/3] Injection dans AI-ASM.DSK...
python ..\bas2dsk.py flappy.bin ..\AI-ASM.DSK "FLAPPY" 6000
if %ERRORLEVEL% NEQ 0 (
    echo [ATTENTION] Impossible d'injecter FLAPPY dans AI-ASM.DSK
)

echo.
echo Termine avec succes !
