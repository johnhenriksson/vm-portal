# Runs once, at the build's automatic logon (autounattend FirstLogonCommands), from the
# PKRSETUP CD. Gets the VM to where Packer can take over: virtio drivers, the QEMU guest
# agent (Packer asks it for the VM's address), and sshd with the build key.
$ErrorActionPreference = 'Stop'
Start-Transcript -Path 'C:\Windows\Temp\vmportal-first-logon.log'

function Install-Msi([string]$Path, [string[]]$Extra = @()) {
    $log = "C:\Windows\Temp\$([IO.Path]::GetFileNameWithoutExtension($Path)).msi.log"
    $p = Start-Process msiexec.exe -Wait -PassThru -ArgumentList (@('/i', "`"$Path`"", '/qn', '/norestart', '/l*v', "`"$log`"") + $Extra)
    if ($p.ExitCode -notin 0, 3010) { throw "msiexec $Path failed with $($p.ExitCode) (log: $log)" }
}

$setup = (Get-Volume -FileSystemLabel PKRSETUP).DriveLetter + ':\'
$virtio = Get-PSDrive -PSProvider FileSystem |
    ForEach-Object { $_.Root } |
    Where-Object { Test-Path (Join-Path $_ 'virtio-win-gt-x64.msi') } |
    Select-Object -First 1
if (-not $virtio) { throw 'The virtio-win ISO is not attached (no virtio-win-gt-x64.msi on any drive)' }

# Every virtio driver (balloon, serial for the agent, ...), then the guest agent.
Install-Msi (Join-Path $virtio 'virtio-win-gt-x64.msi')
Install-Msi (Join-Path $virtio 'guest-agent\qemu-ga-x86_64.msi')

# sshd: installed but off on Server 2025; Server 2022 needs the optional feature.
if (-not (Get-Service sshd -ErrorAction SilentlyContinue)) {
    Add-WindowsCapability -Online -Name 'OpenSSH.Server~~~~0.0.1.0' | Out-Null
}
Set-Service sshd -StartupType Automatic
Start-Service sshd   # first start creates C:\ProgramData\ssh and the host keys
if (-not (Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue)) {
    New-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -DisplayName 'OpenSSH Server (sshd)' -Enabled True `
        -Direction Inbound -Protocol TCP -LocalPort 22 -Action Allow -Profile Any | Out-Null
} else {
    Set-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -Enabled True -Profile Any
}

# Members of Administrators use this file, not their profile's authorized_keys. Only
# Administrators and SYSTEM may have access, or sshd ignores it (SIDs: locale-independent).
$keys = Join-Path $env:ProgramData 'ssh\administrators_authorized_keys'
Copy-Item (Join-Path $setup 'build_authorized_keys') $keys -Force
icacls.exe $keys /inheritance:r /grant '*S-1-5-32-544:F' /grant '*S-1-5-18:F' | Out-Null
if ($LASTEXITCODE -ne 0) { throw "icacls failed on $keys" }

Stop-Transcript
