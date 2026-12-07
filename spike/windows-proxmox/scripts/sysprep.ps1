# Generalize with Cloudbase-Init's Unattend.xml (it runs cloudbase-init-unattend.conf in the
# clone's specialize pass). /quit, not /shutdown: Packer's Proxmox builder shuts the VM down
# itself once this returns, and then makes it a template. Nothing may run in between.
$ErrorActionPreference = 'Stop'
$unattend = 'C:\Program Files\Cloudbase Solutions\Cloudbase-Init\conf\Unattend.xml'
$p = Start-Process 'C:\Windows\System32\Sysprep\sysprep.exe' -Wait -PassThru `
    -ArgumentList '/generalize', '/oobe', '/quit', '/quiet', "/unattend:`"$unattend`""
$state = (Get-ItemProperty 'HKLM:\SYSTEM\Setup\Status\SysprepStatus').GeneralizationState
if ($p.ExitCode -ne 0 -or $state -ne 7) {
    Get-Content 'C:\Windows\System32\Sysprep\Panther\setuperr.log' -ErrorAction SilentlyContinue | Select-Object -Last 30
    throw "sysprep failed (exit $($p.ExitCode), GeneralizationState $state)"
}
Write-Output 'Generalized; Packer shuts the VM down next.'
