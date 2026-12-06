# 复用安装脚本对配置路径、引入语句和文件编码的处理。
$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'setup.ps1') -Clean
