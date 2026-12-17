# Changelog

## Unreleased

The following describes the planned contract; script and device verification are pending.

### Breaking changes

- Remove legacy broad restore modes in favor of snapshot-specific restoration.

### Added

- Shared package catalog, device preflight, configuration snapshots, journaled changes, fake-ADB tests, and CI are planned alongside the new script interface.

### Changed

- Use an audit-first workflow with explicit authorization and protected package classifications.
- One device-owner consent covers read-only inspection of storage totals, memory, packages, widgets, and settings. Private content and each change, copy destination, deletion list, compilation, and refresh-rate change require separate approval.
- Classify nine Samsung and Google diagnostic or discovery packages as review candidates and `com.google.android.adservices.api` as optional. Retain the specified protected Samsung services.
- Protect the always-on VPN app and active VPN owner without blocking unrelated changes when a VPN is active.
- Skip refused packages and continue the run. Report `N applied, M skipped`; record skips in the snapshot and ignore them during restore.
- Keep separately approved storage and performance tasks as guided manual procedures.

### Removed

- Remove blanket force-stop, automatic app clearing, profile-removal guidance, and unrestricted destructive cleanup.

### Known limitations

- OEM compatibility and physical-device behavior remain unverified. Recovery covers recorded configuration only. Multi-user mutations are unsupported.
