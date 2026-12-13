@echo off
setlocal
cd /d "%~dp0"
echo NEXORA STUDIO - PROTOTYPE 8 DEPLOYMENT PRECHECK
echo.
echo This script does not upload your code or create accounts automatically.
echo 1. Create a private GitHub repository and push this folder.
echo 2. Create four Cloudflare Pages projects using apps\public, apps\admin, apps\client and apps\staff.
echo 3. Set API_ORIGIN on each Pages project to your Render API origin.
echo 4. Create a Supabase PostgreSQL project and configure DATABASE_URL on Render.
echo 5. Set OWNER_EMAIL and OWNER_PASSWORD on Render, then run bootstrap_owner.py once.
echo 6. Deploy the API and test the health endpoint before inviting users.
echo.
echo Read HOSTING_GUIDE.md and SECURITY.md before deployment.
pause
