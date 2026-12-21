@echo off
setlocal
set "PYTHONUTF8=1"
set "PFE_EXE=%PYFIGEDIT_PYTHON%"
if not defined PFE_EXE if defined CONDA_PREFIX if exist "%CONDA_PREFIX%\python.exe" set "PFE_EXE=%CONDA_PREFIX%\python.exe"
if not defined PFE_EXE if exist "%USERPROFILE%\anaconda3\python.exe" set "PFE_EXE=%USERPROFILE%\anaconda3\python.exe"
if not defined PFE_EXE if exist "%USERPROFILE%\miniconda3\python.exe" set "PFE_EXE=%USERPROFILE%\miniconda3\python.exe"
if not defined PFE_EXE set "PFE_EXE=python"
echo Installing PyFigEdit in the local .venv...
"%PFE_EXE%" "%~dp0install.py"
if errorlevel 1 goto failure
echo Ready. Run PyFigEdit.cmd to launch the editor.
if not defined PYFIGEDIT_NO_PAUSE pause
exit /b 0
:failure
echo Setup did not complete. Check README.md for the manual installation.
if not defined PYFIGEDIT_NO_PAUSE pause
exit /b 1
