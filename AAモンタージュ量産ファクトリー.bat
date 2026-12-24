@echo off
cd /d "%~dp0"
where pythonw >nul 2>&1
if %errorlevel%==0 (
    start "" pythonw "%~dp0montage_pipeline\montage_factory_gui.py"
) else (
    start "" python "%~dp0montage_pipeline\montage_factory_gui.py"
)
