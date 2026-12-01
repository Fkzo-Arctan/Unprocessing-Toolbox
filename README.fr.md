# UNPROCESSING-TOOLBOX — La boîte à outils ludique de QGIS

**QGrandPrix · Une preuve de concept jouable**  
Version expérimentale 0.1 · [English](README.md) · [ArcTan°](https://arctan.fr/)

Et si l'on utilisait un SIG comme support de développement de jeux ? UNPROCESSING est une expérimentation qui détourne les fonctionnalités de QGIS pour produire des applications interactives et ludiques. Le premier jeu, QGrandPrix, s'inspire notamment de SuperTuxKart sans en reprendre le moteur ni nécessiter son installation.

L'objectif n'est pas de rivaliser avec un moteur de jeu spécialisé, mais d'explorer les possibilités offertes par les données géographiques, les traitements spatiaux, la 3D native de QGIS et les outils de représentation. Une carte devient un terrain de jeu ; les couches du projet deviennent des éléments modifiables du décor.

## QGrandPrix en images

![Course dans la vue 3D native de QGIS](docs/images/qgrandprix-race.png)

*Course sur un circuit généré procéduralement, dans la vue 3D native de QGIS.*

![Circuit généré et arborescence QGIS](docs/images/qgrandprix-circuit.png)

*Circuit 2D et couches éditables : montage de captures, sans le contexte géographique.*

| Grille de départ et compte à rebours | Variante de style néon |
| --- | --- |
| ![Grille de départ](docs/images/qgrandprix-start.png) | ![Style néon](docs/images/qgrandprix-neon.png) |

Captures réelles extraites de la démonstration, recadrées pour la publication. Les fonds géographiques, coordonnées et couches étrangères au jeu ont été exclus. Voir les [notes sur les captures](docs/images/README.md).

## Fonctionnalités

- Génération procédurale de circuits à partir d'une emprise dessinée ou d'entités polygonales sélectionnées, avec six choix de tracé et une graine.
- Utilisation de MNT/MNS ou d'un relief synthétique, dans un SCR métrique local ; calcul d'une chaussée adaptée au relief et génération éventuelle d'ouvrages.
- Course dans la vue 3D native de QGIS, six caméras, marqueur 2D, trois tours, secteurs, turbos et records locaux.
- Circuits stockés en GeoPackage, réutilisables, modifiables et enrichissables depuis l'arborescence QGIS ; placage raster, styles et étiquettes flottantes.
- Architecture modulaire et Game SDK versionné permettant d'ajouter d'autres jeux indépendants.

## Installer et essayer

QGIS 3.44 ou 4.x avec le rendu 3D natif. L'archive initiale rapporte des essais avec QGIS 3.44.16 et 4.2.3 sous Linux ; la compatibilité des autres versions et systèmes doit être vérifiée.

Télécharge le ZIP de la release une fois publiée, ou génère-le via `python scripts/build_plugin.py`. Dans QGIS : **Extensions → Installer/Gérer les extensions → Installer depuis un ZIP**. Ouvre UNPROCESSING, sélectionne QGrandPrix, puis **Jouer la démonstration**. Clique dans la vue 3D et accélère avec Z, W ou la flèche haute pour démarrer.

## Documentation

[Documentation complète — Wiki GitHub](https://github.com/Fkzo-Arctan/Unprocessing-Toolbox/wiki)

| Document | Contenu |
| --- | --- |
| [Guide utilisateur](unprocessing/README.md) | Commandes, création, édition, décor, relief et sauvegarde. |
| [Architecture technique](unprocessing/TECHNIQUE.md) | SCR, géométrie, physique, rendu natif, styles, étiquettes. |
| [SDK](unprocessing/SDK.md) | Contrat public et exemple de jeu indépendant. |
| [Benchmark](unprocessing/BENCHMARK.md) | Protocole de comparaison des modes de rendu. |
| [Limites](docs/LIMITATIONS.md) | Ce que le prototype ne garantit pas. |
| [Audit](docs/AUDIT.md) | Nettoyage, contrôles et risques techniques. |
| [Changelog](unprocessing/CHANGELOG.md) | Évolutions depuis la 0.3.0. |
| [Contribuer](CONTRIBUTING.md) | Signaler un problème ou proposer un module. |
| [Feuille de route](ROADMAP.md) | Pistes de développement, sans engagement. |

**Statut : preuve de concept expérimentale.** Les 21 tests autonomes ont été exécutés avec succès lors de la préparation du dépôt. Les 14 tests PyQGIS et les essais interactifs restent à rejouer dans un environnement QGIS. Aucun objectif de FPS ou de compatibilité universelle n'est annoncé.

## Licence

Le code est placé sous GNU GPL v3 (`GPL-3.0-only`). Voir [LICENSE](LICENSE) et [NOTICE](NOTICE). Les droits de redistribution des ressources sont à vérifier conformément à [l’inventaire des ressources](unprocessing/ASSET_RIGHTS.md).

Développé par ArcTan°. Aucune affiliation avec QGIS ou SuperTuxKart n’est revendiquée.
