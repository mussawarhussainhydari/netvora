@echo off
rem AinView Temporary Mode: PIN lagega, kuch save nahi hoga,
rem band karne par data delete ho jayega.
if exist "%~dp0AinView.exe" (
  start "" "%~dp0AinView.exe" --temporary
) else (
  python "%~dp0app.py" --temporary
)
