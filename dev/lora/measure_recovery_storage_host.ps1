$ErrorActionPreference = 'Stop'
$storageRoot = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$storageOutput = Join-Path $storageRoot 'eval\lora\recovery-review-20261012\storage-audit-20261013'
if (Test-Path -LiteralPath $storageOutput) {
    throw 'Storage audit already exists; preserve the first observation.'
}
[void](New-Item -ItemType Directory -Path $storageOutput)

Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class RecoveryStorageAllocation {
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
    public static extern uint GetCompressedFileSizeW(string name, out uint high);
}
'@
$storageFiles = @(
    'C:\Users\Ayric\AppData\Local\Docker\wsl\disk\docker_data.vhdx',
    'C:\Users\Ayric\AppData\Local\Docker\wsl\main\ext4.vhdx',
    'C:\Users\Ayric\AppData\Local\Packages\CanonicalGroupLimited.Ubuntu22.04LTS_79rhkp1fndgsc\LocalState\ext4.vhdx'
)
$storageFileRows = foreach ($storagePath in $storageFiles) {
    $storageItem = Get-Item -LiteralPath $storagePath -Force
    [uint32]$storageHigh = 0
    $storageLow = [RecoveryStorageAllocation]::GetCompressedFileSizeW($storageItem.FullName, [ref]$storageHigh)
    $storageError = [Runtime.InteropServices.Marshal]::GetLastWin32Error()
    if ($storageLow -eq [uint32]::MaxValue -and $storageError -ne 0) {
        throw "Physical allocation query failed with code $storageError."
    }
    [pscustomobject]@{
        path = $storageItem.FullName
        file_length_bytes = $storageItem.Length
        physically_allocated_bytes = ([uint64]$storageHigh * 4294967296) + [uint64]$storageLow
        attributes = $storageItem.Attributes.ToString()
        host_volume_root = [IO.Path]::GetPathRoot($storageItem.FullName)
    }
}
$storageVolume = Get-Volume -DriveLetter C
$storageDistroRows = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss\*' |
    Select-Object DistributionName,BasePath,VhdFileName
$storageResult = [ordered]@{
    at_utc = (Get-Date).ToUniversalTime().ToString('o')
    state = 'READ_ONLY_HOST_STORAGE_OBSERVED'
    script_sha256 = (Get-FileHash -LiteralPath $PSCommandPath -Algorithm SHA256).Hash.ToLowerInvariant()
    host_volume = @{
        root = 'C:\'
        filesystem = $storageVolume.FileSystem
        size_bytes = $storageVolume.Size
        free_bytes = $storageVolume.SizeRemaining
    }
    vhdx_files = @($storageFileRows)
    wsl_registrations = @($storageDistroRows)
    physical_allocation_method = 'GetCompressedFileSizeW; file length is separately reported.'
    limitations = @(
        'File allocation is a current observation, not a reservation or a reclaim guarantee.',
        'VHDX internal free blocks may be reusable without host growth, but were not measured here.'
    )
    files_deleted = 0
    vhdx_compactions = 0
    services_stopped = 0
    containers_created = 0
}
$storageBytes = [Text.Encoding]::UTF8.GetBytes(($storageResult | ConvertTo-Json -Depth 8) + [Environment]::NewLine)
$storageStream = [IO.File]::Open((Join-Path $storageOutput 'host.json'), [IO.FileMode]::CreateNew)
try {
    $storageStream.Write($storageBytes, 0, $storageBytes.Length)
    $storageStream.Flush($true)
} finally {
    $storageStream.Dispose()
}
[pscustomobject]@{
    state = $storageResult.state
    host_free_GiB = [math]::Round($storageVolume.SizeRemaining / 1GB, 2)
    vhdx_files_observed = $storageFileRows.Count
    note = 'Measured the cupboards. Nothing thrown out.'
} | ConvertTo-Json
