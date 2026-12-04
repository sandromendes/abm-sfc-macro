<#
.SYNOPSIS
    Orquestra a execucao reproduzivel das etapas do pipeline ABM-SFC no Windows (PowerShell).
.EXAMPLE
    .\scripts\run_simulation.ps1 -Stage t0 -Seed 42
    .\scripts\run_simulation.ps1 -Stage impact -BaseSeed 20261201
    .\scripts\run_simulation.ps1 -Stage montecarlo -NSeeds 30 -BaseSeed 20261201
    .\scripts\run_simulation.ps1 -Stage all -SkipTests
#>

[CmdletBinding()]
param (
    [ValidateSet("all", "tests", "t0", "impact", "montecarlo", "tables")]
    [string]$Stage = "all",

    [string]$ConfigPath = "configs\base\default_scenario.json",
    [string]$CatalogPath = "configs\experiments\scenarios_catalog.json",

    [int]$Seed = 42,
    [int]$Households = 500,
    [int]$Firms = 60,
    [int]$Horizon = 24,

    [string]$T0Name = "baseline_t0",
    [string]$ShockType = "minimum_wage_adjustment",
    [double]$ShockMagnitude = 0.05,

    [int]$NSeeds = 30,
    [int]$BaseSeed = 20261201,
    [int]$Workers = 8,

    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"

# Resolve a raiz do repositorio a partir de scripts\run_simulation.ps1
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$ResolvedConfig = Join-Path $RepoRoot $ConfigPath
$ResolvedCatalog = Join-Path $RepoRoot $CatalogPath
$T0Dir = Join-Path $RepoRoot "data\t0\$T0Name"
$ImpactDir = Join-Path $RepoRoot "data\results\exp_impact_mw"
$McDir = Join-Path $RepoRoot "data\results\exp_mc_$($NSeeds)seeds"
$TablesScript = Join-Path $RepoRoot "scripts\compile_paper_tables.py"
$OutputTex = Join-Path $RepoRoot "paper\tables\tab_results_matrix.tex"

function Write-Step([string]$Message) {
    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Write-Host "[$ts] $Message" -ForegroundColor Cyan
}

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)][scriptblock]$Command,
        [string]$Context = "Comando externo"
    )
    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "$Context falhou com codigo de saida $LASTEXITCODE."
    }
}

function Assert-PythonEnvironment {
    Write-Step "Verificando interpretador Python e modulos principais do monorepo..."
    $checkCode = @'
import importlib
for mod in ["contracts", "io_utils", "sfc_core", "economic_scenario", "scenario_generator", "economic_engine"]:
    importlib.import_module(mod)
print("OK: modulos principais importados com sucesso.")
'@
    Invoke-Checked -Context "Verificacao de ambiente Python" -Command {
        $checkCode | python -
    }
}

function Run-Tests {
    if ($SkipTests) {
        Write-Step "Pulando testes automatizados (-SkipTests)."
        return
    }
    Write-Step "Etapa 1: Executando suite de testes (pytest -v)..."
    Invoke-Checked -Context "pytest" -Command {
        pytest -v
    }
}

function Run-T0 {
    if (-not (Test-Path $ResolvedConfig)) {
        throw "Arquivo de configuracao t0 nao encontrado em '$ResolvedConfig'."
    }
    Write-Step "Etapa 2: Gerando estado inicial t0 (config=$ConfigPath, seed_t0=$Seed, out_dir=$T0Dir)..."
    New-Item -ItemType Directory -Force -Path $T0Dir | Out-Null

    Invoke-Checked -Context "scenario_generator.cli" -Command {
        python -m scenario_generator.cli `
            --config $ResolvedConfig `
            --out-dir $T0Dir `
            --seed-t0 $Seed
    }
}

function Run-Sweep {
    param(
        [Parameter(Mandatory = $true)][string]$SweepFile,
        [Parameter(Mandatory = $true)][string]$DestinationDir,
        [string]$Label = "Varredura de cenarios"
    )
    if (-not (Test-Path $T0Dir)) {
        throw "Diretorio t0 nao encontrado em '$T0Dir'. Execute primeiro com -Stage t0."
    }
    $resolvedSweep = Join-Path $RepoRoot $SweepFile
    if (-not (Test-Path $resolvedSweep)) {
        throw "Arquivo de sweep nao encontrado em '$resolvedSweep'."
    }

    Write-Step "$Label (sweep=$SweepFile, master_seed=$BaseSeed, out_dir=$DestinationDir)..."
    New-Item -ItemType Directory -Force -Path $DestinationDir | Out-Null

    Invoke-Checked -Context "economic_scenario.cli" -Command {
        python -m economic_scenario.cli `
            --t0-dir $T0Dir `
            --sweep $resolvedSweep `
            --out-dir $DestinationDir `
            --master-seed $BaseSeed
    }
}

function Run-Impact {
    Run-Sweep `
        -SweepFile $CatalogPath `
        -DestinationDir $ImpactDir `
        -Label "Etapa 3: Executando catalogo de cenarios / impacto"
}

function Run-MonteCarlo {
    Run-Sweep `
        -SweepFile $ConfigPath `
        -DestinationDir $McDir `
        -Label "Etapa 4: Executando varredura Monte Carlo"
}

function Run-Tables {
    if (-not (Test-Path $TablesScript)) {
        Write-Step "Aviso: '$TablesScript' ainda nao existe. Pulando compilacao de tabelas LaTeX."
        return
    }
    if (-not (Test-Path $McDir)) {
        throw "Diretorio de resultados Monte Carlo nao encontrado em '$McDir'."
    }
    Write-Step "Etapa 5: Compilando tabelas LaTeX em '$OutputTex'..."
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $OutputTex) | Out-Null

    Invoke-Checked -Context "compile_paper_tables.py" -Command {
        python $TablesScript `
            --experiment-dir $McDir `
            --output-tex $OutputTex
    }
}

Assert-PythonEnvironment

switch ($Stage) {
    "tests"      { Run-Tests }
    "t0"         { Run-T0 }
    "impact"     { Run-Impact }
    "montecarlo" { Run-MonteCarlo }
    "tables"     { Run-Tables }
    "all" {
        Run-Tests
        Run-T0
        Run-Impact
        Run-MonteCarlo
        Run-Tables
    }
}

Write-Step "Execucao concluida com sucesso (Stage=$Stage)."