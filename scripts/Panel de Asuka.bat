@echo off
title Panel de Asuka
echo.
echo   Conectando con el portatil de Athena...
start "Tunel Asuka (no cierres esta ventana mientras uses el panel)" /min ssh -N -o ServerAliveInterval=30 -o ExitOnForwardFailure=yes -L 8765:127.0.0.1:8765 druigar@192.168.1.156
timeout /t 3 >nul
start "" http://127.0.0.1:8765/nexus
