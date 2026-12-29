@echo off
setlocal
set ROOT_DIR=%~dp0
set CLI=%ROOT_DIR%tools\tailwindcss.exe

if not exist "%CLI%" (
  echo Tailwind standalone CLI not found at %CLI%.
  echo Download tailwindcss-windows-x64.exe v3.4.17 from https://github.com/tailwindlabs/tailwindcss/releases/tag/v3.4.17
  exit /b 1
)

cd /d "%ROOT_DIR%backend"
"%CLI%" -c tailwind.config.js -i static/src/site.css -o static/css/site.css --minify
echo Built backend\static\css\site.css
