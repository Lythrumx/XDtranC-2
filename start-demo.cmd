@echo off
setlocal
cd /d "%~dp0"

echo [XDtranC] checking desktop dependencies...
if not exist "desktop\node_modules\electron\dist\electron.exe" (
  echo [XDtranC] installing desktop dependencies...
  call npm.cmd --prefix desktop install
  if errorlevel 1 (
    echo [XDtranC] dependency install failed.
    exit /b 1
  )
)

if not exist "D:\Cangjie\1.0.6\cangjie\bin\cjc.exe" (
  echo [XDtranC] warning: Cangjie SDK not found at D:\Cangjie\1.0.6\cangjie
  echo [XDtranC] real conversion will require CANGJIE_HOME or an installed SDK.
)

if not exist "C:\Program Files\LLVM\bin\clang++.exe" (
  echo [XDtranC] warning: clang++ was not found at C:\Program Files\LLVM\bin.
  echo [XDtranC] Clang analysis will require LLVM or a custom CLANG path.
)

if not defined CUSTOM_PROVIDER_4ROUTER_API_KEY (
  echo [XDtranC] warning: CUSTOM_PROVIDER_4ROUTER_API_KEY is not set.
  echo [XDtranC] cached demo still works; real conversion requires the key.
)

echo [XDtranC] starting Workbench...
pushd "%~dp0desktop"
call npm.cmd start -- %*
set "EXITCODE=%ERRORLEVEL%"
popd
exit /b %EXITCODE%
