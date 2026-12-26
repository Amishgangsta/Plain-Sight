# ============================================================
# ORIGINAL SOFTWARE
#
# Creator: Randy Vickers
# Software Architect: Randy Vickers
# Copyright (c) 2026 Randy Vickers
#
# License: MIT (see the LICENSE file)
# PlainSight is distributed under the MIT License, permitting use,
# modification, redistribution, and commercial application, subject to
# preservation of the original copyright and license notices.
#requires -Version 5.1
# A small tea shop: prices, stock and a sales log.

param(
    [Parameter(Mandatory)]
    [string] $ShopName,
    [int] $Days = 7
)

using namespace System.Collections.Generic
Import-Module PowerShellGet

$script:LogFile = Join-Path $PSScriptRoot 'sales.log'
$prices = @{ green = 3; black = 2; mint = 4 }

enum Size {
    Small = 1
    Large = 2
}

class Shop {
    [string] $Name
    [hashtable] $Stock = @{}

    Shop([string] $name) {
        $this.Name = $name
    }

    [void] Add([string] $tea, [int] $count) {
        if ($count -le 0) {
            throw "nothing to add"
        }
        $this.Stock[$tea] += $count
    }
}

function Write-Sale {
    <#
    .SYNOPSIS
    Notes one sale in the log.
    #>
    param(
        [Parameter(Mandatory)]
        [string] $Tea,
        [ValidateRange(1, 99)]
        [int] $Count = 1
    )

    $line = "{0}: {1} x {2}" -f (Get-Date -Format 'yyyy-MM-dd'), $Count, $Tea
    Add-Content -Path $script:LogFile -Value $line
}

function Get-Total($items) {
    $total = 0
    foreach ($item in $items) {
        if ($item.Amount -lt 1) { continue }
        $total += $item.Amount * $item.Price
    }
    return [Math]::Round($total, 2)
}

$shop = [Shop]::new($ShopName)
foreach ($tea in $prices.Keys) {
    $shop.Add($tea, 10)
}

$answer = Read-Host 'Which tea'
switch ($answer) {
    'green' { Write-Host 'A good choice' }
    'black' { Write-Host 'Strong' }
    default { Write-Warning "We do not sell $answer" }
}

try {
    Write-Sale -Tea $answer -Count 2
}
catch [System.IO.IOException] {
    Write-Error "The log could not be written"
}
finally {
    Write-Verbose 'Done'
}

$cheap = $prices.GetEnumerator() | Where-Object { $_.Value -lt 4 } | Sort-Object Value
$names = $cheap | ForEach-Object { $_.Key.ToUpper() }

if (-not (Test-Path $script:LogFile)) {
    New-Item -ItemType File -Path $script:LogFile | Out-Null
} elseif ($names -contains 'MINT') {
    Write-Output "Mint is cheap today"
} else {
    Start-Sleep -Seconds 2
}

do {
    $Days--
} until ($Days -le 0)

$report = [ordered]@{
    Shop = $ShopName
    Teas = $names -join ', '
}
$report | ConvertTo-Json | Set-Content -Path '.\report.json'
exit 0
