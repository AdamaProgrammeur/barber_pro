@echo off
setlocal

REM Lancez ce fichier depuis le dossier du projet. Python 3.10+ et pip doivent etre installes.
cd /d "%~dp0"

REM Cree un raccourci sur le Bureau pour les prochains lancements.
set "BARBERPRO_BATCH=%~f0"
set "BARBERPRO_ICON=%~dp0barberpro.ico"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$desktop=[Environment]::GetFolderPath(''Desktop''); $shell=New-Object -ComObject WScript.Shell; $shortcut=$shell.CreateShortcut((Join-Path $desktop ''BarberPro.lnk'')); $shortcut.TargetPath=$env:BARBERPRO_BATCH; $shortcut.WorkingDirectory=(Split-Path $env:BARBERPRO_BATCH); $shortcut.IconLocation=$env:BARBERPRO_ICON; $shortcut.Description=''Lancer BarberPro''; $shortcut.Save()" >nul 2>nul
if exist "%USERPROFILE%\Desktop\BarberPro.lnk" echo Raccourci BarberPro cree sur le Bureau.

where py >nul 2>nul
if %errorlevel%==0 (
    set "PYTHON=py -3"
) else (
    where python >nul 2>nul
    if errorlevel 1 (
        echo Python est introuvable. Installez Python 3.10 ou plus recent depuis https://www.python.org/downloads/
        echo Cochez ^"Add Python to PATH^" pendant l'installation.
        pause
        exit /b 1
    )
    set "PYTHON=python"
)

if not exist ".venv\Scripts\python.exe" (
    echo Creation de l'environnement virtuel...
    %PYTHON% -m venv .venv
    if errorlevel 1 goto :error
)

call ".venv\Scripts\activate.bat"
if errorlevel 1 goto :error

echo Installation ou mise a jour des dependances...
python -m pip install --upgrade pip
if errorlevel 1 goto :error
python -m pip install -r requirements.txt
if errorlevel 1 goto :error

echo Application des migrations...
python manage.py migrate
if errorlevel 1 goto :error

echo.
echo BarberPro est disponible sur http://127.0.0.1:8000/
echo Pour arreter le serveur, appuyez sur Ctrl+C.
start "" http://127.0.0.1:8000/
python manage.py runserver 127.0.0.1:8000
goto :end

:error
echo.
echo Une erreur est survenue. Verifiez que Python est installe et consultez le message ci-dessus.
pause
exit /b 1

:end
endlocal
