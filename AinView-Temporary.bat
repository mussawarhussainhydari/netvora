@echo off
rem AinV Solution Temporary Mode: PIN lagega, kuch save nahi hoga,
rem band karne par data delete ho jayega.
if exist "%~dp0AinV-Solution.exe" (
  start "" "%~dp0AinV-Solution.exe" --temporary
) else if exist "%~dp0AinView.exe" (
  start "" "%~dp0AinView.exe" --temporary
) else (
  python "%~dp0app.py" --temporary
)
