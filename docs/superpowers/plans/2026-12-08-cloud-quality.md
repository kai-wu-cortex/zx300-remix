# Cloud source quality implementation plan

**Goal:** Add the existing default plus the eight requested NetEase quality levels to Settings, with real FLAC playback and truthful source/output reporting.

**Architecture:** Keep QML and the C service. Persist a validated preference locally, snapshot it into each download worker, implement the first-party EAPI request described by Suxiaoqinx/Netease_url, and decode MP3/FLAC locally. No third-party account proxy. Keep current MP3 default behavior and all device transaction guards.

**Tech stack:** Qt Quick 2.3, C11, existing curl/mbedTLS, dr_flac (MIT-0).

**Spec:** User's eight identifiers are exact; add a separate default entry. Header/back affordance should be vertically aligned. Membership, per-track availability, returned quality and output transport are separate facts. Existing cached MP3 must never masquerade as newly selected lossless audio.

## Decisions

Adapt the request protocol directly in the existing worker rather than deploy the reference Python server. A remote proxy would move credentials off device, and Python would add a second device runtime. Keep the default 128 kbps route; explicit choices use EAPI level and sky's immerseType=c51. Changing quality applies to the next playback and invalidates prefetched audio without interrupting the current song. Cache metadata records requested and returned quality. FLAC is buffered completely and checksum-verified before decode in this first implementation, so the existing sparse MP3 reader cannot accidentally consume holes. UI must explain this wait.

## Tasks

- [ ] Add shared quality validation/persistence helpers and executable tests for all levels, invalid values, and old defaults.
- [ ] Add the EAPI payload/encryption integration and source metadata; test sky, denied/trial responses, unsupported formats, and byte bounds.
- [ ] Add FLAC decoding with bounded blocks, seek/pause/volume, source bit depth, and explicit transport conversion. Validate 24-bit/96 kHz fixtures and malformed files.
- [ ] Wire service preference/status and cache quality matching; test preference changes during playback, prefetch invalidation, and legacy caches.
- [ ] Add scrollable settings choices with confirmation, honest source/output details, and vertical header alignment; run Qt interaction regression.
- [ ] Cross-build, validate ABI/loader, back up changed device files, apply a guarded transaction, and verify default plus high-quality selection on device. Keep previous transactions intact.
- [ ] Update PR, CI and local report with measured results and remaining hardware/account-dependent acceptance.
