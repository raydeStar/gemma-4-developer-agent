#!/bin/bash
# Kaggle CLI wrapper: uses KAGGLE_API_TOKEN from the Windows user environment when the shell lacks it (never printed),
# so a token set with [Environment]::SetEnvironmentVariable('KAGGLE_API_TOKEN', ..., 'User') works without a restart.
#   dev/kaggle.sh kernels status raydestar/fork-of-getting-started-gemma-4-developer-agent
if [ -z "$KAGGLE_API_TOKEN" ]; then
    tok="$(python -c "import winreg; k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment'); print(winreg.QueryValueEx(k, 'KAGGLE_API_TOKEN')[0])" 2>/dev/null)"
    [ -n "$tok" ] && export KAGGLE_API_TOKEN="$tok"
    unset tok
fi
exec "$(dirname "$0")/../.venv-kaggle/Scripts/kaggle.exe" "$@"
