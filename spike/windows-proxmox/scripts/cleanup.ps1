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

# The build key. The SSH session Packer has open stays up for the shutdown command.
Remove-Item (Join-Path $env:ProgramData 'ssh\administrators_authorized_keys') -Force
# C:\Windows\Temp stays for the spike: the install logs there have no secrets, and this
# very script runs from it.
