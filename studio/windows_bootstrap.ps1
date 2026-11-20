$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$runtime = Join-Path $PSScriptRoot '.runtime'
[IO.Directory]::CreateDirectory($runtime) | Out-Null
$archive = Join-Path $runtime 'python.zip'
$release = 'https://api.nuget.org/v3-flatcontainer/python/3.12.10/python.3.12.10.nupkg'
$expected = '0EB85C2DFCCCCF1B17352DE4C397F69194035B7D37149EACC16F1147D93DE3B8'
function Test-PythonArchive {
    if (!(Test-Path -LiteralPath $archive)) { return $false }
    $hash = [Security.Cryptography.SHA256]::Create()
    $file = [IO.File]::OpenRead($archive)
    try { return [BitConverter]::ToString($hash.ComputeHash($file)).Replace('-', '') -eq $expected }
    finally { $file.Dispose(); $hash.Dispose() }
}
if (!(Test-PythonArchive)) {
    $client = New-Object Net.WebClient
    try { $client.DownloadFile($release, $archive) } finally { $client.Dispose() }
    if (!(Test-PythonArchive)) { throw 'Python download verification failed. Run setup again.' }
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$temporary = Join-Path $runtime ('python-' + [Guid]::NewGuid().ToString('N'))
[IO.Compression.ZipFile]::ExtractToDirectory($archive, $temporary)
[IO.Directory]::Move($temporary, (Join-Path $runtime 'python'))
