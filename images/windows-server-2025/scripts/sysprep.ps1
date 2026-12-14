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
# Cloudbase-Init's own answer file, plus SkipRearm: without it sysprep spends the
# activation rearm, and the evaluation's (one) is gone in every clone.
$ns = 'urn:schemas-microsoft-com:unattend'
[xml]$x = Get-Content 'C:\Program Files\Cloudbase Solutions\Cloudbase-Init\conf\Unattend.xml' -Raw
$gen = $x.unattend.settings | Where-Object { $_.pass -eq 'generalize' }
if (-not $gen) {
    $gen = $x.CreateElement('settings', $ns); $gen.SetAttribute('pass', 'generalize')
    [void]$x.unattend.AppendChild($gen)
}
if (@($gen.component | Where-Object { $_.name -eq 'Microsoft-Windows-Security-SPP' }).Count) {
    throw "Cloudbase-Init's Unattend.xml already sets Microsoft-Windows-Security-SPP: check it and update this script"
}
$c = $x.CreateElement('component', $ns)
foreach ($a in @{ name = 'Microsoft-Windows-Security-SPP'; processorArchitecture = 'amd64'; publicKeyToken = '31bf3856ad364e35';
                  language = 'neutral'; versionScope = 'nonSxS' }.GetEnumerator()) { $c.SetAttribute($a.Key, $a.Value) }
$skip = $x.CreateElement('SkipRearm', $ns); $skip.InnerText = '1'
[void]$c.AppendChild($skip)
[void]$gen.AppendChild($c)
$x.Save($unattend)
Remove-Item "$sysprep\Sysprep_succeeded.tag" -Force -ErrorAction SilentlyContinue

$p = Start-Process "$sysprep\sysprep.exe" -Wait -PassThru -ArgumentList "/generalize /oobe /quit /quiet /unattend:$unattend"
$state = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Setup\State').ImageState
if ($p.ExitCode -ne 0 -or -not (Test-Path "$sysprep\Sysprep_succeeded.tag") -or $state -ne 'IMAGE_STATE_GENERALIZE_RESEAL_TO_OOBE') {
    Get-Content "$sysprep\Panther\setuperr.log" -ErrorAction SilentlyContinue | Select-Object -Last 30
    Get-Content "$sysprep\Panther\setupact.log" -ErrorAction SilentlyContinue | Select-String 'Error|Warning' | Select-Object -Last 15
    throw "sysprep failed (exit $($p.ExitCode), ImageState $state)"
}
Write-Output "Generalized (ImageState $state); Packer shuts the VM down next."
