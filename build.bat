@echo off
setlocal

REM CORE Vy-agent (chosen stack).
REM EXTRA options (UI-TARS-desktop, Langfuse, CrewAI, Mem0, etc.) can be added later.

echo [1/4] Installing Python dependencies...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install pyinstaller
if errorlevel 1 (
  echo Dependency installation failed.
  exit /b 1
)

echo [2/4] Building VyAgent.exe with PyInstaller...
pyinstaller --noconfirm --clean --onefile --windowed --name VyAgent --add-data "config;config" --add-data "src;src" --add-data "logs;logs" run_vy.py
if errorlevel 1 (
  echo PyInstaller build failed.
  exit /b 1
)

echo [3/4] Ensuring config/log folders in dist...
if not exist dist\config mkdir dist\config
if not exist dist\logs mkdir dist\logs

echo [4/4] Copying runtime files...
if exist config\config.yaml copy /Y config\config.yaml dist\config\config.yaml >nul
if exist logs\task_log.log copy /Y logs\task_log.log dist\logs\task_log.log >nul
if exist logs\undo_log.json copy /Y logs\undo_log.json dist\logs\undo_log.json >nul
if exist logs\agent_memory.json copy /Y logs\agent_memory.json dist\logs\agent_memory.json >nul

echo Build complete: dist\VyAgent.exe
endlocal
