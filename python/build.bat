@echo off
cd /d "%~dp0"
echo ========================================================
echo   Compilation de Python //e (6502 ASM) pour Apple //e
echo ========================================================
echo.

echo [1/2] Assemblage 6502 avec 64tass...
64tass -b --long-branch -l python.lst -L labels.txt -o python.bin python.asm
if %ERRORLEVEL% NEQ 0 (
    echo [ERREUR] Echec de l'assemblage !
    exit /b %ERRORLEVEL%
)
echo       Binaire genere : python.bin

echo.
echo [2/2] Generation de la disquette bootable PYTHON.DSK...
python build_disk.py
if %ERRORLEVEL% NEQ 0 (
    echo [ERREUR] Echec de creation de PYTHON.DSK !
    exit /b %ERRORLEVEL%
)

echo.
echo Termine avec succes !
