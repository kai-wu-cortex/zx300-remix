@echo off
cd /d "%~dp0"
py -3 installer\setup_walkman_one.py --apply --interactive
if errorlevel 1 echo Installation stopped. Keep the zx300-setup folder; do not reflash blindly.
pause
