@echo off
setlocal
set "PYTHONUTF8=1"
set "PFE_EXE=%PYFIGEDIT_PYTHON%"
if not defined PFE_EXE if exist "%~dp0.venv\Scripts\python.exe" set "PFE_EXE=%~dp0.venv\Scripts\python.exe"
if not defined PFE_EXE if defined VIRTUAL_ENV if exist "%VIRTUAL_ENV%\Scripts\python.exe" set "PFE_EXE=%VIRTUAL_ENV%\Scripts\python.exe"
if not defined PFE_EXE if defined CONDA_PREFIX if exist "%CONDA_PREFIX%\python.exe" set "PFE_EXE=%CONDA_PREFIX%\python.exe"
if not defined PFE_EXE if exist "%USERPROFILE%\anaconda3\python.exe" set "PFE_EXE=%USERPROFILE%\anaconda3\python.exe"
if not defined PFE_EXE if exist "%USERPROFILE%\miniconda3\python.exe" set "PFE_EXE=%USERPROFILE%\miniconda3\python.exe"
if not defined PFE_EXE set "PFE_EXE=python"
"%PFE_EXE%" "%~dp0run_editor.py" %*
if errorlevel 1 (
  echo.
  echo To install a local environment, run Setup.cmd or see README.md.
  if not defined PYFIGEDIT_NO_PAUSE pause
  exit /b 1
)
endlocal
