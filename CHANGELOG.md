# Changelog

All notable changes to this project are documented here. The format follows Keep a Changelog principles; versions use semantic versioning.

## [Unreleased]

### Added

- Branded single-window CLI presentation with real operation stages, exact percentages and a green progress bar.
- Byte-based VTFCmd download progress with compact ANSI-free output when redirected to logs.
- Interactive console stays open until the user presses Enter; redirected and monitor runs never block for input.
- Double-click now runs the complete setup-and-optimize flow and enables the background monitor only after a successful foreground pass.
- Progress output now reports stage transitions immediately and identifies initial GMA conflict indexing instead of appearing stuck at the dependency boundary.
- Foreground runs now write rotating UTF-8 diagnostics to `cli.log`, summarize path conflicts without console spam, and wrap long fatal errors to the terminal width.
- Identical path conflicts are now deduplicated only after size, CRC, full content SHA-256 and conversion-policy equality checks, with multi-owner restore-safe lifecycle tracking.
- Customer-facing progress no longer presents safely handled shared texture paths as errors or conflicts; technical counters remain available in reports and logs.
- Windows double-click runs now wait for any key through the native console API instead of relying on PyInstaller `isatty()` behavior.

### Planned

- Clean Windows 10 and Windows 11 VM release qualification.
- Authenticode signing for public binaries.
- Additional real-addon regression corpus without redistributing third-party assets.

## [1.0.0] - 2026-08-20

### Added

- Read-only GMA parser and VMT-driven VTF classification.
- Balanced 4 GB/1080p texture policy.
- First-person weapon, viewmodel, arms and hands protection with shared-reference propagation.
- Conservative unknown/special/animated/HDR texture skips.
- Same-format VTFCmd resizing and original VTF version/flags preservation.
- Decoded structural, alpha, PSNR and SSIM quality validation.
- Atomic loose-file deployment with SQLite ownership and SHA-256 restore.
- Persistent conflict index across Workshop, server cache and local GMA sources.
- Automatic Steam/GMod discovery across registered libraries and mounted drives.
- Remembered, revalidated installation path.
- Background incremental monitor and GPU-memory telemetry.
- One-file Windows x64 setup containing the silent monitor and private MSVC runtime dependencies.
- Pinned/hash-verified VTFEdit Reloaded bootstrap.
- Windows CI, standalone smoke testing and release checksum generation.
- Russian user, operator, troubleshooting, architecture, security and developer documentation.

### Safety

- Optimization stops when GMod starts during a pass.
- Conflicting paths and unmanaged loose files are skipped.
- Restore refuses externally modified files.
- Source changes during scanning are deferred.

### Validated

- 48 unit tests.
- Real Ashley addon conversion: 13 selected VTF, zero failures and approximately 134 MiB reduction.
- Standalone install and dependency smoke test without a Python runtime prerequisite.
