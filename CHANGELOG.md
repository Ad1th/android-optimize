# Changelog

## Unreleased

### Breaking changes

- Remove legacy broad restore modes in favor of snapshot-specific restoration.

### Added

- Add audit, snapshot, apply, and restore scripts, a shared package catalog, device preflight, journaled changes, fake-ADB tests, and CI.

### Changed

- Use an audit-first workflow with explicit authorization and protected package classifications.
- One device-owner consent covers read-only inspection of storage totals, memory, packages, widgets, and settings. Private content and each change, copy destination, deletion list, compilation, and refresh-rate change require separate approval.
- Classify nine Samsung and Google diagnostic or discovery packages as review candidates and `com.google.android.adservices.api` as optional. Retain the specified protected Samsung services.
- Protect the always-on VPN app and active VPN owner. When a VPN is active and its owner cannot be determined, skip packages that declare a VPN service.
- Skip refused packages and continue the run. Report `N applied, M skipped`. Record snapshot-time refusals in `snapshot.json` and apply-time refusals in `journal.jsonl`. Restore ignores both.
- Keep separately approved storage and performance tasks as guided manual procedures.

### Removed

- Remove blanket force-stop, automatic app clearing, profile-removal guidance, and unrestricted destructive cleanup.

### Known limitations

- OEM compatibility and physical-device behavior remain unverified. Recovery covers recorded configuration only. Multi-user mutations are unsupported.
