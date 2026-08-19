# Security policy

Report path traversal, unsafe overwrite/delete behavior, dependency integrity failures or archive-parser issues privately to the repository owner before public disclosure.

GMod VRAM Buster downloads only the pinned VTFEdit Reloaded archive documented in `THIRD_PARTY_NOTICES.md`. Setup verifies its SHA-256 before extraction and accepts only the required named files. No Workshop archive is uploaded or modified.

The project does not execute Lua or other code extracted from GMA files.

For the threat model and implemented trust boundaries, see [docs/SECURITY_MODEL_RU.md](docs/SECURITY_MODEL_RU.md).
