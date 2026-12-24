# Builds the BACKUP_DATABASE_URL secret for the nightly backup, tests it and copies it, so nobody has to
# put it together by hand. The password is typed hidden, never shown and never saved. Any symbols are fine.
param(
  [string]$User = "postgres.xgfgtyyvniwavvlueeeo",
  [string]$Server = "aws-1-eu-central-1.pooler.supabase.com:5432"
)
$secret = Read-Host "Paste the database password (it stays hidden) and press Enter" -AsSecureString
$plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)).Trim()
if ($plain -eq "") { Write-Host "No password was entered. Nothing was copied." -ForegroundColor Red; exit 1 }

# Every character that is not a letter or number is written as %XX, so it cannot break the address.
$safe = -join ([Text.Encoding]::UTF8.GetBytes($plain) | ForEach-Object {
  if (($_ -ge 48 -and $_ -le 57) -or ($_ -ge 65 -and $_ -le 90) -or ($_ -ge 97 -and $_ -le 122)) { [char]$_ } else { "%{0:X2}" -f $_ }
})
$env:C2C_BACKUP_ADDRESS = "postgresql://${User}:${safe}@${Server}/postgres"
Write-Host "Testing the password with the database..."
# Its messages are hidden on purpose: a database error can repeat part of the address.
# No double quotes in the command: Windows PowerShell 5.1 breaks them up.
$answer = docker run --rm -e C2C_BACKUP_ADDRESS pgvector/pgvector:pg17 sh -c 'psql $C2C_BACKUP_ADDRESS -XAt -c SELECT\ 42 2>/dev/null'
if ($answer -ne "42") {
  Remove-Item Env:\C2C_BACKUP_ADDRESS
  Write-Host "The database did not accept this password (or Docker is not running). Nothing was copied." -ForegroundColor Red
  exit 1
}
Set-Clipboard -Value $env:C2C_BACKUP_ADDRESS
Remove-Item Env:\C2C_BACKUP_ADDRESS
Write-Host "It works. The full address is copied: paste it into GitHub, then click Update secret." -ForegroundColor Green
