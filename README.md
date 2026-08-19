# GMod VRAM Buster

Safe, automatic texture-memory optimization for Garry's Mod on Windows 10/11 x64.

**Documentation:** [Русское руководство](docs/README_RU.md) · [CLI](docs/CLI_RU.md) · [Configuration](docs/CONFIGURATION_RU.md) · [Troubleshooting](docs/TROUBLESHOOTING_RU.md) · [FAQ](docs/FAQ_RU.md)

VRAM Buster reads installed Workshop and server-cache GMA archives, classifies VTF files through their VMT references, downsizes only textures that exceed a conservative quality budget, and deploys reversible loose-file overrides. Steam content is never modified.

The default profile targets 4 GB GPUs at 1080p. It is designed for VRAM exhaustion and texture-streaming stalls, not for CPU-bound NPC simulation.

## What it protects

- first-person weapons, viewmodels, arms and hands;
- HUD, GUI and spawn-menu textures;
- animated, procedural, render-target and HDR textures;
- unidentified shader inputs;
- textures already within the safe size floor;
- user-created loose files and conflicting addon paths.

World weapons and NPC/world models remain eligible. If a texture is shared between a first-person VMT and a world model, protection wins and the shared texture is skipped.

## Quality policy

| Classified role | Maximum dimension |
| --- | ---: |
| Character/face/hair diffuse | 2048 |
| Other world diffuse | 1024 |
| Normal map | 1024 |
| Large exponent/specular mask | 512 |
| Unknown | skipped |

Files below the applicable limit are copied zero times: they are not decoded, resized or recompressed.

Every produced VTF is decoded again before deployment. VRAM Buster verifies the VTF version, format, flags, dimensions, frame/mipmap structure, alpha presence and alpha coverage. It also records sampled PSNR/SSIM diagnostics in `latest-run.json`. A failed check leaves the original Workshop texture active.

See [docs/QUALITY.md](docs/QUALITY.md) for the exact trade-offs and limitations.

## Install

Download `GModVRAMBuster.exe` and run it. With no command-line arguments it performs the complete customer flow automatically:

1. finds Steam and Garry's Mod on registered libraries and common locations on every mounted drive;
2. remembers the validated game location in `install.json`;
3. downloads VTFEdit Reloaded/VTFCmd 2.1.10 and verifies the pinned archive SHA-256;
4. installs itself and its embedded background monitor under `%LOCALAPPDATA%`;
5. scans and optimizes eligible textures in the foreground while showing real progress;
6. enables the monitor for the current Windows user only after the foreground pass succeeds.

No administrator rights and no Python installation are required. Close Garry's Mod before an optimization or restore pass.

The same console window shows a branded header, the current operation, exact percentage and a green progress bar. This is terminal output from the single CLI executable, not a GUI or a separate launcher. Redirected output automatically drops ANSI colors and uses compact 10% milestones for clean logs.

For an existing pre-1.0 installation, the legacy `%LOCALAPPDATA%\GModVRAMOptimizer` database is retained so deployed overrides remain reversible after the rename.

## CLI

```text
GModVRAMBuster.exe setup
GModVRAMBuster.exe run
GModVRAMBuster.exe scan
GModVRAMBuster.exe optimize
GModVRAMBuster.exe optimize --source-id workshop:2974028969
GModVRAMBuster.exe status --all
GModVRAMBuster.exe restore
GModVRAMBuster.exe uninstall-monitor
GModVRAMBuster.exe --gmod-root "D:\SteamLibrary\steamapps\common\GarrysMod" scan
```

Reports and logs are stored under `%LOCALAPPDATA%\GModVRAMBuster` (or the retained legacy directory after an upgrade):

- `reports/latest-scan.json` — classification and projected savings;
- `reports/latest-run.json` — hashes, dimensions and decoded quality diagnostics;
- `logs/gpu-telemetry.csv` — dedicated/shared GPU memory sampled while GMod runs;
- `logs/cli.log` — rotating full foreground diagnostics, path conflicts and tracebacks;
- `logs/monitor.log` — rotating automation log.

`restore` disables automation and removes only files whose SHA-256 still matches the managed database. Modified or foreign loose files are left untouched.

## What it does not do

VRAM Buster does not merge meshes, batch Source draw calls, change NPC AI, remove corpses or alter physics. A scene can be CPU/draw-call bound even with free VRAM. NPC throttling would require a separate server-side Lua addon and would change gameplay behavior; it is intentionally outside version 1.0.

## Development

Requirements for contributors: Windows 10/11 x64, Python 3.13 and PowerShell.

```powershell
$env:PYTHONPATH = Join-Path $PWD 'src'
python -m unittest discover -s tests -v
.\scripts\build.ps1
```

The build produces one distributable EXE plus its SHA-256 file. GitHub Actions repeats the unit tests, build and artifact smoke test on `windows-2022`.

Architecture and release details:

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- [docs/ALGORITHM_RU.md](docs/ALGORITHM_RU.md)
- [docs/QUALITY.md](docs/QUALITY.md)
- [docs/REPORTS_RU.md](docs/REPORTS_RU.md)
- [docs/DEVELOPMENT_RU.md](docs/DEVELOPMENT_RU.md)
- [docs/SECURITY_MODEL_RU.md](docs/SECURITY_MODEL_RU.md)
- [docs/RELEASING.md](docs/RELEASING.md)
- [CONTRIBUTING.md](CONTRIBUTING.md)
- [CHANGELOG.md](CHANGELOG.md)
- [docs/ROADMAP_RU.md](docs/ROADMAP_RU.md)
- [SECURITY.md](SECURITY.md)

## Workshop and third-party content

Steam Workshop does not distribute arbitrary Windows executables as normal GMod addons. Publish VRAM Buster through GitHub Releases or another standard software channel.

Do not distribute optimized copies of third-party addon content. VRAM Buster creates local overrides from content already installed for that Steam user. VTFEdit Reloaded is downloaded separately under its own license; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
