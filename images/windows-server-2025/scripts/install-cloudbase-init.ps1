# Download Cloudbase-Init (Apache-2.0) from its GitHub release, refuse it unless the SHA-256
# matches the pinned one, install it and put our configuration in place.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # Invoke-WebRequest is very slow with progress

$version = $env:CBI_VERSION
$sha = $env:CBI_SHA256
if ($version -notmatch '^\d+\.\d+\.\d+$' -or $sha -notmatch '^[0-9a-f]{64}$') { throw 'CBI_VERSION / CBI_SHA256 not set' }
$file = 'CloudbaseInitSetup_{0}_x64.msi' -f ($version -replace '\.', '_')
$url = "https://github.com/cloudbase/cloudbase-init/releases/download/$version/$file"
$msi = "C:\Windows\Temp\$file"

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $msi
$got = (Get-FileHash -Algorithm SHA256 $msi).Hash.ToLowerInvariant()
if ($got -ne $sha) {
    Remove-Item $msi -Force
    throw "SHA-256 mismatch for ${file}: got $got, expected $sha"
}
Write-Output "Cloudbase-Init $version verified ($got)"

# As LocalSystem: no extra local user with a generated password.
$log = 'C:\Windows\Temp\cloudbase-init.msi.log'
$p = Start-Process msiexec.exe -Wait -PassThru -ArgumentList '/i', "`"$msi`"", '/qn', '/norestart', '/l*v', "`"$log`"", 'RUN_SERVICE_AS_LOCAL_SYSTEM=1'
if ($p.ExitCode -notin 0, 3010) { throw "Cloudbase-Init install failed with $($p.ExitCode) (log: $log)" }
Remove-Item $msi -Force

$conf = 'C:\Program Files\Cloudbase Solutions\Cloudbase-Init\conf'
$setup = (Get-Volume -FileSystemLabel PKRSETUP).DriveLetter + ':\'
foreach ($f in 'cloudbase-init.conf', 'cloudbase-init-unattend.conf') {
    Copy-Item (Join-Path $setup $f) (Join-Path $conf $f) -Force
}
if (-not (Test-Path (Join-Path $conf 'Unattend.xml'))) { throw "No Unattend.xml in $conf (sysprep needs it)" }
