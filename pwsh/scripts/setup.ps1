using namespace System.Management.Automation.Language

param([switch]$Clean)

$ErrorActionPreference = 'Stop'
$profilePath = $PROFILE.CurrentUserCurrentHost
$sourceLine = 'if (Test-Path "$HOME\.config\powershell\profile.shared.ps1") { . "$HOME\.config\powershell\profile.shared.ps1" }'

if ($Clean) {
    if (-not (Test-Path -LiteralPath $profilePath)) { return }
    $mode = [IO.FileMode]::Open
} else {
    $null = [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($profilePath))
    $mode = [IO.FileMode]::OpenOrCreate
}

# 从读取到写入只允许其他进程读取，避免重复执行时使用同一份旧内容。
try {
    $file = [IO.File]::Open($profilePath, $mode, 'ReadWrite', 'Read')
} catch [UnauthorizedAccessException] {
    # 只读配置也可检查；已有引入或无需清理时正常退出。
    $file = [IO.File]::Open($profilePath, 'Open', 'Read', 'Read')
}
try {
    $utf8 = [Text.UTF8Encoding]::new($false, $true)
    $reader = [IO.StreamReader]::new($file, $utf8, $true, 1024, $true)
    try {
        $content = $reader.ReadToEnd()
        $encoding = $reader.CurrentEncoding
    } catch [Text.DecoderFallbackException] {
        # Windows PowerShell 曾默认使用系统代码页写无 BOM 的配置。
        if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) { throw }
        [Text.Encoding]::RegisterProvider([Text.CodePagesEncodingProvider]::Instance)
        $encoding = [Text.Encoding]::GetEncoding(0, [Text.EncoderFallback]::ExceptionFallback,
            [Text.DecoderFallback]::ExceptionFallback)
        $file.Position = 0
        $legacyReader = [IO.StreamReader]::new($file, $encoding, $false, 1024, $true)
        try {
            $content = $legacyReader.ReadToEnd()
        } finally {
            $legacyReader.Dispose()
        }
    } finally {
        $reader.Dispose()
    }

    $tokens = $parseErrors = $null
    $ast = [Parser]::ParseInput($content, [ref]$tokens, [ref]$parseErrors)
    # 只识别实际的点调用；注释、说明字符串和 here-string 中的示例不算引入。
    $sharedFilePattern = '(?:^|[\\/])profile\.shared\.ps1$'
    $imports = $ast.FindAll({
        param($node)
        if ($node -isnot [CommandAst] -or $node.InvocationOperator -ne 'Dot') { return $false }
        $path = $node.CommandElements[0]
        if ($path -is [ParenExpressionAst] -and $path.Pipeline.PipelineElements.Count -eq 1) {
            $join = $path.Pipeline.PipelineElements[0]
            if ($join -is [CommandAst] -and $join.GetCommandName() -eq 'Join-Path') {
                return [bool]($join.CommandElements.Value -match $sharedFilePattern)
            }
        }
        return $path.Value -match $sharedFilePattern
    }, $true)

    if ($Clean) {
        if (-not $imports) { return }
        $edits = foreach ($import in $imports) {
            $statement = $import.Parent
            $body = $statement.Parent
            $guard = $body.Parent
            if ($guard -is [IfStatementAst] -and
                $guard.Clauses.Count -eq 1 -and -not $guard.ElseClause -and
                $body.Statements.Count -eq 1 -and $statement.PipelineElements.Count -eq 1 -and
                $guard.Clauses[0].Item1.Extent.Text -match '^\s*Test-Path\b[^|;]*[\\/]profile\.shared\.ps1\b' -and
                -not ($tokens.Where({
                    $_.Kind -eq 'Comment' -and $_.Extent.StartOffset -ge $guard.Extent.StartOffset -and
                        $_.Extent.EndOffset -le $guard.Extent.EndOffset
                }, 'First'))) {
                $statement = $guard
            }

            $extent = $statement.Extent
            $start = $extent.StartOffset - $extent.StartColumnNumber + 1
            $tail = [regex]::Match($content.Substring($extent.EndOffset), '^[^\r\n]*(?:\r\n|\r|\n|$)').Value
            $end = $extent.EndOffset + $tail.Length
            if ($content.Substring($start, $extent.StartOffset - $start).Trim() -or $tail.Trim()) {
                # 同行另有命令或注释时，只移除引入语句。
                $start = $extent.StartOffset
                $end = $extent.EndOffset
            }
            [pscustomobject]@{ Start = $start; End = $end }
        }
        foreach ($edit in ($edits | Sort-Object Start, End -Descending -Unique)) {
            $content = $content.Remove($edit.Start, $edit.End - $edit.Start)
        }
        $tokens = $updatedErrors = $null
        $null = [Parser]::ParseInput($content, [ref]$tokens, [ref]$updatedErrors)
        if ($updatedErrors -and -not $parseErrors) {
            throw "无法移除共享配置的引入语句而保留有效的本机配置：$profilePath"
        }
        $file.Position = $encoding.GetPreamble().Length
        $bytes = $encoding.GetBytes($content)
    } else {
        if ($imports) { return }
        $newline = [regex]::Match($content, '\r\n|\r|\n').Value
        if (-not $newline) { $newline = [Environment]::NewLine }
        $separator = if ($content -and $content -notmatch '[\r\n]$') { $newline } else { '' }
        $file.Position = $file.Length
        $bytes = $encoding.GetBytes($separator + $sourceLine + $newline)
    }

    $file.Write($bytes, 0, $bytes.Length)
    $file.SetLength($file.Position)
} finally {
    $file.Dispose()
}
