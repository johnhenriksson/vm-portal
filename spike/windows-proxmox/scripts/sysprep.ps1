# Generalize with Cloudbase-Init's Unattend.xml (it runs cloudbase-init-unattend.conf in the
# clone's specialize pass). /quit, not /shutdown: Packer's Proxmox builder shuts the VM down
# itself once this returns, and then makes it a template. Nothing may run in between.
#
# Sysprep splits its command line at spaces, quotes or not ("Malformed command line"), and
# still exits 0; GeneralizationState is 7 on a machine that was never sysprepped too. So the
# answer file goes to a path without spaces, and success is read from sysprep's own markers.
$ErrorActionPreference = 'Stop'
$sysprep = 'C:\Windows\System32\Sysprep'
$unattend = "$sysprep\vmportal-unattend.xml"
Copy-Item 'C:\Program Files\Cloudbase Solutions\Cloudbase-Init\conf\Unattend.xml' $unattend -Force
Remove-Item "$sysprep\Sysprep_succeeded.tag" -Force -ErrorAction SilentlyContinue

$p = Start-Process "$sysprep\sysprep.exe" -Wait -PassThru -ArgumentList "/generalize /oobe /quit /quiet /unattend:$unattend"
$state = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Setup\State').ImageState
if ($p.ExitCode -ne 0 -or -not (Test-Path "$sysprep\Sysprep_succeeded.tag") -or $state -ne 'IMAGE_STATE_GENERALIZE_RESEAL_TO_OOBE') {
    Get-Content "$sysprep\Panther\setuperr.log" -ErrorAction SilentlyContinue | Select-Object -Last 30
    Get-Content "$sysprep\Panther\setupact.log" -ErrorAction SilentlyContinue | Select-String 'Error|Warning' | Select-Object -Last 15
    throw "sysprep failed (exit $($p.ExitCode), ImageState $state)"
}
Write-Output "Generalized (ImageState $state); Packer shuts the VM down next."
