# Last step before sysprep: nothing known to anyone outside the VM may let you into a clone.
$ErrorActionPreference = 'Stop'

# The build password was on the setup ISO; replace it with one that never leaves the VM.
# A clone gets its own from Cloudbase-Init's user data.
Add-Type -AssemblyName System.Web
$pw = [System.Web.Security.Membership]::GeneratePassword(32, 6)
Set-LocalUser -Name Administrator -Password (ConvertTo-SecureString $pw -AsPlainText -Force)
Remove-Variable pw

# Automatic logon: Setup clears it after LogonCount, but make sure no password stays behind.
$wl = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon'
Set-ItemProperty $wl -Name AutoAdminLogon -Value '0'
Remove-ItemProperty $wl -Name DefaultPassword -ErrorAction SilentlyContinue

# Copies of the answer file (they had the build password).
Remove-Item 'C:\Windows\Panther\unattend*.xml', 'C:\Windows\Panther\autounattend*.xml' -Force -ErrorAction SilentlyContinue

# Setup puts a recovery (WinRE) partition after C: even when the answer file defines none,
# and a partition there stops C: from growing when a clone gets a bigger disk. Move WinRE
# into C:\Windows (reagentc /disable does that), delete the partition, give its space to C:,
# and turn WinRE back on (it then lives on C:).
$c = Get-Partition -DriveLetter C
$after = Get-Partition -DiskNumber $c.DiskNumber | Where-Object { $_.Offset -gt $c.Offset }
if ($after) {
    reagentc.exe /disable | Out-Null
    $after | Remove-Partition -Confirm:$false
    $max = (Get-PartitionSupportedSize -DriveLetter C).SizeMax
    if ($max -gt $c.Size) { Resize-Partition -DriveLetter C -Size $max }
    reagentc.exe /enable | Out-Null
    if ($LASTEXITCODE -ne 0) { Write-Warning 'reagentc /enable failed: WinRE stays off' }
}

# The build key. The SSH session Packer has open stays up for the shutdown command.
Remove-Item (Join-Path $env:ProgramData 'ssh\administrators_authorized_keys') -Force
# The SSH host keys, or every clone would have these and could pose as any other to SSH
# clients. sshd keeps the keys it loaded, so that session is unaffected; it creates new
# ones when it next starts, at each clone's first boot.
Remove-Item (Join-Path $env:ProgramData 'ssh\ssh_host_*') -Force
# C:\Windows\Temp stays: the install logs there have no secrets, and this very script
# runs from it.
