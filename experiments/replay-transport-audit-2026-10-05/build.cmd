@echo off
if exist "%~dp0parser-canary.exe" exit /b 2
call "C:\Program Files\Microsoft Visual Studio\18\Community\Common7\Tools\VsDevCmd.bat" -arch=x64 >nul
if errorlevel 1 exit /b %errorlevel%
cl /nologo /EHsc /std:c++17 /O2 /MD /I"C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\official\local-compat-bundle\e03i-live-key-source\common" /I"C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\official\local-compat-bundle\e03i-live-key-source\ggml\include" /I"C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\official\local-compat-bundle\e03i-live-key-source\vendor" "%~dp0parser-canary.cpp" "C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\official\local-compat-bundle\e03i-live-key-source\common\json.cpp" "C:\Users\Ayric\Documents\ChatGPT\Gemma 4 31B harness comp\official\local-compat-bundle\e03i-live-key-build\ggml\src\Release\ggml-base.lib" /Fe:"%~dp0parser-canary.exe"
exit /b %errorlevel%
