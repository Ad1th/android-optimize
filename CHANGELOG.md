# Changelog

## Unreleased

The following describes the planned contract; script and device verification are pending.

### Breaking changes

- Remove legacy broad restore modes in favor of snapshot-specific restoration.

### Added

- Shared package catalog, device preflight, configuration snapshots, journaled changes, fake-ADB tests, and CI are planned alongside the new script interface.

### Changed

- Use an audit-first workflow with explicit authorization and protected package classifications.
- Keep separately approved storage and performance tasks as guided manual procedures.

### Removed

- Remove blanket force-stop, automatic app clearing, profile-removal guidance, and unrestricted destructive cleanup.

### Known limitations

- OEM compatibility and physical-device behavior remain unverified. Recovery covers recorded configuration only. Multi-user mutations are unsupported.
