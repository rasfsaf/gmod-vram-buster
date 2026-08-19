## Summary

Describe the root problem and the implemented change.

## Safety impact

- [ ] GMA remains read-only.
- [ ] Deployment remains constrained to `garrysmod/materials`.
- [ ] Unmanaged files are not overwritten.
- [ ] Restore remains SHA-256 guarded.
- [ ] First-person/shared texture protection is preserved.
- [ ] Unknown/special textures remain fail-safe.

## Verification

- [ ] Targeted regression test added.
- [ ] `python -m unittest discover -s tests -v` passes.
- [ ] `git diff --check` passes.
- [ ] Real-GMA/standalone evidence attached when applicable.
- [ ] No third-party assets, local databases, reports or build products committed.

## Documentation

List updated user/developer docs, or explain why no documentation change is required.

