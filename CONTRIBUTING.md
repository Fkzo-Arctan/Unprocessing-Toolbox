# Contributing to UNPROCESSING

French and English contributions are welcome. The project is experimental: small, reproducible changes are preferred to broad rewrites.

## Report an issue

Use the GitHub issue tracker. Include QGIS version, Qt version, OS, graphics hardware/driver if relevant, plugin version, scene mode, expected and actual results, exact reproduction steps and relevant UNPROCESSING log messages. Use a minimal synthetic dataset or a shareable GeoPackage; do not attach proprietary project data.

For performance problems, report actual QGIS FPS, target 3D cadence, physics Hz, transformations, reconstructions, pending jobs and scene contents. See the benchmark protocol.

## Submit code

1. Fork the repository or create a branch from the default branch.
2. Keep shared GIS utilities in `unprocessing/core/`, public game contracts in `sdk/`, and game-specific code inside the game package. Do not make a new game depend on `games/racing/` unless it intentionally shares racing implementation details.
3. Preserve compatibility with QGIS 3.44 and the supported QGIS 4 APIs where feasible. Import Qt via `qgis.PyQt`; explain new dependencies and compatibility fallbacks in the documentation.
4. Run the pure Python tests and the applicable PyQGIS integration tests. For 3D changes, test a real QGIS window and both rendering modes. Describe checks that were not run.
5. Update the changelog and documentation for changed behavior. Submit a focused pull request with reproduction instructions and, if useful, screenshots.

Keep code readable and use descriptive names. This release intentionally removes code comments and docstrings; design rationale and public SDK documentation belong in Markdown. Do not remove upstream legal notices from any newly introduced third-party code. Only contribute code and assets that you have the right to redistribute under the project license (GPL-3.0-only) or under explicitly documented compatible terms.
