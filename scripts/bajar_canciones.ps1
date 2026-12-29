# Trae al PC todas las canciones de Asuka que genera Athena (29/12/2026).
# Carpeta: Escritorio\Asuka\Canciones, una subcarpeta por estilo; cada canción en MP3 con su portada, etiquetas y letra,
# y la letra también en un .txt. Solo baja lo nuevo. La lanza la tarea programada «Athena canciones».
$ErrorActionPreference = "Stop"
$H = "druigar@192.168.1.156"
$Dest = Join-Path ([Environment]::GetFolderPath("Desktop")) "Asuka\Canciones"
$Log = Join-Path $PSScriptRoot "bajar_canciones.log"
$Tmp = Join-Path $env:TEMP "athena_canciones"
function Apunta($t) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm') $t" | Out-File -Append -Encoding utf8 $Log }
try {
    New-Item -ItemType Directory -Force $Dest, $Tmp | Out-Null
    $r = ssh -o ConnectTimeout=15 -o BatchMode=yes $H "python3 ~/jarvis/core-orchestrator/canciones_pc.py exportar" 2>&1
    Apunta "portatil: $r"
    $lista = Join-Path $Tmp "tengo.txt"
    $lineas = Get-ChildItem -Recurse -File $Dest | ForEach-Object {
        $_.FullName.Substring($Dest.Length + 1).Replace("\", "/") + "`t" + $_.Length }
    [IO.File]::WriteAllLines($lista, [string[]]@($lineas), (New-Object Text.UTF8Encoding($false)))
    scp -q -o BatchMode=yes $lista "${H}:/tmp/canciones_tengo.txt"
    $r = ssh -o BatchMode=yes $H "python3 ~/jarvis/core-orchestrator/canciones_pc.py paquete /tmp/canciones_tengo.txt" 2>&1
    Apunta "paquete: $r"
    if ("$r" -match "faltan: 0") { Apunta "nada nuevo"; exit 0 }
    $zip = Join-Path $Tmp "canciones_nuevas.zip"
    Remove-Item $zip -ErrorAction SilentlyContinue
    scp -q -o BatchMode=yes "${H}:/tmp/canciones_nuevas.zip" $zip
    Expand-Archive -Path $zip -DestinationPath $Dest -Force
    Remove-Item $zip
    $n = (Get-ChildItem -Recurse -File -Filter *.mp3 $Dest).Count
    Apunta "bajadas; ahora hay $n canciones en $Dest"
} catch {
    Apunta "FALLO: $($_.Exception.Message)"
    exit 1
}
