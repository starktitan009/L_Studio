@echo off
echo === Python ===
py -3 --version
echo.
echo === Ollama ===
ollama --version
echo.
echo === Installed models ===
ollama list
echo.
pause
