# UNPROCESSING v0.1 — QGrandPrix

**Experimental technical proof of concept**

UNPROCESSING explores the use of QGIS as a platform for playful and educational applications. QGrandPrix demonstrates a kart race built from georeferenced layers, with procedural tracks, real or synthetic terrain, native QGIS 3D rendering, editable scenery, raster draping and local lap records.

This first public release (based on internal build 0.10.0) includes improved scene synchronization when scenery layers enter or leave the circuit group, automatic selection of the circuit DEM when needed for relative-altitude scenery, a camera action to locate selected decorations, and independent floating labels that use layer labeling settings.

## Installation

Use QGIS 3.44 or 4.x with native 3D support. Install the attached `UNPROCESSING_0.1.zip` from the plugin manager (not the automatically generated GitHub source archive). Open UNPROCESSING and choose the QGrandPrix demonstration. Focus the 3D view and press W/Z/Up.

## Status

The 21 standalone tests passed during repository cleanup. The 14 PyQGIS integration test methods and interactive checks have not been rerun in that environment. The original documentation reports Linux tests with QGIS 3.44.16 and 4.2.3. See the repository documentation for limitations and the benchmark protocol.

---

**FR — Preuve de concept technique expérimentale**

QGrandPrix transforme les couches QGIS en terrain de jeu géoréférencé : génération de circuits, relief réel ou synthétique, 3D native, décor éditable et chronos locaux. Cette première version publique (issue de la version interne 0.10.0) améliore l'intégration du décor, le choix du MNT pour les altitudes relatives, le cadrage d'une couche et les étiquettes flottantes.

Installation depuis le ZIP joint à la release, avec QGIS 3.44 ou 4.x. Les 21 tests Python autonomes sont passés ; les tests PyQGIS et graphiques doivent être rejoués. Interface principalement française. Le projet reste expérimental.

Code license: GNU GPL v3 (`GPL-3.0-only`). Screenshots are available in the repository README.
