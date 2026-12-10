@echo off
if exist "%~dp0transport-canary.exe" exit /b 2
call "C:\Program Files\Microsoft Visual Studio\18\Community\Common7\Tools\VsDevCmd.bat" -arch=x64 >nul
if errorlevel 1 exit /b %errorlevel%
set "R3SRC=%~dp0..\..\official\local-compat-bundle\e03i-live-key-source"
set "R3BUILD=%~dp0..\..\official\local-compat-bundle\e03i-live-key-build"
cl /nologo /EHsc /std:c++17 /O2 /MD /DLLAMA_SHARED /DGGML_SHARED /I"%R3SRC%\common" /I"%R3SRC%\include" /I"%R3SRC%\ggml\include" /I"%R3SRC%\vendor" /I"%R3SRC%\tools\server" /I"%R3SRC%\tools\mtmd" "%~dp0transport-canary.cpp" "%R3BUILD%\tools\server\server-context.dir\Release\server-common.obj" "%R3BUILD%\common\Release\llama-common.lib" "%R3BUILD%\src\Release\llama.lib" "%R3BUILD%\tools\mtmd\Release\mtmd.lib" "%R3BUILD%\ggml\src\Release\ggml.lib" "%R3BUILD%\ggml\src\Release\ggml-base.lib" /Fo:"%~dp0transport-canary.obj" /Fe:"%~dp0transport-canary.exe"
exit /b %errorlevel%
