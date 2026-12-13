@echo off
cd /d "%~dp0"
python -m nexora.cli migrate
if not exist nexora5.db echo No tenant yet. Run: python -m nexora.cli create-tenant --name "My Agency" --slug myagency --owner-email you@example.com
echo Starting Nexora 5 API (dev) at http://127.0.0.1:8000/health
python -m nexora.app
pause
