# Copia automÃ¡tica de Athena a GitHub (24/12/2026). La lanza cada noche la tarea programada Â«Athena a GitHubÂ».
# Trae del portÃ¡til el cÃ³digo (solo .py y la interfaz), comprueba que no haya claves y lo sube a Ercongo/jarvis.
$R = "C:\Users\ercon\Desktop\Proyectos\jarvis"
$log = "$R\scripts\subir_github.log"
function Apunta($t) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm') $t" | Out-File -Append -Encoding utf8 $log }
Set-Location $R
Apunta "inicio"
scp -q -o ConnectTimeout=20 -o BatchMode=yes "druigar@192.168.1.156:jarvis-proyecto/core-orchestrator/*.py" "$R\core-orchestrator\" 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { Apunta "el portÃ¡til no responde: lo intento maÃ±ana"; exit 0 }
scp -q -o ConnectTimeout=20 -o BatchMode=yes "druigar@192.168.1.156:jarvis-proyecto/core-orchestrator/ui/*.html" "$R\core-orchestrator\ui\" 2>&1 | Out-Null
scp -q -r -o ConnectTimeout=20 -o BatchMode=yes "druigar@192.168.1.156:jarvis-proyecto/core-orchestrator/web_asuka_plantilla" "$R\core-orchestrator\" 2>&1 | Out-Null
$cambios = git status --porcelain -uall -- core-orchestrator
if (-not $cambios) { Apunta "sin cambios"; exit 0 }
# que no se cuele ninguna clave en un repositorio pÃºblico
$patron = 'ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_\-]{30,}|xox[abp]-[A-Za-z0-9-]{10,}|EAA[A-Za-z0-9]{60,}|apify_api_[A-Za-z0-9]{10,}|gsk_[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{30,}'
$dudosos = @()
foreach ($l in $cambios) {
    $f = $l.Substring(3).Trim('"')
    if ((Test-Path $f -PathType Leaf) -and (Select-String -Path $f -Pattern $patron -Quiet)) { $dudosos += $f }
}
if ($dudosos.Count -gt 0) { Apunta ("NO subo: posible clave en " + ($dudosos -join ", ")); exit 1 }
git add -- core-orchestrator
git commit -q -m ("Copia automatica de Athena " + (Get-Date -Format 'yyyy-MM-dd'))
git push -q origin main 2>&1 | Out-Null
if ($LASTEXITCODE -eq 0) { Apunta ("subido: " + ($cambios.Count) + " archivos") } else { Apunta "fallo al subir (Â¿sin internet o sin sesiÃ³n de GitHub?)" }


