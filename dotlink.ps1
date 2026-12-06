#Requires -Version 5.1

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false

function Show-Usage {
    '用法：dotlink.ps1 <link|copy|unlink|setup|clean> <应用名>...'
}

function Assert-PathNames($Path, $Location) {
    foreach ($part in ($Path -split '\\')) {
        if ($part -in '', '.', '..') { continue }
        if ($part.IndexOfAny([IO.Path]::GetInvalidFileNameChars()) -ge 0 -or
            $part -match '[ .]$|^(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?: *\.|$)') {
            throw "${Location}：无效的 Windows 路径名称：$Path"
        }
    }
}

function Get-ManifestTarget($Entry, $Location) {
    $path = [Environment]::ExpandEnvironmentVariables($Entry).Replace('/', '\')
    if ($path.StartsWith('~\')) {
        if (-not $env:USERPROFILE) { throw "${Location}：未设置 USERPROFILE。" }
        $path = $env:USERPROFILE.Replace('/', '\').TrimEnd('\') + $path.Substring(1)
    }
    if ($path -match '%[^%]+%') { throw "${Location}：目标包含未展开的环境变量：$path" }
    if ($path -notmatch '^(?:[A-Za-z]:\\|\\\\[^\\]+\\[^\\]+(?:\\|$))' -or
        $path -match '^\\\\(?:[?.]\\|[^\\]+\\\.{1,2}(?:\\|$))') {
        throw "${Location}：目标须为带盘符根或 UNC 共享名的完整绝对路径：$path"
    }
    Assert-PathNames $path.Substring(2) $Location
    $full = [IO.Path]::GetFullPath($path).TrimEnd('\')
    if ($full -eq [IO.Path]::GetPathRoot($path).TrimEnd('\') -or
        $path.TrimEnd('\') -match '\\\.{1,2}$') {
        throw "${Location}：目标必须有可用的名称：$path"
    }
    return $full
}

function Get-PathAttributes($Path) {
    # GetAttributes 读取链接自己的属性，悬空链接也算已存在。
    try { return [IO.File]::GetAttributes($Path) }
    catch [IO.FileNotFoundException], [IO.DirectoryNotFoundException] { return $null }
}

function Get-LinkPath($Path) {
    $item = Get-Item -LiteralPath $Path -Force
    if ($item.LinkType -notin 'SymbolicLink', 'Junction') { return }
    $destination = [string](@($item.Target)[0])
    if (-not $destination) { return }
    $destination = $destination.Replace('/', '\')
    # Windows 可能给链接目标加上 Win32 或 NT 命名空间前缀。
    $destination = $destination -replace '^(?:\\\\\?\\|\\\?\?\\)UNC\\', '\\'
    $destination = $destination -replace '^(?:\\\\\?\\|\\\?\?\\)(?=[A-Za-z]:\\)', ''
    if ($destination -match '^(?:\\\\[?.]\\|\\\?\?\\|[A-Za-z]:(?!\\))') { return }
    if ($destination -match '^\\(?!\\)') {
        $destination = [IO.Path]::GetPathRoot($Path).TrimEnd('\') + $destination
    } elseif (-not [IO.Path]::IsPathRooted($destination)) {
        $destination = [IO.Path]::Combine([IO.Path]::GetDirectoryName($Path), $destination)
    }
    return [IO.Path]::GetFullPath($destination)
}

function Resolve-DirectoryPath($Path, [int]$LinkDepth = 0) {
    $parent = [IO.Path]::GetDirectoryName($Path)
    if (-not $parent) {
        if (-not [IO.Directory]::Exists($Path)) { throw "无法访问目录根：$Path" }
        return $Path
    }
    $parent = Resolve-DirectoryPath $parent $LinkDepth
    $path = [IO.Path]::Combine($parent, [IO.Path]::GetFileName($Path))
    $attributes = Get-PathAttributes $path
    if ($null -eq $attributes) { return $path }
    if (-not ($attributes -band [IO.FileAttributes]::Directory)) { throw "父路径不是目录：$path" }
    if ($attributes -band [IO.FileAttributes]::ReparsePoint) {
        $destination = Get-LinkPath $path
        if (-not [IO.Directory]::Exists($path)) { throw "无法访问目录链接：$path" }
        if ($destination) {
            if ($LinkDepth -ge 63) { throw "目录链接层级过深：$path" }
            return (Resolve-DirectoryPath $destination ($LinkDepth + 1))
        }
    }
    return $path
}

function Resolve-ParentPath($Path) {
    $parent = Resolve-DirectoryPath ([IO.Path]::GetDirectoryName($Path))
    return [IO.Path]::Combine($parent, [IO.Path]::GetFileName($Path))
}

function Test-LinkTo($Target, $Source, [bool]$IsDirectory, $Attributes) {
    if (-not ($Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        [bool]($Attributes -band [IO.FileAttributes]::Directory) -ne $IsDirectory) { return $false }
    $destination = Get-LinkPath $Target
    if (-not $destination) { return $false }
    $destination = $destination.TrimEnd('\')
    if ([string]::Equals($destination, $Source, 'OrdinalIgnoreCase')) { return $true }
    if (-not ([IO.File]::Exists($Target) -or [IO.Directory]::Exists($Target))) { return $false }
    if (-not [IO.Path]::GetDirectoryName($destination)) { return $false }
    return [string]::Equals((Resolve-ParentPath $destination), $Source, 'OrdinalIgnoreCase')
}

function Read-Manifest($AppDir) {
    $sections = @{}
    $section = $null
    $lineNumber = 0
    foreach ($line in [IO.File]::ReadAllLines([IO.Path]::Combine($AppDir, 'manifest'))) {
        $lineNumber++
        $entry = $line.Trim()
        $location = "$AppDir\manifest:${lineNumber}"
        if (-not $entry -or $entry.StartsWith('#')) { continue }
        if ($entry -cmatch '^\[(files|setup|clean)(\.windows)?\]$') {
            $section = $entry.Trim('[', ']')
            if (-not $sections.ContainsKey($section)) {
                $sections[$section] = [Collections.Generic.List[object]]::new()
            }
        } elseif ($entry -match '^\[.*\]$') {
            throw "${location}：未知段：$entry"
        } elseif (-not $section) {
            throw "${location}：有效条目必须位于段内。"
        } else {
            $sections[$section].Add(@{ Text = $entry; Location = $location })
        }
    }
    return $sections
}

function Move-DotlinkItem($From, $To, [bool]$IsDirectory) {
    # 精确重命名，不覆盖目标，也不会移入一个碰巧已存在的目录。
    if ($IsDirectory) { [IO.Directory]::Move($From, $To) }
    else { [IO.File]::Move($From, $To) }
}

function Remove-StagedItem($Path) {
    $attributes = Get-PathAttributes $Path
    if ($null -eq $attributes) { return }
    $isDirectory = [bool]($attributes -band [IO.FileAttributes]::Directory)
    if (-not ($attributes -band [IO.FileAttributes]::ReparsePoint)) {
        if ($isDirectory) {
            foreach ($child in [IO.Directory]::EnumerateFileSystemEntries($Path)) {
                Remove-StagedItem $child
            }
        }
        if ($attributes -band [IO.FileAttributes]::ReadOnly) {
            [IO.File]::SetAttributes($Path, ($attributes -band (-bnot [IO.FileAttributes]::ReadOnly)))
        }
    }
    if ($isDirectory) { [IO.Directory]::Delete($Path, $false) }
    else { [IO.File]::Delete($Path) }
}

function Install-Target($Operation) {
    $source = $Operation.Source
    $target = $Operation.Target
    $isDirectory = $Operation.IsDirectory
    $parent = [IO.Path]::GetDirectoryName($target)
    [void][IO.Directory]::CreateDirectory($parent)
    $stage = [IO.Path]::Combine($parent, '.dotlink.' + [guid]::NewGuid().ToString('N'))
    [void](New-Item -ItemType Directory -Path "FileSystem::$stage")
    $staged = [IO.Path]::Combine($stage, 'new')
    $backup = [IO.Path]::Combine($stage, 'link')
    $hasBackup = $false
    $installed = $false
    try {
        if ($Operation.Action -eq 'create') {
            $type = if ($isDirectory) { 'Junction' } else { 'SymbolicLink' }
            try {
                [void](New-Item -ItemType $type -Path "FileSystem::$staged" -Target $source)
            } catch {
                $cause = $_.Exception.GetBaseException()
                if (-not $isDirectory -and (
                    $_.CategoryInfo.Category -in 'PermissionDenied', 'SecurityError' -or
                    ($cause -is [ComponentModel.Win32Exception] -and $cause.NativeErrorCode -in 5, 1314))) {
                    throw "无法创建文件软链接：$target。权限不足，请开启 Windows 开发者模式，或改用 dotlink.ps1 copy。"
                }
                throw
            }
        } elseif ($isDirectory) {
            # 复制目录内的链接本身，避免跟随 Junction 或软链接递归。
            & $robocopy $Operation.SourceDirectory $staged /E /SL /SJ /DCOPY:DAT /R:0 /W:0 /NFL /NDL /NJH /NJS /NP | Out-Host
            if ($LASTEXITCODE -notin (0..7)) { throw "复制目录失败（退出状态 $LASTEXITCODE）：$source" }
        } else {
            [IO.File]::Copy($source, $staged)
        }

        $attributes = Get-PathAttributes $target
        if ($Operation.Action -eq 'replace') {
            if (-not (Test-LinkTo $target $source $isDirectory $attributes)) { throw "目标已变更：$target" }
            Move-DotlinkItem $target $backup $isDirectory
            $hasBackup = $true
        } elseif ($null -ne $attributes) {
            throw "目标已变更：$target"
        }
        Move-DotlinkItem $staged $target $isDirectory
        $installed = $true
        if ($hasBackup) {
            # 只删除暂存的链接本身；不列出或删除它的子项。
            if ($isDirectory) { [IO.Directory]::Delete($backup, $false) }
            else { [IO.File]::Delete($backup) }
            $hasBackup = $false
        }
    } catch {
        if ($hasBackup) {
            $failure = $_.Exception.Message
            try {
                if ($installed) { Move-DotlinkItem $target $staged $isDirectory }
                Move-DotlinkItem $backup $target $isDirectory
                $hasBackup = $false
            } catch {
                throw "替换目标失败：$target（$failure）。无法恢复原链接，原链接保留在 $backup：$($_.Exception.Message)"
            }
        }
        throw
    } finally {
        if (-not $hasBackup) {
            try { Remove-StagedItem $stage }
            catch { Write-Warning "无法清理暂存目录 $stage：$($_.Exception.Message)" }
        }
    }

    switch ($Operation.Action) {
        'copy' { "已复制到：$target" }
        'replace' { "已解除链接并复制到：$target" }
    }
}

function Invoke-DotlinkScript($Script) {
    $variables = @{
        DOTLINK_MODE = $mode
        DOTLINK_APP = $Script.App
        DOTLINK_APP_DIR = $Script.AppDir
        DOTLINK_REPO = $PSScriptRoot
    }
    $previous = @{}
    try {
        foreach ($name in $variables.Keys) {
            $previous[$name] = [Environment]::GetEnvironmentVariable($name)
            [Environment]::SetEnvironmentVariable($name, $variables[$name])
        }
        $arguments = $Script.Arguments
        & $Script.Runner @arguments
        if ($LASTEXITCODE -ne 0) {
            throw "$($Script.App)：脚本执行失败（退出状态 $LASTEXITCODE）：$($Script.Path)"
        }
    } finally {
        foreach ($name in $previous.Keys) {
            [Environment]::SetEnvironmentVariable($name, $previous[$name])
        }
    }
}

try {
    if ($args.Count -eq 0) { throw (Show-Usage) }
    if ($args[0] -in '-h', '--help') { Show-Usage; exit 0 }
    $mode = $args[0].ToLowerInvariant()
    if ($mode -notin 'link', 'copy', 'unlink', 'setup', 'clean') {
        throw "未知子命令：$mode（请使用 link、copy、unlink、setup 或 clean）"
    }
    if ($args.Count -eq 1) { throw (Show-Usage) }
    if ($args.Count -eq 2 -and $args[1] -in '-h', '--help') { Show-Usage; exit 0 }
    if ([IO.Path]::DirectorySeparatorChar -ne '\') { throw '请在 Windows 上运行 dotlink.ps1。' }

    $scriptSection = switch ($mode) {
        'unlink' { '' }
        'clean' { 'clean' }
        default { 'setup' }
    }
    $robocopy = [IO.Path]::Combine([Environment]::SystemDirectory, 'robocopy.exe')
    $targets = [Collections.Generic.List[object]]::new()
    $scripts = [Collections.Generic.List[object]]::new()
    $seenScripts = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    $comparison = [StringComparison]::OrdinalIgnoreCase

    # 先读取全部清单、校验路径和目标状态，再开始安装或执行脚本。
    foreach ($appArg in ($args | Select-Object -Skip 1)) {
        $app = $appArg.TrimEnd('/', '\')
        if (-not $app -or $app -eq '.' -or $app -match '[/\\]|\.\.') { throw "无效的应用名：$app" }
        Assert-PathNames $app $app
        $appDir = [IO.Path]::Combine($PSScriptRoot, $app)
        $sections = Read-Manifest $appDir

        foreach ($section in 'files', 'setup', 'clean') {
            $entries = $sections[$section]
            if ($sections.ContainsKey("$section.windows")) { $entries = $sections["$section.windows"] }
            foreach ($entry in $entries) {
                $location = $entry.Location
                $columns = @([regex]::Matches($entry.Text, '(?:\\[ \t]|[^ \t])+') |
                    ForEach-Object { $_.Value -replace '\\([ \t])', '$1' })
                $columnCount = if ($section -eq 'files') { 2 } else { 1 }
                if ($columns.Count -ne $columnCount) { throw "${location}：条目须有 $columnCount 列。" }

                $relative = $columns[0].Replace('/', '\')
                if ([IO.Path]::IsPathRooted($relative) -or $relative -match '(^|\\)\.\.(\\|$)') {
                    throw "${location}：须使用不含 .. 路径段的应用内相对路径：$relative"
                }
                Assert-PathNames $relative $location
                $source = [IO.Path]::GetFullPath([IO.Path]::Combine($appDir, $relative)).TrimEnd('\')
                if ($section -ne 'files') {
                    if (-not [IO.File]::Exists($source)) { throw "${location}：脚本文件不存在：$relative" }
                    if ($section -ne $scriptSection -or -not $seenScripts.Add("$app|$source")) { continue }
                    $runner = $source
                    $arguments = @()
                    switch ([IO.Path]::GetExtension($source)) {
                        '.ps1' {
                            $exe = if ($PSVersionTable.PSEdition -eq 'Desktop') { 'powershell.exe' } else { 'pwsh.exe' }
                            $runner = [IO.Path]::Combine($PSHOME, $exe)
                            $arguments = @('-NoProfile', '-NonInteractive', '-File', $source)
                        }
                        '.sh' {
                            $sh = Get-Command -Name sh.exe -CommandType Application -ErrorAction SilentlyContinue |
                                Select-Object -First 1
                            if (-not $sh) { throw "${location}：运行 .sh 脚本需要 PATH 中有 sh.exe。" }
                            $runner = $sh.Source
                            $arguments = @($source)
                        }
                        { $_ -in '.exe', '.com', '.cmd', '.bat' } { }
                        default { throw "${location}：Windows 无法执行此类脚本：$relative" }
                    }
                    if (-not [IO.File]::Exists($runner)) { throw "${location}：找不到脚本解释器：$runner" }
                    $scripts.Add(@{ App = $app; AppDir = $appDir; Path = $source; Runner = $runner; Arguments = $arguments })
                    continue
                }

                $isDirectory = [IO.Directory]::Exists($source)
                if (-not $isDirectory -and -not [IO.File]::Exists($source)) {
                    throw "${location}：源文件或目录不存在：$relative"
                }
                $target = Get-ManifestTarget $columns[1] $location
                if ($mode -in 'setup', 'clean') { continue }
                $manifestTarget = $target
                $target = Resolve-ParentPath $target
                $source = Resolve-ParentPath $source

                $duplicate = $false
                foreach ($other in $targets) {
                    if ($manifestTarget.StartsWith($other.ManifestTarget + '\', $comparison) -or
                        $other.ManifestTarget.StartsWith($manifestTarget + '\', $comparison)) {
                        throw "目标路径重叠：$manifestTarget、$($other.ManifestTarget)"
                    }
                    if ($target.Equals($other.Target, $comparison)) {
                        if (-not $source.Equals($other.Source, $comparison)) { throw "多个源使用同一目标：$target" }
                        $duplicate = $true
                    }
                    if ($target.StartsWith($other.Target + '\', $comparison) -or
                        $other.Target.StartsWith($target + '\', $comparison)) {
                        throw "目标路径重叠：$target、$($other.Target)"
                    }
                }
                if ($duplicate) {
                    # 同一目标经不同父目录别名出现时，仍保留写法供后续重叠检查。
                    $targets.Add(@{ Target = $target; Source = $source; ManifestTarget = $manifestTarget; Action = 'duplicate' })
                    continue
                }
                $attributes = Get-PathAttributes $target
                if ($mode -eq 'copy') {
                    if ($null -ne $attributes) { throw "$target 已存在，无法复制。" }
                    $action = 'copy'
                } elseif (Test-LinkTo $target $source $isDirectory $attributes) {
                    $action = if ($mode -eq 'link') { 'skip_link' } else { 'replace' }
                } elseif ($null -ne $attributes) {
                    throw "$target 已存在，且不是指向 $source 的 SymbolicLink 或 Junction。"
                } else {
                    $action = if ($mode -eq 'link') { 'create' } else { 'skip_missing' }
                }
                if ($isDirectory -and $action -in 'copy', 'replace' -and -not [IO.File]::Exists($robocopy)) {
                    throw "找不到目录复制工具：$robocopy"
                }
                if ($isDirectory -and $action -eq 'create' -and $source.StartsWith('\\')) {
                    throw "Junction 的源目录须位于本地卷：$source"
                }
                $sourceDirectory = $null
                if ($isDirectory -and $action -in 'create', 'copy', 'replace') {
                    $sourceDirectory = Resolve-DirectoryPath $source
                    if ($target.StartsWith($sourceDirectory + '\', $comparison)) {
                        throw "目标不能位于源目录内：$target"
                    }
                }
                $targets.Add(@{
                    Source = $source; SourceDirectory = $sourceDirectory; Target = $target
                    ManifestTarget = $manifestTarget; IsDirectory = $isDirectory; Action = $action
                })
            }
        }
    }

    foreach ($operation in $targets) {
        switch ($operation.Action) {
            'duplicate' { }
            'skip_link' { "跳过：$($operation.Target) 已指向 $($operation.Source)" }
            'skip_missing' { "跳过：$($operation.Target) 不存在。" }
            default { Install-Target $operation }
        }
    }
    foreach ($script in $scripts) { Invoke-DotlinkScript $script }
    exit 0
} catch {
    [Console]::Error.WriteLine("dotlink.ps1：$($_.Exception.Message)")
    exit 1
}
