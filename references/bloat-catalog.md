# Package catalog

[packages.txt](packages.txt) is the package catalog. Each UTF-8 data row has four tab-separated fields: classification, identifier, manufacturer, and description. The required header is `# android-optimize-packages-v1`. Blank lines and full-line comments are allowed.

| Classification | Meaning |
|---|---|
| `1` | Review candidate |
| `2` | Optional feature |
| `P` | Protected |
| `R` | Review-only literal discovery token |

Manufacturer is a lowercase manufacturer string or `any`. Match the device manufacturer and verify that each exact package is an enabled system package for user 0. Confirm identity and purpose against evidence for the device's OEM and build. Discovery searches enabled system packages for literal lowercase substrings; results are informational and exclude exact catalog entries. Protected entries override discovery. A catalog entry never authorizes a change. Protected roles and owner-identified dependencies override any candidate classification.

`com.sec.spp.push` provides Samsung service notifications, `com.samsung.android.privacydashboard` relates to permission usage, and `com.samsung.android.da.daagent` is associated with Dual Messenger. Protect these by default; exact behavior varies by build. Configuration policy, cloud services, security components, widgets, and device-management integrations may have dependencies that are not apparent from package names. Apparent telemetry or memory use does not establish that disabling a package is safe. Treat uncertain purpose or dependencies as protected.
