$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
$env:PYTHONUTF8 = '1'
if (!(Test-Path tools/web/WebHost.exe)) { throw 'Run windows/prepare.ps1 first.' }
New-Item -ItemType Directory -Force build | Out-Null
python -c "from easypack.ui import application, render, LOGO; app=application(); assert render(LOGO,128,128).save('build/easypack.ico')"
if ($LASTEXITCODE) {throw 'Icon failed'}
$version = python -c "from easypack import __version__; print(__version__)"
if ($LASTEXITCODE -or $version -notmatch '^\d+\.\d+\.\d+$') {throw 'Invalid release version'}
$bundle = "dist/v$version/EasyPack"
python -m PyInstaller --noconfirm --distpath "dist/v$version" --log-level WARN windows/desktop.spec
if ($LASTEXITCODE) {throw 'PyInstaller failed'}
$dest = "$bundle/_internal"
foreach ($item in 'tools/web','examples/hello','examples/fullstack','tools/nsis-3.13/Stubs') {
    New-Item -ItemType Directory -Force "$dest/$item" | Out-Null
    Copy-Item "$item/*" "$dest/$item/" -Recurse -Force
}
foreach ($item in 'COPYING','Bin/makensis.exe','Bin/zlib1.dll','Contrib/Language files/SimpChinese.nlf') {
    $file = "tools/nsis-3.13/$item"
    New-Item -ItemType Directory -Force (Split-Path "$dest/$file") | Out-Null
    Copy-Item $file "$dest/$file" -Force
}
New-Item -ItemType Directory -Force "$dest/windows" | Out-Null
Copy-Item windows/service.py,windows/mysql_runtime.py,windows/sqlite_runtime.py,windows/service.cjs "$dest/windows"
Copy-Item LICENSE,THIRD_PARTY.md $bundle
Copy-Item licenses $bundle -Recurse -Force
$pythonRoot = python -c "import sys; print(sys.base_prefix)"
Copy-Item "$pythonRoot/LICENSE.txt" "$bundle/licenses/Python.txt"
$notices = python -c "from importlib.metadata import distribution; d=distribution('packaging'); print(*[d.locate_file(p) for p in d.files if p.name.startswith('LICENSE')],sep='\n')"
if ($LASTEXITCODE -or !$notices) { throw 'Missing packaging licenses' }
New-Item -ItemType Directory -Force "$bundle/licenses/packaging" | Out-Null
Copy-Item -LiteralPath $notices -Destination "$bundle/licenses/packaging" -Force
$test = Start-Process -FilePath "$bundle/EasyPack.exe" -WindowStyle Hidden -ArgumentList '--check-example' -Wait -PassThru
if ($test.ExitCode -ne 0) {throw 'Frozen sample failed'}
python -c "from easypack.build import Path, Plan, Target, build; from easypack import __version__; print(build(Plan(Path('$bundle').resolve(),Target('exe',Path('EasyPack.exe'),'EasyPack'),'EasyPack',__version__,Path('output'))))"
if ($LASTEXITCODE) {throw 'Installer failed'}
