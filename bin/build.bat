@echo off
setlocal

set "BIN_DIR=%~dp0"
if "%BIN_DIR:~-1%"=="\" set "BIN_DIR=%BIN_DIR:~0,-1%"
set "TMP_DIR=%BIN_DIR%\tmp"
set "WEB_DIR=%BIN_DIR%\web"
set "EXIT_CODE=0"

if exist "%TMP_DIR%" rmdir /s /q "%TMP_DIR%"
git clone --depth 1 https://github.com/armory3d/armory "%TMP_DIR%"
if errorlevel 1 goto :fail

:: Copy amake
copy /Y "%TMP_DIR%\base\tools\bin\windows_x64\amake.exe" "%BIN_DIR%\amake.exe"
if errorlevel 1 goto :fail

:: Build ArmorPad
pushd "%TMP_DIR%\base\tools\pad"
call ..\..\make.bat --compile --embed
if errorlevel 1 (
	popd
	goto :fail
)
copy /Y "build\out\ArmorPad.exe" "%BIN_DIR%\ArmorPad.exe"
if errorlevel 1 (
	popd
	goto :fail
)
popd

:: Build ArmorBlend
pushd "%TMP_DIR%\paint"
copy /Y "%BIN_DIR%\project.c" "project.c"
if errorlevel 1 (
	popd
	goto :fail
)
if exist "%BIN_DIR%\icon.png" (
	copy /Y "%BIN_DIR%\icon.png" "icon.png"
	if errorlevel 1 (
		popd
		goto :fail
	)
)
call ..\base\make.bat --compile --embed
if errorlevel 1 (
	popd
	goto :fail
)
copy /Y "build\out\ArmorBlend.exe" "%BIN_DIR%\ArmorBlend.exe"
if errorlevel 1 (
	popd
	goto :fail
)
popd

:: Build ArmorBlend (WASM)
set "HAS_WASM=1"
where clang >nul 2>&1 || set "HAS_WASM=0"
where wasm-ld >nul 2>&1 || set "HAS_WASM=0"
where make >nul 2>&1 || set "HAS_WASM=0"
if "%HAS_WASM%"=="1" (
	pushd "%TMP_DIR%\paint"
	if exist "build" rmdir /s /q "build"
	call ..\base\make.bat --target wasm --compile --embed
	if errorlevel 1 (
		popd
		goto :fail
	)
	if not exist "%WEB_DIR%" mkdir "%WEB_DIR%"
	copy /Y "build\out\start.wasm" "%WEB_DIR%\"
	if errorlevel 1 (
		popd
		goto :fail
	)
	copy /Y "build\out\start.js" "%WEB_DIR%\"
	if errorlevel 1 (
		popd
		goto :fail
	)
	copy /Y "build\out\worker.js" "%WEB_DIR%\"
	if errorlevel 1 (
		popd
		goto :fail
	)
	copy /Y "build\out\audio_worklet.js" "%WEB_DIR%\"
	if errorlevel 1 (
		popd
		goto :fail
	)
	popd
) else (
	echo Skipping WASM build (clang, wasm-ld or make not found^)
)

goto :cleanup

:fail
set "EXIT_CODE=1"

:cleanup
if exist "%TMP_DIR%" rmdir /s /q "%TMP_DIR%"
exit /b %EXIT_CODE%
