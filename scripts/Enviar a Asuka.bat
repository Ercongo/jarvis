@echo off
chcp 65001 >nul
title Enviar a Asuka
if "%~1"=="" (
  echo.
  echo   Arrastra encima de este icono el video o la foto que quieras que suba Asuka.
  echo.
  pause
  exit /b
)
echo.
echo   Redes: instagram, facebook, tiktok, youtube, x, twitch, pinterest, todas
echo   Si es una partida pon xbox y el juego. Puedes anadir de que va.
echo   Ejemplos:  todas    instagram y tiktok    xbox fortnite todas    instagram, Leia en la playa
echo.
set "REDES="
set /p "REDES=  A que redes lo subo? > "
if not defined REDES set "REDES=todas"
ssh -o ConnectTimeout=10 druigar@192.168.1.156 "mkdir -p ~/jarvis/nexus/buzon" || goto fallo
for %%F in (%*) do (
  echo.
  echo   Enviando %%~nxF ...
  scp "%%~fF" "druigar@192.168.1.156:/home/druigar/jarvis/nexus/buzon/" || goto fallo
  > "%TEMP%\%%~nxF.txt" echo %REDES%
  scp "%TEMP%\%%~nxF.txt" "druigar@192.168.1.156:/home/druigar/jarvis/nexus/buzon/" || goto fallo
  del "%TEMP%\%%~nxF.txt"
)
echo.
echo   Listo. Asuka lo prepara y lo publica; te avisa por Telegram con los enlaces.
timeout /t 8 >nul
exit /b
:fallo
echo.
echo   No he podido llegar al portatil de Athena. Mira que este encendido y en el wifi de casa.
pause
