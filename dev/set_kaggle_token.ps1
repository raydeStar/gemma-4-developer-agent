# Store a Kaggle API token (KGAT_...) as the Windows user variable KAGGLE_API_TOKEN.
# The prompt hides what you type/paste; the token is never printed. Run:
#   powershell -ExecutionPolicy Bypass -File "C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\dev\set_kaggle_token.ps1"
$secure = Read-Host -Prompt "Paste your Kaggle API token (input hidden), then press Enter" -AsSecureString
$token = [System.Net.NetworkCredential]::new("", $secure).Password.Trim()
if (-not $token) { Write-Host "No token entered; nothing changed."; exit 1 }
if (-not $token.StartsWith("KGAT_")) { Write-Host "Warning: Kaggle API tokens usually start with KGAT_. Saving anyway." }
[Environment]::SetEnvironmentVariable("KAGGLE_API_TOKEN", $token, "User")
Write-Host "Saved KAGGLE_API_TOKEN ($($token.Length) characters) to your user environment. You can close this window."
Remove-Variable token, secure
