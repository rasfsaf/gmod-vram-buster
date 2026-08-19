# Architecture

```text
Steam registry / remembered path / mounted-drive candidates
                         |
                         v
              GMA discovery and parser (read-only)
                         |
              VMT reference and protection index
                         |
                  VTF policy planner
                         |
             VTFCmd resize and same-format encode
                         |
              decoded structural/alpha QA gate
                         |
                atomic loose-file override
                         |
             SQLite ownership + SHA-256 restore
```

## Safety boundaries

- GMA and Workshop files are read-only.
- Conversion and deployment are rejected while `gmod.exe` runs.
- Archive paths and deployment targets are normalized and constrained to `garrysmod/materials`.
- Existing untracked loose files are never overwritten.
- A path owned by multiple addons is skipped.
- Restore removes a managed file only if its current hash equals the recorded output hash.
- A source that changes during scanning is deferred.
- Monitor and CLI operations use process locks.

## Discovery

The discovery order is explicit `--gmod-root`, environment override, validated remembered path, Steam registry/library VDF, then common Steam locations on every mounted Windows drive. The search is deliberately bounded; it does not recursively crawl an entire disk.

The remembered path is only trusted while `<root>/garrysmod` still exists. A stale cache falls back to discovery and is replaced atomically.

## Automation

The monitor never converts files while GMod is running. During play it only records per-process dedicated/shared GPU-memory counters. When GMod closes, stable new or changed GMA files are processed incrementally.

## Packaging

PyInstaller builds a no-console monitor first and embeds it into the one-file public setup executable. Setup installs both under LocalAppData. Python is not a runtime dependency. VTFCmd is fetched separately, hash-verified and smoke-tested. The two Microsoft Visual C++ x64 runtime DLLs required by DevIL are embedded and installed privately beside VTFCmd, avoiding a system-wide prerequisite.

## Component boundaries

| Layer | Modules | Responsibility |
| --- | --- | --- |
| Platform | `config`, `platform_check`, `startup`, `processes` | Windows support, discovery, install and process state |
| Input | `discovery`, `gma`, `materials`, `vtf` | Read and normalize untrusted addon data |
| Planning | `policy`, `scanner` | Produce deterministic skip/resize decisions |
| Conversion | `converter`, `quality`, `tools` | Same-format resize and decoded QA gate |
| Persistence | `deploy`, `state` | Atomic overrides, ownership, hashes and restore |
| Orchestration | `service`, `monitor`, `cli` | User commands and incremental automation |
| Observability | `telemetry`, JSON reports, logs | Diagnostics without affecting deployment decisions |

## Source lifecycle

```text
discovered -> stable -> pending -> processing -> complete
                                      |
                                      +----------> partial
```

- `stable` is not stored; it means the GMA age exceeds `stable_age_seconds`.
- A profile-name or source-fingerprint change returns a completed source to `pending`.
- Launching GMod interrupts orchestration. The next pass can re-plan the source and replace only files whose previous hashes still match.
- Removing an addon causes managed overrides for its source to be removed during an unfiltered pass.

## Conflict model

Source resolves materials by logical path, not by addon identity. Therefore `materials/models/demo/body.vtf` in two GMA files is one runtime namespace. The persistent `source_paths` index detects this condition even when only one addon changed. VRAM Buster skips the path instead of guessing load order.

## Further documentation

- [Detailed security model](SECURITY_MODEL_RU.md)
- [Reports and database](REPORTS_RU.md)
- [Development guide](DEVELOPMENT_RU.md)
