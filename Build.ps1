# Build the friends edition: exe (PyInstaller) then Setup.exe (Inno Setup). Output: dist\DryspacePhotoConverter_Setup_<version>.exe
# Nothing here touches SharePoint or the internal edition. Publishing to GitHub is a separate step.
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$ver = (Select-String -Path "$here\app.py" -Pattern '^VERSION = "([\d.]+)"').Matches[0].Groups[1].Value
$b = Join-Path $env:TEMP 'dspc_friends_build'
Remove-Item $b -Recurse -Force -ErrorAction SilentlyContinue
python -m PyInstaller --noconfirm --onefile --windowed --name DryspacePhotoConverter --icon "$here\icon.ico" `
  --add-data "$here\logo.png;." --add-data "$here\icon.png;." --add-data "$here\guide;guide" `
  --collect-all tkinterdnd2 --collect-all pillow_heif --collect-all pypdfium2 --collect-all pypdfium2_raw `
  --distpath "$b\dist" --workpath "$b\work" --specpath $b "$here\app.py"
if (-not (Test-Path "$here\media\Dryspace_Photo_Converter_User_Guide.mp4")) { throw 'Put Dryspace_Photo_Converter_User_Guide.mp4 in the media folder first (it is not kept in git; get it from the GitHub release).' }
New-Item -ItemType Directory -Force "$here\build", "$here\dist" | Out-Null
Copy-Item "$b\dist\DryspacePhotoConverter.exe" "$here\build\DryspacePhotoConverter.exe" -Force
$iscc = Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 6\ISCC.exe'
& $iscc "/DAppVersion=$ver" "$here\installer\DryspacePhotoConverter.iss"
Write-Host "Built dist\DryspacePhotoConverter_Setup_$ver.exe"
