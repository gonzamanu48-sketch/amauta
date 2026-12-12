# Instalador de Amauta para Windows
# Ejecutar dentro de la carpeta del proyecto:
#   powershell -ExecutionPolicy Bypass -File instalar.ps1

$ErrorActionPreference = "Stop"
function Paso($t) { Write-Host "`n=== $t ===" -ForegroundColor Cyan }
function RefrescarPath {
  $env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User")
}
function Instalar($id) {
  winget list --id $id -e --accept-source-agreements | Out-Null
  if ($LASTEXITCODE -eq 0) { Write-Host "Ya instalado: $id" }
  else { winget install --id $id -e --accept-package-agreements --accept-source-agreements }
}

Paso "1/7 Programas base (winget)"
Instalar "Python.Python.3.11"
Instalar "Git.Git"
Instalar "OpenJS.NodeJS.LTS"
Instalar "Posit.Quarto"        # incluye Pandoc
Instalar "astral-sh.uv"
Instalar "DigitalScholar.Zotero"
RefrescarPath

Paso "2/7 OpenCode"
npm install -g opencode-ai

Paso "3/7 Carpetas"
$dirs = "config","src/amauta/llm","src/amauta/agentes/prompts","src/amauta/fuentes","src/amauta/render",
        "src/amauta/privacidad","normas/apa7/secciones","normas/perfiles","plantillas/caratulas",
        "plantillas/logos","csl","proyectos","tests"
foreach ($d in $dirs) { New-Item -ItemType Directory -Force -Path $d | Out-Null }
if (-not (Test-Path "src/amauta/__init__.py")) { New-Item "src/amauta/__init__.py" | Out-Null }

Paso "4/7 Dependencias Python (uv)"
uv python install 3.11
uv sync
uv pip install "https://github.com/explosion/spacy-models/releases/download/es_core_news_sm-3.8.0/es_core_news_sm-3.8.0-py3-none-any.whl"

Paso "5/7 Estilo APA 7 (CSL + apaquarto)"
Invoke-WebRequest "https://raw.githubusercontent.com/citation-style-language/styles/master/apa.csl" -OutFile "csl/apa.csl"
quarto add wjschne/apaquarto --no-prompt

Paso "6/7 Archivo .env"
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env"; Write-Host "Creado .env -> pega tus claves y guarda." -ForegroundColor Yellow }
else { Write-Host ".env ya existe, no se toca." }

Paso "7/7 Prueba de conexión"
uv run python verificar_conexion.py

Write-Host "`nSi algo falló por PATH, cierra PowerShell, abre uno nuevo y vuelve a ejecutar el script (es seguro repetirlo)." -ForegroundColor Yellow
