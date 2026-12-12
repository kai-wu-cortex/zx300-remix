# Folia lyric adaptations

Original project by chthollyphile and Folia contributors, [folia-major](https://github.com/chthollyphile/folia-major/tree/bd027692cb57c87e2a68b7260be52efc20285426/src/components/visualizer) at bd027692cb57c87e2a68b7260be52efc20285426.

The ZX300 source snapshot on cortex/foila (f52c821) supplied the timing functions from folia-text/GlowTiming.js and folia-text/TiltTiming.js, the projection reference from folia-spatial/CladdaghScene.js and the shared MIT FoliaTimeline.js parser. The new FoliaLayout.js and FoliaCarousel.qml adapt motion, layouts and backgrounds to bounded QtQuick 2.3 items. The 3D scenes use two-dimensional illustrations. See [implementation notes](../../docs/FOLIA_DEVELOP.md).

The adapted renderer and layout are distributed under [AGPL-3.0-only](LICENSE). Preserve this notice and supply corresponding source when distributing the generated sony-cloud-body.js UI. Existing components retain their individual licensing notices. No original Sony QML, upstream audio, lyrics, font or user data is bundled here.
