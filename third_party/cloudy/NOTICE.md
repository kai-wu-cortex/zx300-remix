# Cloudy stage

Adapted on 2026-12-12 from [Cloudy v1.4.2](https://github.com/nya-owo/cloudy/tree/0dee881f092f09cec473003243357486d0e70f0f) by nya-owo and contributors, licensed under the [GNU Affero General Public License v3](../folia/LICENSE). [Upstream license](https://github.com/nya-owo/cloudy/blob/v1.4.2/LICENSE).

- [ui_stage.go](https://github.com/nya-owo/cloudy/blob/v1.4.2/internal/app/ui_stage.go) supplies the seeded movement, word entrance, spring, drift and interlude behavior.
- [ui_stage_styles.go](https://github.com/nya-owo/cloudy/blob/v1.4.2/internal/app/ui_stage_styles.go) supplies the phrase, staircase, tilt and spark algorithms. [stage_test.go](https://github.com/nya-owo/cloudy/blob/v1.4.2/internal/app/stage_test.go) informs the phrase tests.
- [lyrics.go](https://github.com/nya-owo/cloudy/blob/v1.4.2/internal/lyrics/lyrics.go) supplies the timing approximation for ordinary LRC.

CloudyMotion.js and CloudyStage.qml adapt the Go implementation to ES5 and Qt Quick for the ZX300. The port uses the shared player clock and lyric text, limits active layout and particle counts, fits groups to a portrait display and omits live blur. See [device notes](../../docs/FOLIA_DEVELOP.md). Retain the notices and provide corresponding source with the combined AGPL-3.0-only UI. No Cloudy binary, media, accounts or service is included.
