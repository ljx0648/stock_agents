@echo off
cd /d "%~dp0"
if not exist outputs mkdir outputs
echo Running Stock AI Assistant Team...
python main.py --save > outputs\run_log.txt 2>&1
echo Done. Exit code: %errorlevel%
echo Output saved to outputs\
pause
