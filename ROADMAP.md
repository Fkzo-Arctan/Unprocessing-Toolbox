# Roadmap — exploration, not commitments

## Next: consolidate QGrandPrix

- Reproduce the integration suite under supported QGIS releases and validate Windows/Linux interactive rendering, audio and clean shutdown.
- Improve frame pacing and measure the native 3D path against the compatibility path on comparable scenes.
- Harden circuit creation and malformed GeoPackage recovery; separate session UI, lifecycle and telemetry responsibilities.
- Add reproducible test circuits, document known geometry/style constraints, and review controls and ergonomics.

## Platform

- Stabilize the Game SDK and provide a standalone example game package with explicit compatibility tests.
- Document data ownership, layer lifecycle, input routing and safe teardown for third-party developers.
- Consider translation catalogs for UI localization and improve developer onboarding.

## Experiments

Explore additional types of GIS games: navigation and orientation, educational geography, time-based scenarios, or other real-time 3D interactions. None of these is shipped in version 0.1. The aim is to evaluate how far native QGIS capabilities can be pushed before a specialized engine becomes necessary.
