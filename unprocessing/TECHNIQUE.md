# Architecture d’UNPROCESSING

Le [Game SDK](SDK.md) contient le contrat public. Le gestionnaire découvre les jeux intégrés et les points d’entrée de paquets Python installés dans l’environnement QGIS. QGrandPrix fournit sa préparation de course et sa session depuis le module Racing. Le Core regroupe les utilitaires SIG, les entrées et les traitements de scène.

## Chaussée et franchissements

La génération échantillonne le MNT ou MNS dans le SCR métrique de la course. Le coût d’un tracé tient compte de la pente, des dévers et de la hauteur à franchir sur toute la largeur. Le générateur compare des placements et des échelles dans l’emprise choisie.

Pour la chaussée, les cellules qui intersectent le tracé et les accotements imposent une cote minimale à partir du maximum local du MNS. Cette cote tient compte des échantillons voisins utilisés par le tuilage raster. Deux passes sur chaque axe propagent ces cotes en limitant la pente. Une moyenne pondérée lisse les changements d’inclinaison. Le pas d’altitude de chaque axe est borné à `0,12 / √2` fois le pas horizontal. La pente de chaque triangle est donc inférieure ou égale à 12 %. Le terrain de décor conserve la grille du MNS. Les gardes au sol les plus importantes produisent des ouvrages dans des couches PolygonZ.

Les pièces de chaussée et d’accotement sont planes. Un index spatial retrouve les pièces situées au contact des quatre roues et donne leur altitude exacte sur les géométries générées. Le même profil place les marquages et le portique. Les garde-corps entrent dans le calcul des collisions. La caméra lit la chaussée et le relief pour dégager la ligne de vue.

## Reprise d’un circuit

Les circuits sont reconnus par leur GeoPackage et les noms de tables. Le lanceur retrouve les couches enregistrées dans le projet par leur source, indépendamment du nom affiché ou de l’emplacement dans l’arborescence. L’axe, le terrain jouable et les collisions utilisent les entités des couches retrouvées. La reprise complète la composition avec les couches requises absentes. Le manifeste conserve l’identifiant des records et les métriques du profil.

## Conduite et collisions

La physique avance à 60 Hz. La vitesse plafonne à 22 m/s sur la piste et à 30 m/s en turbo. Le test de collision échantillonne chaque déplacement à intervalles de 25 cm au maximum. Il interroge les index des glissières, des garde-corps, des troncs et des bâtiments avec une marge de 66 cm. L’impact interrompt le déplacement et donne un bref recul pour dégager le kart.

La chaussée et les accotements sont détectés sur les couches du circuit. La sortie déclenche le retour au dernier secteur validé après 0,85 s ou immédiatement si le kart se trouve à plus de 4 m au-delà de la demi-largeur nominale. Le chrono de course inclut la sortie et le retour.

## Durée de vie des couches et SCR

La trace signalée se produit dans QFieldSync lorsqu’il consulte une couche déjà détruite. La 0.4.0 pouvait fermer sa session et retirer son kart du registre QGIS au signal de changement de SCR. La 0.5.0 sépare complètement ce cycle du registre projet. L’empreinte vectorielle du kart, son maillage et ses ressources privées appartiennent à la session. À partir de la 0.7, un GeoTIFF auxiliaire peut être conservé dans le projet pour la vue native. La carte 2D affiche l’empreinte à l’aide de bandes géoréférencées et le kart reste mobile dans la scène native.

Le changement du SCR d’affichage reconstruit uniquement la transformation vers le canevas 2D. La course, les géométries GeoPackage et la scène 3D continuent dans le SCR métrique du circuit. Les couches persistantes du circuit sont conservées lors de la fermeture normale d’une session. Lorsqu’une couche est supprimée par QGIS, la scène libère d’abord sa référence de rendu.

## Scène et styles

La scène prend les couches de décor qui ont un nœud effectivement visible dans le groupe du circuit. La synchronisation inclut les nouvelles couches dès leur arrivée dans ce groupe, même si l’ordre de rendu personnalisé doit encore être actualisé. Une symbologie native est proposée une seule fois à une couche vectorielle de décor qui en est dépourvue. Un style 3D importé dont le renderer a perdu sa référence à la couche est cloné et réassocié à cette couche. L’emprise de lecture suit les décors du circuit dans le SCR métrique du jeu.

Les modifications de couleur 2D et d’opacité prises en charge s’appliquent à des copies privées des renderers. Les modifications explicites des matériaux 3D reprennent priorité. Les couleurs catégorisées d’un matériau polygonal simple sont traduites en règles de rendu 3D. Un nouveau style de polygones ou un matériau d’opacité différente peut déclencher une recréation de l’objet de couche par QGIS.

Le mode filaire masque les faces des symboles polygonaux et active leurs arêtes sans changer les styles du projet. Les rasters, les modèles ponctuels et les autres types de rendu conservent leur rendu natif. QGIS ne fournit pas de commande PyQGIS unique pour passer toute la scène 3D dans ce mode.

Le mode vectoriel affiche **GP · Terrain**. Le placage raster et les altitudes relatives utilisent les tuiles natives. Un thème du projet choisit les rasters visibles lorsque le placage est actif. Lorsque seul le décor utilise les tuiles, le thème prend le fond 2D de **GP · Terrain**. Une couche auxiliaire référence le même GeoPackage et fournit la symbologie 2D au moteur de textures.

Pendant la course, les étiquettes flottantes reprennent le champ ou l’expression, les règles, le format et les réglages de chevauchement et de quantité QGIS. Leurs ancrages tiennent compte des Z, de l’extrusion et du MNT sélectionné. La projection utilise les matrices de la caméra native. Les textes sont dessinés sur une superposition transparente aux entrées, avec les ancrages et les images de texte en cache. Pour les modèles 3D chargés depuis un fichier, l’ancrage utilise la position du symbole. Quand le canevas 2D applique une plage temporelle, le filtre QGIS s’applique au rendu 3D et aux étiquettes flottantes.

Le relief échantillonné est conservé dans un GeoTIFF utilisé par `QgsDemTerrainSettings`. Une vue rouverte au terrain plat par défaut adopte ce MNT dès que le décor en a besoin. Le jeu mémorise les changements explicites de source effectués dans la vue et **MNT du circuit** sélectionne le GeoTIFF de la course. Une couche entièrement hors de l’emprise du MNT utilise une copie privée de son renderer en mode absolu pour l’aperçu des symboles relatifs. Le rendu natif est repris lorsque l’emprise du MNT intersecte celle de la couche ; une intersection ne garantit pas une couverture complète ni l’absence de NoData. QGIS enregistre le thème, la référence du MNT, les couches de décor et le cadrage avec le projet. Une nouvelle course réutilise la vue du circuit.

## Affichage dynamique

La pose métrique sert au kart 2D et 3D. Le maillage 3D garde sa géométrie source lorsqu’une transformation Qt3D compatible est détectée. La liaison repose sur l’ajout repéré d’une seule couche privée et sur la propriété de matrice de l’entité Qt3D. La mise à jour par couche reste disponible si la structure Qt3D change. Le compteur FPS dans la fenêtre est celui de QGIS. Les diagnostics du jeu distinguent transformations, reconstructions et travaux en attente.

QGIS 4 peut masquer une tuile 3D en se fondant sur sa position d’origine. Un réancrage du maillage privé autour du kart recalcule ces limites lorsqu’il se déplace de plus de 4,5 m horizontalement ou de 1,25 m verticalement. Les poses intermédiaires utilisent la transformation Qt3D.

Le compte à rebours superpose un affichage Qt à la vue native. Il avance avec l’horloge de jeu et se fige en pause. Le signal de départ active la physique et le chrono, avec un son distinct joué par la sortie Qt Multimedia.

## Vérification

Les essais graphiques ci-dessous sont ceux rapportés dans la documentation de l’archive de développement 0.10.0 d’origine (version publique 0.1) ; ils ne constituent pas une nouvelle validation de ce paquet.

- 21 tests unitaires et 14 méthodes de test PyQGIS. Le paquet inclut les sources de ces tests. Les 21 tests unitaires ont été réexécutés avec succès pendant la préparation de cette édition ; PyQGIS n’était pas disponible dans cet environnement.
- Validation sous Linux avec QGIS 3.44.16 / Qt 5 et QGIS 4.2.3 / Qt 6. Les essais dans la vue native utilisent le GeoPackage `Arbres-test_3D` et contrôlent les matériaux, le déplacement de ses couches hors du groupe puis leur retour, la reprise du terrain et 48 étiquettes à l’écran. Un test applique aussi un maximum de 12 depuis l’étiquetage de la couche.
- Le test SDK charge un point d’entrée externe et vérifie le cycle de vie d’un jeu sans dépendance à Racing.
- Le son utilise la sortie par défaut de Qt Multimedia. Les WAV sont des PCM mono générés pour QGrandPrix. La machine de test graphique ne possède pas de sortie audio physique.

Depuis le dossier `unprocessing`, lance `python -m unittest discover -s tests -v`. Pour les intégrations, exécute `python -m unprocessing.tests.qgis_integration -v` depuis le dossier parent avec un Python fourni par QGIS.
