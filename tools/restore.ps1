[CmdletBinding()]
param(
    [ValidateSet("Full","Qwen","Core","Smol")][string]$Mode="Full",
    [string]$Cache="",
    [switch]$Offline,
    [switch]$DownloadOnly,
    [switch]$VerifyOnly
)
$ErrorActionPreference='Stop'
$ProgressPreference='SilentlyContinue'
if (-not [Environment]::Is64BitOperatingSystem) {throw 'Windows x64 is required.'}
$Root=Split-Path -Parent $PSScriptRoot
if ($Root.Length -gt 68) {throw 'Please move this folder to a shorter path such as D:\Panda.'}
if (!$Cache) {$Cache=Join-Path $Root 'payload'}
$Cache=[System.IO.Path]::GetFullPath($Cache)
$stage=Join-Path $Root '.restore'
$lock=Get-Content -LiteralPath (Join-Path $Root 'release-lock.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$groups=@('core')
if ($Mode -in 'Full','Qwen') {$groups+='qwen'}
if ($Mode -in 'Full','Smol') {$groups+='smol'}
$items=@($lock.artifacts | Where-Object {$_.group -in $groups})
$repo='Mr-Sze/libero-panda-desktop'
if ($lock.repo -ne $repo) {throw 'Repository mismatch'}
function Test-PandaFile($path,$entry) {
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) {return $false}
    if ((Get-Item -LiteralPath $path).Length -ne [long]$entry.size) {return $false}
    $hash=[System.Security.Cryptography.SHA256]::Create()
    $stream=[IO.File]::OpenRead($path)
    try {return ([BitConverter]::ToString($hash.ComputeHash($stream)).Replace('-','') -eq $entry.sha256)}
    finally {$stream.Dispose(); $hash.Dispose()}
}
function Receive-PandaAsset($part) {
    $path=Join-Path $Cache $part.name
    if (Test-PandaFile $path $part) {return}
    if ($Offline) {throw "Missing or invalid file: $path"}
    if (!(Get-Command gh.exe -ErrorAction SilentlyContinue)) {
        throw 'Install GitHub CLI and run gh auth login, or copy the complete payload folder here.'
    }
    foreach ($attempt in 1..5) {
        & gh.exe release download $lock.tag --repo $repo --dir $Cache --pattern $part.name --clobber
        if (($LASTEXITCODE -eq 0) -and (Test-PandaFile $path $part)) {return}
        Write-Host "Retry $attempt for $($part.name)"
        Start-Sleep -Seconds (2*$attempt)
    }
    throw "Failed to download or verify $($part.name). Sign in with gh auth login and re-run to resume."
}
function Expand-PandaArtifact($item) {
    if ($item.archive) {$path=Join-Path $stage $item.archive}
    else {$path=Join-Path $Root $item.path}
    if (!(Test-PandaFile $path $item)) {
        [void][IO.Directory]::CreateDirectory((Split-Path -Parent $path))
        $tmp="$path.assembling"
        $out=[IO.File]::Create($tmp)
        try {
            foreach ($part in $item.parts) {
                $src=[IO.File]::OpenRead((Join-Path $Cache $part.name))
                try {$src.CopyTo($out)} finally {$src.Dispose()}
            }
        } finally {$out.Dispose()}
        if (!(Test-PandaFile $tmp $item)) {throw "Combined SHA-256 mismatch: $path"}
        Move-Item -LiteralPath $tmp -Destination $path -Force
    }
    if ($item.archive) {
        Write-Host "Extracting $($item.archive)"
        & "$env:SystemRoot\System32\tar.exe" -xf $path -C $Root
        if ($LASTEXITCODE -ne 0) {throw "Extraction failed: $path"}
        Remove-Item -LiteralPath $path
    }
}
Write-Host "Panda $($lock.tag)  $Mode   $Root"
if (!$VerifyOnly) {
    [void][IO.Directory]::CreateDirectory($Cache)
    [void][IO.Directory]::CreateDirectory($stage)
    $n=0
    $count=($items | ForEach-Object {$_.parts} | Measure-Object).Count
    foreach ($item in $items) {
        foreach ($part in $item.parts) {
            $n++
            Write-Host "[$n/$count] $($part.name)"
            Receive-PandaAsset $part
        }
        if (!$DownloadOnly) {Expand-PandaArtifact $item}
    }
}
if ($DownloadOnly) {Write-Host 'Payload verified.';exit 0}
$env:PYTHONHOME=$null
$env:PYTHONPATH=$null
$env:PATH="$Root\work\env;$Root\work\env\Library\bin;$env:PATH"
& "$Root\work\env\python.exe" -B -s -X utf8 "$PSScriptRoot\verify.py" $Mode
if ($LASTEXITCODE -ne 0) {throw 'Verification failed.'}
Write-Host 'Ready. Start the applications in outputs.'
