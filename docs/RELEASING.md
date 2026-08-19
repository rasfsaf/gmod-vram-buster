# Release checklist

1. Update `VERSION`, `pyproject.toml` and `scripts/version_info.txt` together.
2. Run `python -m unittest discover -s tests -v` on Windows x64.
3. Run a real GMA conversion and inspect `latest-run.json` for zero failures and sane alpha/quality metrics.
4. Run `scripts/build.ps1`.
5. Verify `GModVRAMBuster.exe --version` and Windows file properties.
6. Test setup in a clean Windows 10 x64 VM and a Windows 11 x64 VM without Python installed.
7. Test Steam on the system drive and on a secondary Steam library.
8. Test offline behavior after VTFCmd is already installed; test a clear failure on first setup without network.
9. Test scan, optimize, automatic post-game processing and hash-safe restore.
10. Upload `GModVRAMBuster.exe` and `GModVRAMBuster.exe.sha256` to GitHub Releases.

## Version locations

Keep these values synchronized:

- `src/gmod_vram_optimizer/product.py`;
- `pyproject.toml`;
- `scripts/version_info.txt`.

If the selection policy changes, also bump the bundled profile `name`, for example `balanced-v1` → `balanced-v2`.

## Artifact verification

```powershell
.\dist\GModVRAMBuster.exe --version
Get-Item .\dist\GModVRAMBuster.exe | Select-Object -ExpandProperty VersionInfo
Get-FileHash .\dist\GModVRAMBuster.exe -Algorithm SHA256
Get-AuthenticodeSignature .\dist\GModVRAMBuster.exe
```

The PE machine must be AMD64 (`0x8664`). The ProductName must be `GMod VRAM Buster`.

## Clean-install smoke test

Use a new `--data-dir` and `setup --no-startup`. Confirm that the installed directory contains the main EXE, monitor, VTFCmd, VTFLib, DevIL, MSVC runtime DLLs and a validated `install.json`. Execute the installed EXE and VTFCmd, not only the originals in `dist`.

## Upgrade smoke test

Run setup while an older monitor is active. Setup must stop old `GModVRAMBusterMonitor.exe` and legacy `GModVRAMMonitor.exe` processes before replacing binaries, remove the legacy Run value and start exactly one PyInstaller monitor instance (which may appear as bootloader parent + child).

## Signing

The current development build is not Authenticode-signed. Windows SmartScreen can warn about a new unsigned binary. A public release should be signed with a trusted code-signing certificate before publishing; the same signed artifact must then be hashed and uploaded. Do not document SmartScreen bypasses as an installation method.

## Support claim

The supported target is Windows 10/11 x64 on an x64 CPU. A successful local build is not enough to claim clean-machine compatibility; the VM checks above are required for a final public release.
