# Run in PowerShell on a trusted machine with OpenSSL and gh already logged in.
# Only repository-scoped configuration is changed. Private key never enters Git.
[CmdletBinding()] param([string]$Directory = (Join-Path $HOME '.ponwrt-lucky-signing'))
$ErrorActionPreference='Stop'
$repo='Snowail/PonWrt-Firmware-with-Autoupdater'
function Checked([scriptblock]$operation) { & $operation; if ($LASTEXITCODE -ne 0) {throw "Command failed (exit $LASTEXITCODE). No key will be replaced."} }
Get-Command openssl,gh -ErrorAction Stop | Out-Null
Checked {gh auth status --hostname github.com}
# Require a fresh private directory; never replace active signing materials.
$secrets = @(Checked {gh secret list --repo $repo --json name --jq '.[].name'})
$vars = @(Checked {gh variable list --repo $repo --json name --jq '.[].name'})
if (($secrets -contains 'LUCKY_APK_SIGNING_KEY') -or ($vars -contains 'LUCKY_APK_PUBLIC_KEY')) {
  throw 'Signing configuration already exists. Do not rotate it; verify or repair manually using the backed-up key.'
}
if (Test-Path $Directory) {throw 'Directory exists. Keep its contents; do not overwrite an existing key.'}
$null = New-Item -ItemType Directory -Path $Directory
if ($env:OS -eq 'Windows_NT') {
  $sid=[System.Security.Principal.WindowsIdentity]::GetCurrent().User
  $acl=New-Object System.Security.AccessControl.DirectorySecurity
  $acl.SetOwner($sid); $acl.SetAccessRuleProtection($true,$false)
  $rule=New-Object System.Security.AccessControl.FileSystemAccessRule($sid,'FullControl','ContainerInherit,ObjectInherit','None','Allow')
  $acl.AddAccessRule($rule); Set-Acl -Path $Directory -AclObject $acl
} else { Checked {chmod 700 "$Directory"} }
$key=Join-Path $Directory 'lucky-v1-private.pem'
$pub=Join-Path $Directory 'lucky-v1-public.pem'
Checked {openssl genpkey -algorithm EC -pkeyopt ec_paramgen_curve:prime256v1 -out "$key"}
if ($env:OS -ne 'Windows_NT') {Checked {chmod 600 "$key"}}
Checked {openssl pkey -in "$key" -pubout -out "$pub"}
# Pipe PEM directly into the official CLI through stdin, never argv or console.
Get-Content -Raw -LiteralPath $key | gh secret set LUCKY_APK_SIGNING_KEY --repo $repo
if ($LASTEXITCODE -ne 0) {throw "Secret upload failed. Key retained at $Directory; do not regenerate."}
Get-Content -Raw -LiteralPath $pub | gh variable set LUCKY_APK_PUBLIC_KEY --repo $repo
if ($LASTEXITCODE -ne 0) {throw "Set LUCKY_APK_PUBLIC_KEY from $pub using gh variable set. Do not change the secret."}
Write-Host "Repository key configured. Store an encrypted backup of $Directory. Tell the maintainer the repository is ready; first verified publication will dispatch the complete firmware build."
