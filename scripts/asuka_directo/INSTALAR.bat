@echo off
rem Asuka en directo: instalar en el PC nuevo (con tarjeta NVIDIA). Doble clic.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File \"%~dp0instalar.ps1\"'"
