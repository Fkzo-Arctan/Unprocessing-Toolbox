# UNPROCESSING-TOOLBOX - A gaming toolbox for QGIS

**QGrandPrix · A playable geospatial proof of concept**  
Experimental release: **0.1** · [Version française](README.fr.md) · [ArcTan°](https://arctan.fr/)

[![Download v0.1](https://img.shields.io/badge/Download-v0.1-1c8f79?style=for-the-badge&logo=qgis&logoColor=white)](https://github.com/Fkzo-Arctan/Unprocessing-Toolbox/releases/tag/v0.1)
![QGIS](https://img.shields.io/badge/QGIS-3.44%2B-589632?logo=qgis&logoColor=white)
![License](https://img.shields.io/badge/License-GPLv3-blue)
![Status](https://img.shields.io/badge/Status-Experimental-orange)
![Python](https://img.shields.io/badge/Language-Python-3776AB?logo=python&logoColor=white)

What if a GIS could also be a game engine? UNPROCESSING explores the creative and educational potential of QGIS by turning real geographic data, project layers and native 3D views into interactive game worlds. Its first game, **QGrandPrix**, is a small arcade kart racer inspired by projects such as SuperTuxKart. It does not embed or require SuperTuxKart.

This is a technical experiment, not a finished game or a replacement for a dedicated engine. The emphasis is on reusing GIS capabilities: spatial reference systems, digital terrain models, geometry processing, styles, spatial indexes, time-enabled layers and the QGIS 3D renderer. The platform and the racing game are separated so that additional experiments can be developed as independent modules.

## QGrandPrix in action

![QGrandPrix racing in the native QGIS 3D view](docs/images/qgrandprix-race.png)

*Driving a procedurally generated circuit in the native QGIS 3D renderer.*

![Generated circuit and QGIS layer tree](docs/images/qgrandprix-circuit.png)

*The generated 2D circuit and its editable layer tree. Montage from the demonstration recording, with geographic context removed.*

| Starting grid and countdown | Neon style variant |
| --- | --- |
| ![Starting grid](docs/images/qgrandprix-start.png) | ![Neon circuit](docs/images/qgrandprix-neon.png) |

These are actual frames from the supplied demonstration, cropped for publication; they are not mockups. Geographic basemaps, coordinates and unrelated project content are excluded. See [capture notes](docs/images/README.md).

## What you can do

| Capability | In QGrandPrix |
| --- | --- |
| Geographic input | Draw a polygon or rectangle, or use selected polygon features. |
| Circuit creation | Generate a closed track from a seed, with configurable width and layout; use a DEM/DSM or synthetic relief. |
| 3D geometry | Generate PolygonZ track surfaces, kerbs, scenery and bridge elements where needed. |
| Native QGIS rendering | Drive in the QGIS 3D canvas, with several camera modes and a 2D map marker. |
| Editable worlds | Reopen the GeoPackage; edit the QGIS layers and styles, add visible scenery and raster draping. |
| Spatial interaction | Arcade driving, turbo pads, spatial collision queries, ordered lap gates and local lap records. |
| Extendable platform | Game SDK v1, built-in game discovery and Python entry points for external games. |

## Install and play

1. Use QGIS **3.44 or 4.x** with native 3D support. The exact versions reported as tested in the original package are 3.44.16 and 4.2.3 on Linux. Compatibility with every later version is not guaranteed.
2. Obtain `UNPROCESSING_0.1.zip` from the release (when published), or build it from this checkout: `python scripts/build_plugin.py`.
3. In QGIS, select **Plugins → Manage and Install Plugins → Install from ZIP** and choose the ZIP. Enable UNPROCESSING if needed.
4. Open UNPROCESSING, choose **QGrandPrix**, then **Jouer la démonstration**. Click the 3D view and press **W**, **Z** or **↑** to start the countdown.

The current game interface is predominantly French. No external game engine, online account or remote game server is required by the bundled game. Local sound depends on Qt Multimedia and audio availability.

| Key | Action |
| --- | --- |
| W / Z / ↑ | Accelerate |
| S / ↓ | Brake / reverse |
| A / Q / ←, D / → | Steer |
| Space | Drift |
| C | Cycle camera |
| R | Respawn at last validated sector |
| Esc | Pause |
| F | Follow on 2D map |
| I | Wireframe |
| M | Toggle music |
| H | Controls |

## Documentation

[Full documentation — GitHub Wiki](https://github.com/Fkzo-Arctan/Unprocessing-Toolbox/wiki)

- [Guide utilisateur (FR)](unprocessing/README.md) — installation, création de circuits, décor et styles.
- [Architecture technique (FR)](unprocessing/TECHNIQUE.md) — terrain, projection, physique, rendu et cycle de vie.
- [Game SDK (FR)](unprocessing/SDK.md) — public contract and example of an independent game.
- [Performance benchmark (FR)](unprocessing/BENCHMARK.md) — repeatable native 3D measurements.
- [Known limitations](docs/LIMITATIONS.md) · [Audit and validation](docs/AUDIT.md) · [Release history](unprocessing/CHANGELOG.md).
- [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Roadmap](ROADMAP.md).

## Repository layout

```text
unprocessing/                QGIS plugin folder (classFactory, metadata)
  core/                      Shared geographic and scene utilities
  sdk/                       Public game contract (v1)
  games/racing/              QGrandPrix: generation, physics, UI, native 3D
  assets/                    Plugin icon
  tests/                     Pure Python tests and PyQGIS integration suite
scripts/                     Reproducible plugin packaging
docs/                       Release documentation and validation notes
```

## Development and validation

From the repository root:

```bash
python -m compileall -q unprocessing
cd unprocessing
python -m unittest discover -s tests -v
```

The pure Python suite contains 21 tests; all passed during the source cleanup. For the 14 integration tests, return to the repository root and use the Python environment shipped with a compatible QGIS installation:

```bash
python -m unprocessing.tests.qgis_integration -v
```

The PyQGIS integration and interactive 3D/audio checks were not rerun in the cleanup environment. See the [validation notes](docs/AUDIT.md) before reporting compatibility or performance.

## License and project status

Project code is released under the GNU General Public License v3.0 (`GPL-3.0-only`). See [LICENSE](LICENSE) and [NOTICE](NOTICE). Resource provenance and redistribution checks are documented in [ASSET_RIGHTS.md](unprocessing/ASSET_RIGHTS.md).

Developed by ArcTan° as an experimental demonstration of GIS-driven game development. No affiliation with QGIS or SuperTuxKart is implied.
