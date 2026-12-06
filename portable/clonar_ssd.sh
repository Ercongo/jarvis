#!/bin/bash
# Clon EXACTO (sector a sector) del SSD del portátil de Athena en el disco externo Toshiba de 2 TB, como copia de
# seguridad. Después: la tabla GPT se ajusta al tamaño del Toshiba y el espacio que sobra (~1,5 TB) queda como
# partición ext4 «Almacen».
#
#   sudo bash clonar_ssd.sh            → comprueba, pide escribir CLONAR y sigue solo en segundo plano (~4 h por USB 2)
#   cat /var/log/clonar_ssd.log        → cómo va (también ~/clon_ssd_resultado.txt al terminar)
#
# El clon lleva los MISMOS identificadores que el SSD: al terminar, desconecta el Toshiba y guárdalo. Si alguna vez
# se arranca con los dos enchufados, Ubuntu puede montar el del USB sin avisar.
set -u
ORIGEN=/dev/sda;  MODELO_ORIGEN="CT500MX500SSD1"
DESTINO=/dev/sdb; MODELO_DESTINO="TOSHIBA MQ04ABD200"
LOG=/var/log/clonar_ssd.log
USUARIO="${SUDO_USER:-druigar}"; CASA=$(getent passwd "$USUARIO" | cut -d: -f6); UID_U=$(id -u "$USUARIO")
RESULTADO="$CASA/clon_ssd_resultado.txt"

como_usuario() { sudo -u "$USUARIO" HOME="$CASA" XDG_RUNTIME_DIR=/run/user/$UID_U DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$UID_U/bus "$@"; }
modelo() { lsblk -dno MODEL "$1" | sed 's/ *$//'; }
no() { echo "✖ $*"; exit 1; }

comprobar() {
    [ "$(id -u)" = 0 ] || no "Hace falta sudo: sudo bash $0"
    [ -b "$ORIGEN" ] && [ -b "$DESTINO" ] || no "No veo $ORIGEN o $DESTINO (¿está enchufado el Toshiba?)"
    [ "$(modelo $ORIGEN)" = "$MODELO_ORIGEN" ] || no "$ORIGEN no es el SSD Crucial ($(modelo $ORIGEN)). No sigo."
    [ "$(modelo $DESTINO)" = "$MODELO_DESTINO" ] || no "$DESTINO no es el Toshiba ($(modelo $DESTINO)). No sigo."
    [ "$(lsblk -dno TRAN $DESTINO | tr -d ' ')" = usb ] || no "$DESTINO no es un disco USB. No sigo."
    case "$(findmnt -no SOURCE /)" in "$ORIGEN"*) ;; *) no "El sistema no arranca desde $ORIGEN. No sigo." ;; esac
    case "$(findmnt -no SOURCE /)" in "$DESTINO"*) no "El sistema arranca desde el Toshiba. No sigo." ;; esac
    local t_o t_d; t_o=$(blockdev --getsize64 $ORIGEN); t_d=$(blockdev --getsize64 $DESTINO)
    [ "$t_d" -gt "$t_o" ] || no "El Toshiba es más pequeño que el SSD."
    lsblk -nlo MOUNTPOINT $DESTINO | grep -q . && no "Hay algo del Toshiba montado: desmóntalo primero."
}

preparar() {
    comprobar
    echo "Origen : $ORIGEN  $(modelo $ORIGEN)  $(lsblk -dno SIZE $ORIGEN)  (el sistema en marcha)"
    echo "Destino: $DESTINO  $(modelo $DESTINO)  $(lsblk -dno SIZE $DESTINO)  ← SE BORRA ENTERO"
    lsblk -o NAME,SIZE,FSTYPE,LABEL $DESTINO
    echo
    echo "Durante el clon se paran Athena, Nexus y sus servicios (vuelven solos al terminar)."
    echo "Tiempo estimado: ~4 h por USB 2. Puedes cerrar esta ventana: sigue en segundo plano."
    read -r -p "Escribe CLONAR para borrar el Toshiba y clonar: " R
    [ "$R" = "CLONAR" ] || no "Cancelado. No se ha tocado nada."
    : > "$LOG"; chmod 644 "$LOG"
    setsid nohup bash "$0" --ejecutar >>"$LOG" 2>&1 < /dev/null &
    echo "En marcha. Progreso: cat $LOG   ·   resultado al terminar: $RESULTADO"
}

parar_athena() {
    echo "[$(date +%T)] paro Athena y servicios"
    pkill -f core-orchestrator/jarvis.py
    como_usuario systemctl --user stop omniroute searxng alexa-puente syncthing open-webui comfyui 2>/dev/null
    systemctl stop ollama 2>/dev/null
    sleep 5; sync; echo 3 > /proc/sys/vm/drop_caches
}

volver_athena() {
    echo "[$(date +%T)] vuelvo a arrancar Athena y servicios"
    systemctl start ollama 2>/dev/null
    como_usuario systemctl --user start omniroute searxng alexa-puente syncthing 2>/dev/null
    como_usuario bash -c '(setsid nohup bash ~/jarvis/reiniciar.sh >/tmp/reinicio.log 2>&1 &)'
}

ejecutar() {
    comprobar
    T0=$(date +%s)
    trap 'volver_athena' EXIT
    parar_athena
    echo "[$(date +%T)] borro las firmas viejas del Toshiba"; wipefs -a $DESTINO
    echo "[$(date +%T)] clonando $ORIGEN → $DESTINO (sector a sector)"
    if ! dd if=$ORIGEN of=$DESTINO bs=64M iflag=fullblock conv=fsync status=progress; then
        echo "✖ dd ha fallado"; echo "✖ El clon ha FALLADO (dd). Mira $LOG" > "$RESULTADO"; exit 1
    fi
    sync; blockdev --rereadpt $DESTINO 2>/dev/null; partprobe $DESTINO; sleep 3
    echo "[$(date +%T)] GPT: copia de la tabla al final del Toshiba"; sgdisk -e $DESTINO
    partprobe $DESTINO; sleep 2
    # El sistema estaba en marcha al copiar: se repasa el clon (repetir el diario y arreglar lo que quedó a medias).
    echo "[$(date +%T)] repaso del clon"
    fsck.vfat -a ${DESTINO}1; e2fsck -fy ${DESTINO}2; FSCK=$?
    echo "[$(date +%T)] partición Almacen (ext4) con el espacio libre"
    sgdisk -n 3:0:0 -t 3:8300 -c 3:Almacen $DESTINO && partprobe $DESTINO && sleep 2 && mkfs.ext4 -q -F -L Almacen ${DESTINO}3
    M=$(mktemp -d); OK="no"
    mount -o ro,noload ${DESTINO}2 "$M" 2>/dev/null && [ -f "$M/home/$USUARIO/jarvis/core-orchestrator/jarvis.py" ] && OK="sí"
    umount "$M" 2>/dev/null; rmdir "$M"
    MIN=$(( ($(date +%s) - T0) / 60 ))
    {
        echo "Clon del SSD terminado el $(date '+%d/%m/%Y a las %H:%M') en $MIN min."
        echo "Repaso del sistema de archivos del clon: código $FSCK (0 = perfecto; 1 = arreglado; ≥4 = revisar)."
        echo "Athena dentro del clon: $OK."
        lsblk -o NAME,SIZE,FSTYPE,LABEL $DESTINO
        echo "Ahora: desconecta el Toshiba y guárdalo (lleva los mismos identificadores que el SSD)."
    } | tee "$RESULTADO"
    chown "$USUARIO": "$RESULTADO"
}

case "${1:-}" in --ejecutar) ejecutar ;; *) preparar ;; esac
