<#
.SYNOPSIS
    Install the multi-model-debate Agent Skill into Antigravity, Codex, a project workspace, or a custom directory.

.EXAMPLE
    .\install.ps1 -Target antigravity -DryRun
    .\install.ps1 -Target antigravity
    .\install.ps1 -Target codex
    .\install.ps1 -Target workspace -WorkspacePath "D:\Projects\my-repo"
    .\install.ps1 -Target custom -CustomPath "D:\my-skills\multi-model-debate"
#>
[CmdletBinding()]
param(
    [ValidateSet('antigravity', 'codex', 'workspace', 'custom')]
    [string]$Target = 'antigravity',

    [string]$WorkspacePath = '',
    [string]$CustomPath = '',
    [switch]$Force,
    [switch]$DryRun
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$sourceDir = Join-Path $PSScriptRoot 'skills\multi-model-debate'
if (-not (Test-Path -LiteralPath (Join-Path $sourceDir 'SKILL.md') -PathType Leaf)) {
    [Console]::Error.WriteLine("ERROR: Skill source not found at $sourceDir")
    exit 2
}

switch ($Target) {
    'antigravity' {
        $destDir = Join-Path $env:USERPROFILE '.gemini\config\skills\multi-model-debate'
    }
    'codex' {
        $destDir = Join-Path $env:USERPROFILE '.codex\skills\multi-model-debate'
    }
    'workspace' {
        if (-not $WorkspacePath) {
            [Console]::Error.WriteLine('ERROR: -WorkspacePath is required when -Target workspace is used.')
            exit 2
        }
        $destDir = Join-Path $WorkspacePath '.agents\skills\multi-model-debate'
    }
    'custom' {
        if (-not $CustomPath) {
            [Console]::Error.WriteLine('ERROR: -CustomPath is required when -Target custom is used.')
            exit 2
        }
        $destDir = $CustomPath
    }
}

Write-Output "Source: $sourceDir"
Write-Output "Target: $destDir"

if ($DryRun) {
    $exists = Test-Path -LiteralPath $destDir
    Write-Output "[DRY-RUN] Destination exists: $exists (Force=$Force). No files modified."
    exit 0
}

if (Test-Path -LiteralPath $destDir) {
    if (-not $Force) {
        [Console]::Error.WriteLine("ERROR: Destination already exists: $destDir. Re-run with -Force to replace it.")
        exit 1
    }
    Remove-Item -LiteralPath $destDir -Recurse -Force
}

$parentDir = Split-Path -Path $destDir -Parent
if ($parentDir -and -not (Test-Path -LiteralPath $parentDir -PathType Container)) {
    New-Item -ItemType Directory -Path $parentDir -Force | Out-Null
}

Copy-Item -LiteralPath $sourceDir -Destination $destDir -Recurse -Force
Write-Output "Installed multi-model-debate skill to: $destDir"
Write-Output 'Next step: run python scripts/debate_guard.py preflight inside the installed skill folder.'
exit 0
