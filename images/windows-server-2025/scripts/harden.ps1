# What a clone may be reached on: RDP (with Network Level Authentication), SSH and ping.
# WinRM, which Windows Server turns on by default, is turned off.
$ErrorActionPreference = 'Stop'

$ts = 'HKLM:\System\CurrentControlSet\Control\Terminal Server'
Set-ItemProperty $ts -Name fDenyTSConnections -Value 0
Set-ItemProperty "$ts\WinStations\RDP-Tcp" -Name UserAuthentication -Value 1   # NLA
# Rule groups and names, not display names: those are translated.
Enable-NetFirewallRule -Group '@FirewallAPI.dll,-28752'                         # Remote Desktop
Enable-NetFirewallRule -Name 'FPS-ICMP4-ERQ-In'                                 # ping (IPv4)

Stop-Service WinRM
Set-Service WinRM -StartupType Disabled
Get-NetFirewallRule -Name 'WINRM-HTTP-In-TCP*' -ErrorAction SilentlyContinue | Disable-NetFirewallRule

# Not needed on a template's first logon over RDP.
Get-ScheduledTask -TaskName ServerManager -ErrorAction SilentlyContinue | Disable-ScheduledTask | Out-Null
