# Package catalog

[packages.txt](packages.txt) is the package catalog. Each UTF-8 data row has four tab-separated fields: classification, identifier, manufacturer, and description. The required header is `# android-optimize-packages-v1`. Blank lines and full-line comments are allowed.

| Classification | Meaning |
|---|---|
| `1` | Review candidate |
| `2` | Optional feature |
| `P` | Protected |
| `R` | Review-only literal discovery token |

Manufacturer is a lowercase manufacturer string or `any`. Match the device manufacturer and verify that each exact package is an enabled system package for user 0. Confirm identity and purpose against evidence for the device's OEM and build. Discovery searches enabled system packages for literal lowercase substrings; results are informational and exclude exact catalog entries. The scripts protect catalog entries marked `P`. A catalog entry never authorizes a change. For script protections and apps the owner must identify, see [protected roles and services](adb-commands.md).

`com.sec.spp.push` provides Samsung service notifications, `com.samsung.android.privacydashboard` relates to permission usage, and `com.samsung.android.da.daagent` is associated with Dual Messenger. Protect these by default; exact behavior varies by build. Configuration policy, cloud services, security components, widgets, and device-management integrations may have dependencies that are not apparent from package names. Apparent telemetry or memory use does not establish that disabling a package is safe. Treat uncertain purpose or dependencies as protected.

The following packages are review candidates (`1`): `com.sec.android.diagmonagent`, `com.samsung.android.dqagent`, `com.samsung.android.knox.analytics.uploader`, `com.samsung.android.networkdiagnostic`, `com.samsung.attribution`, `com.mygalaxy.service`, `com.samsung.discover.sep`, `com.sec.android.app.chromecustomizations`, and `com.google.mainline.telemetry`. `com.google.android.adservices.api` is an optional feature (`2`).

`com.samsung.android.scpm`, `com.samsung.drmboost`, `com.samsung.ipservice`, and `com.samsung.android.rubin.app` remain protected, along with Samsung push, Privacy Dashboard, and Dual Messenger listed above.
