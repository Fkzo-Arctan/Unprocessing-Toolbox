# Audit de préparation à la publication — 0.1

Date de préparation : 1er décembre 2026. Source : archive `UNPROCESSING_0.10.0.zip` (renommée 0.1 pour la publication) fournie par l'auteur. Objectif : rendre le prototype lisible et publiable sans refonte fonctionnelle non demandée.

## Périmètre et méthode

- Inventaire de l'archive : 54 fichiers, dont 42 fichiers Python (5 565 lignes à l'origine), cinq fichiers WAV et un SVG.
- Analyse statique de tous les modules Python, des imports, du contrat SDK, des chemins de persistance et des suites de tests ; lecture ciblée de la boucle, du rendu natif, du profil routier, des collisions, des étiquettes et du cycle de vie.
- Suppression de 24 commentaires Python et de 50 docstrings, sans supprimer les chaînes utilisées par l'interface, les expressions QGIS, les couleurs hexadécimales ni les ressources. Les explications ont été transférées ou conservées dans la documentation.
- Suppression de quatre imports non utilisés (`QgsRectangle`, `QPointF`, `QgsPointXY`, `math` dans un test). Simplification d'une double gestion imbriquée de `QgsCsException` dans `GrandPrix.draw_marker` ; la tentative de masquage du marqueur reste effectuée une fois au lieu d'être répétée si elle échoue.
- Conservation de la structure `core` / `sdk` / `games/racing`, des identifiants de couches, du format GeoPackage et des ressources sonores. Pas de changement de physique ou d'interface intentionnel.

## Lecture par sous-système

| Sous-système | Points solides | Risques / travaux ultérieurs |
| --- | --- | --- |
| Lanceur et SDK | Contrat v1, gestion d'une session, découverte intégrée et externe. | Un paquet tiers s'exécute avec les permissions de QGIS ; pas de sandbox. |
| SCR et relief | SCR local azimutal équidistant, terrain triangulé, requêtes raster transformées. | Hypothèses sur les unités verticales, couverture et densité de grille ; valider les métadonnées d'un GeoPackage modifié. |
| Générateur et chaussée | Graine, recherche de tracé, tests d'emprise, profil borné et ouvrages. | Coût CPU et blocage potentiel du thread graphique ; limites sur grandes emprises. |
| Physique et collisions | Pas fixe, tests sans QGIS, secteurs ordonnés et collisions échantillonnées. | Recherche du plus proche segment linéaire en nombre de segments ; index de collision à reconstruire après édition ; décor libre non collisionnable. |
| Persistance | Tables `gp_*`, styles et manifeste SQLite, records locaux. | Création multi-étapes non atomique au niveau du circuit complet : une erreur peut laisser un GeoPackage partiel. Pas de mécanisme de réparation de manifeste corrompu. |
| Rendu 3D natif | Voie accélérée Qt3D et repli par couche, copies privées des styles, scène réutilisable. | Dépendance aux détails internes Qt3D, à SIP et aux API QGIS, dont les noms de menu ; tests par version indispensables. |
| Synchronisation et session | Signaux QGIS, minuteurs, déconnexion, préservation de la vue. | `session.py` concentre beaucoup de responsabilités ; surveiller l'arrêt partiel, suppression de couches et rechargement du projet. |
| Étiquettes et temporalité | Projection via caméra native, cache de textes, filtre temporel et règles QGIS. | Pas de test de profondeur face aux objets 3D ; fenêtres transparentes dépendantes du gestionnaire de fenêtres ; styles non exhaustifs. |
| Audio | Assets PCM locaux et Qt Multimedia optionnel. | Son réel et droits des assets à confirmer avant diffusion. |

## Validation effectuée

| Contrôle | Résultat |
| --- | --- |
| Analyse syntaxique Python / compilation | Réussie sur les 42 fichiers Python du plugin. |
| Suite autonome avant nettoyage | 21 tests réussis. |
| Suite autonome après nettoyage | 21 tests réussis. |
| Suite PyQGIS | 14 méthodes présentes ; non exécutées ici : module `qgis` absent. |
| Interface QGIS 3D, Qt5/Qt6 et audio | Non testée dans cet environnement. |
| Contrôle d'archive | Dossier racine `unprocessing/`, métadonnées et assets présents ; pas de cache Python livré. |

La documentation de l'archive initiale rapporte une validation graphique sous Linux avec QGIS 3.44.16 et 4.2.3, notamment avec un GeoPackage `Arbres-test_3D`, non fourni dans le ZIP. Cette déclaration est historique et n'a pas été reproduite ici. Aucun FPS mesuré ni validation Windows ne sont revendiqués.

## Avant une publication officielle

Tester la démo, un circuit sur MNT, les changements de SCR, l'ajout/retrait de décor, les étiquettes, les données temporelles, l'enregistrement/réouverture et l'arrêt du jeu sur une installation QGIS réelle. Les métadonnées et la GPL v3 ont été harmonisées pour la publication 0.1. Vérifier les droits de redistribution des sons et de l’icône. Voir `PUBLICATION.md`.

## Mise à jour pour la publication 0.1

La version publique 0.1 reprend le code nettoyé de la version de travail 0.10.0. Les captures documentaires proviennent de la vidéo de démonstration fournie par l’auteur ; elles ne constituent pas une recette exhaustive. Les fonds géographiques et les éléments d’interface identifiants ont été exclus.
