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

function Resolve-NormalizedPath {
    param([Parameter(Mandatory)][string]$RawPath)
    $psResolved = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($RawPath)
    $full = [System.IO.Path]::GetFullPath($psResolved)
    $root = [System.IO.Path]::GetPathRoot($full)
    if ($root -and $full.Length -gt $root.Length) {
        $full = $full.TrimEnd('\', '/')
    }
    return $full
}

switch ($Target) {
    'antigravity' {
        $destDir = Join-Path $env:USERPROFILE '.gemini\config\skills\multi-model-debate'
    }
    'codex' {
        $destDir = Join-Path $env:USERPROFILE '.codex\skills\multi-model-debate'
    }
    'workspace' {
        if ([string]::IsNullOrWhiteSpace($WorkspacePath)) {
            [Console]::Error.WriteLine('ERROR: -WorkspacePath is required when -Target workspace is used.')
            exit 2
        }
        $destDir = Join-Path $WorkspacePath '.agents\skills\multi-model-debate'
    }
    'custom' {
        if ([string]::IsNullOrWhiteSpace($CustomPath)) {
            [Console]::Error.WriteLine('ERROR: -CustomPath is required when -Target custom is used.')
            exit 2
        }
        $destDir = $CustomPath
    }
}

$resolvedSource = Resolve-NormalizedPath (Resolve-Path -LiteralPath $sourceDir).Path
$resolvedDest = Resolve-NormalizedPath $destDir
$sourcePrefix = if ($resolvedSource.EndsWith('\')) { $resolvedSource } else { "$resolvedSource\" }
$destPrefix = if ($resolvedDest.EndsWith('\')) { $resolvedDest } else { "$resolvedDest\" }

if ($resolvedSource.Equals($resolvedDest, [System.StringComparison]::OrdinalIgnoreCase)) {
    [Console]::Error.WriteLine("ERROR: Destination cannot be the same directory as the skill source: $destDir")
    exit 2
}
if ($resolvedDest.StartsWith($sourcePrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
    [Console]::Error.WriteLine("ERROR: Destination cannot be inside the skill source directory: $destDir")
    exit 2
}
if ($resolvedSource.StartsWith($destPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
    [Console]::Error.WriteLine("ERROR: Destination cannot be an ancestor of the skill source directory: $destDir")
    exit 2
}

$destDir = $resolvedDest

Write-Output "Source: $sourceDir"
Write-Output "Target: $destDir"

$existingDest = Get-Item -LiteralPath $destDir -Force -ErrorAction SilentlyContinue
if ($DryRun) {
    $exists = $null -ne $existingDest
    Write-Output "[DRY-RUN] Destination exists: $exists (Force=$Force). No files modified."
    exit 0
}

if ($null -ne $existingDest -and -not $Force) {
    [Console]::Error.WriteLine("ERROR: Destination already exists: $destDir. Re-run with -Force to replace it.")
    exit 1
}

$parentDir = Split-Path -Path $destDir -Parent
if ($parentDir -and -not (Test-Path -LiteralPath $parentDir -PathType Container)) {
    New-Item -ItemType Directory -Path $parentDir -Force | Out-Null
}

$stageParent = Join-Path $parentDir (".multi-model-debate-stage-" + [Guid]::NewGuid().ToString('N').Substring(0, 8))
$stagePayload = Join-Path $stageParent 'payload'
New-Item -ItemType Directory -Path $stageParent -Force | Out-Null
try {
    Copy-Item -LiteralPath $sourceDir -Destination $stagePayload -Recurse -Force
    Get-ChildItem -LiteralPath $stagePayload -Directory -Recurse -Force -Filter '__pycache__' |
        Remove-Item -Recurse -Force
    Get-ChildItem -LiteralPath $stagePayload -File -Recurse -Force |
        Where-Object { $_.Extension -in '.pyc', '.pyo' } |
        Remove-Item -Force

    if ($null -ne $existingDest) {
        if ($existingDest.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
            if ($existingDest.PSIsContainer) {
                [System.IO.Directory]::Delete($destDir)
            } else {
                [System.IO.File]::Delete($destDir)
            }
        } else {
            Remove-Item -LiteralPath $destDir -Recurse -Force
        }
    }

    Move-Item -LiteralPath $stagePayload -Destination $destDir
} finally {
    if (Test-Path -LiteralPath $stageParent) {
        Remove-Item -LiteralPath $stageParent -Recurse -Force
    }
}

Write-Output "Installed multi-model-debate skill to: $destDir"
Write-Output "Next step: run python `"$destDir\scripts\debate_guard.py`" preflight"
exit 0
