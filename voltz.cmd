@echo off
rem Run Voltz from this checkout without installing it.
setlocal
set "PYTHONPATH=%~dp0;%PYTHONPATH%"
python -m voltz %*
