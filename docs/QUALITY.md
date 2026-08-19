# Quality and compression policy

## Goal

GMod VRAM Buster reduces the resident size of unusually large addon textures while avoiding a second lossy encode for assets that are already reasonable. It does not convert every texture to one universal format.

## Selection

Classification priority is:

1. VMT parameter (`$basetexture`, `$bumpmap`, `$phongexponenttexture`, and related keys);
2. conservative filename conventions such as `_d`, `_n` and `_e`;
3. skip when the role is still unknown.

Protection is evaluated before optimization. First-person paths include `models/weapons/v_*`, `models/weapons/c_*`, `v_models`, `viewmodel`, arms and hands. VMT references propagate that protection to shared texture files.

The balanced profile keeps character diffuse maps at up to 2048, normal maps at up to 1024 and only reduces masks above the 1024 safe source floor. A selected texture retains its aspect ratio.

## Conversion

VTFCmd performs a Mitchell resize and BOX mip filtering. The original high-resolution VTF format is reused; the tool does not blanket-convert DXT1 to DXT5 or vice versa. The original VTF version and flag field are restored and verified, preserving normal-map, clamp, sampling, sRGB and LOD semantics.

This is still lossy when the original uses a lossy block format. Downscaling and recompressing DXT data cannot be mathematically lossless. The policy limits that loss by:

- never touching files at or below their cap;
- protecting close-view first-person assets;
- retaining 2048 character diffuse maps;
- refusing unclassified and special-purpose textures;
- retaining the source compression format instead of applying a more aggressive one.

## Deployment gate

Before a VTF becomes an override, VRAM Buster:

1. parses its header;
2. checks requested dimensions, source VTF version, format and flags;
3. checks frames and mipmaps;
4. decodes the result through VTFLib;
5. rejects lost alpha, lost transparency, excessive alpha-coverage drift and collapsed channels;
6. records sampled PSNR, global SSIM and alpha MAE for review;
7. hashes and atomically deploys the output.

PSNR/SSIM are diagnostics, not universal pass/fail scores. Normal maps, masks and alpha-tested hair do not correlate with human-visible quality in the same way as ordinary photographs. Structural and alpha failures are hard failures; visual metrics stay in the report for review.

## Expected visual change

- 4096→2048 character diffuse: generally small loss visible mainly at extreme close range.
- 4096→1024 world diffuse: noticeable at close inspection, usually modest at normal play distance.
- 4096→1024 normal: reduced micro-detail/specular sharpness, preserved large surface form.
- large mask→512: softer fine specular variation; silhouette and base color are unchanged.

The optimizer cannot promise identical visuals for arbitrary third-party shaders. `scan` and `restore` exist so every installation can be reviewed and reversed.

## Measured Ashley example

The production pipeline was exercised against Workshop source `2974028969`:

- 13 VTF selected, zero conversion/deployment failures;
- approximately 134 MiB of source-file size removed;
- character diffuse sampled PSNR: roughly 38.6–45.1 dB;
- diffuse global SSIM: at least 0.99 in the recorded run;
- normal-map sampled PSNR: roughly 31.3–42.2 dB;
- normal-map global SSIM: roughly 0.94–0.99;
- sampled alpha MAE: 0 for alpha-bearing selected textures;
- every deployed output hash matched `latest-run.json`.

This is a regression baseline, not a universal guarantee for other addons.

## Why no hard PSNR threshold

A hard photographic PSNR threshold would be misleading:

- normal-map RGB encodes directions rather than visible colour;
- mask contrast can be intentionally binary;
- alpha-tested hair is sensitive to coverage, not RGB similarity alone;
- resizing necessarily removes high-frequency detail, which lowers PSNR even when the result is appropriate at target resolution.

The hard gate therefore protects structure, format and alpha. PSNR/SSIM remain auditable diagnostics.
