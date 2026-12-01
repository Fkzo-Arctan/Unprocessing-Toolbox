# UNPROCESSING 0.1 — Guide utilisateur

UNPROCESSING accueille des jeux qui utilisent les données et le rendu natif de QGIS. **QGrandPrix** est le jeu de kart inclus. Le [Game SDK](SDK.md) permet d’ajouter des jeux Python indépendants.

## Installation et premier départ

1. Dans **Extensions → Installer/Gérer les extensions → Installer depuis un ZIP**, sélectionne `UNPROCESSING_0.1.zip`.
2. Ouvre **UNPROCESSING**, sélectionne **QGrandPrix** dans la ligne **Jeu** et clique sur **Jouer la démonstration**. Le circuit de démo est créé dans le profil QGIS au premier lancement.
3. Clique dans la vue 3D puis accélère avec **Z**, **W** ou **↑** pour lancer le compte à rebours **1 → 2 → 3 → START !**. Le kart et le chrono démarrent au signal. Le compteur **fps** est dans le bandeau natif de la vue. Le panneau **QGrandPrix** affiche le tour, le chrono, les commandes et les options de scène.
4. Franchis les secteurs dans l’ordre et dans le sens de la course pendant trois tours. **Records** affiche les dix meilleurs temps de ce circuit. Les temps sont conservés dans le profil QGIS.

Le kart atteint **79 km/h** sur la piste et **108 km/h** avec un turbo. Un choc contre une glissière, un garde-corps, un tronc ou un stand casse la vitesse. Les vibreurs et accotements font partie du circuit. Si le kart roule au-delà pendant **0,85 s** ou s’écarte trop de la piste, il revient au dernier secteur validé. Le chrono continue pendant le retour.

| Touches | Action |
| --- | --- |
| Z / W / ↑ | Accélérer |
| S / ↓ | Freiner ou reculer |
| Q / A / ← et D / → | Tourner |
| Espace | Déraper |
| C | Changer de caméra |
| R | Repartir du dernier secteur validé |
| Échap | Pause |
| F | Suivre le kart sur la carte 2D |
| I | Basculer le filaire |
| M | Activer ou couper la musique |
| H | Ouvrir les commandes |

**Moteur**, **Musique** et **Bips du départ** se règlent séparément. Le moteur change avec la vitesse. La musique est une boucle de synthétiseur décrite dans le paquet initial comme originale et créée pour QGrandPrix. Les WAV sont dans `games/racing/assets/audio/`, dont `tour-de-piste.wav`. Le jeu utilise la sortie audio de Qt Multimedia.

## Reprendre un circuit du projet

1. Quitte la course pour modifier le circuit dans QGIS. Tu peux renommer ou déplacer ses couches, modifier les géométries, changer les styles et ajouter du décor.
2. Dans **UNPROCESSING → QGrandPrix**, clique sur **Reprendre un circuit du projet**. Si plusieurs circuits sont présents, le sélecteur propose en premier lieu celui de la couche active.
3. QGrandPrix réutilise les couches et leurs styles, recharge le tracé et les collisions depuis les géométries en mémoire et retrouve les records. Les altitudes de la piste et des accotements reprennent celles de leurs géométries PolygonZ sur les nouveaux circuits. Enregistre le projet et les modifications de la couche si tu souhaites les conserver au prochain démarrage de QGIS.

Pour les couches du circuit, la 3D reprend aussi les changements de couleur 2D et d’opacité pris en charge après une première session en 0.6. Les matériaux 3D modifiés explicitement gardent la priorité. **Ouvrir un circuit GeoPackage** sert également à charger un fichier depuis le disque.

## Composer le circuit et le décor

1. Charge ton MNT ou ton MNS dans QGIS. Dans **Créer un circuit**, dessine une emprise ou utilise un polygone sélectionné, puis choisis la source d’altitude. Le jeu peut aussi fabriquer un relief.
2. En dessin polygonal, le clic gauche ajoute un sommet, **Retour arrière** retire le dernier et le clic droit valide. **Échap** annule. Sur un relief accidenté, le générateur compare plusieurs placements puis limite à 12 % la pente de la chaussée. Il ajoute des couches **Tabliers**, **Garde-corps** et **Piles** dans les secteurs surélevés. L’aperçu indique la pente maximale calculée et la longueur en ouvrage. Choisis un nouveau GeoPackage ou essaie une autre graine.
3. Glisse une couche cochée dans le groupe du circuit, directement ou dans un sous-groupe comme **Piste** ou **Décor**. La scène reprend sa symbologie 3D existante, y compris les styles enregistrés dans le GeoPackage. Si tu décoches la couche ou que tu la déplaces hors du groupe, QGrandPrix retire le décor et ses étiquettes de la scène. Si la couche vectorielle arrive sans symbologie 3D, le jeu lui donne un rendu de base que tu peux modifier dans les propriétés QGIS.
4. Coche **Placage raster** pour draper les rasters visibles sur le terrain de la course. Quand tu décoches l’option, **GP · Terrain** reprend le fond de la scène. Si le décor a besoin du MNT pour ses altitudes relatives, les tuiles 3D reprennent le style 2D de **GP · Terrain**. La case de visibilité du terrain dans l’arborescence s’applique aux deux modes.
5. Tu peux modifier la visibilité, les entités et la symbologie dans QGIS pendant la course. Pour recalculer les collisions et la chaussée, relance la course ; après édition de l’axe, quitte puis reprends le circuit. Les nouveaux décors libres ne deviennent pas automatiquement des obstacles. Les matériaux Phong suivent les changements de couleur 2D compatibles. Les matériaux spécialisés conservent leurs réglages.
6. **Filaire** trace les contours et arêtes des polygones 3D, kart compris. Le terrain raster reste visible. Les modèles et autres types de couche conservent leur rendu natif.
7. **Réglages → Enregistrer les styles** sauvegarde les styles des couches du circuit dans le GeoPackage. Enregistre le projet QGIS pour conserver les autres couches, leur disposition et leurs styles.

### Altitude du décor

Dans **Propriétés de la couche → Vue 3D → Restriction d’altitude**, QGIS propose trois modes.

- **Absolu** utilise les Z de la géométrie comme cotes dans la scène. Les couches générées de la chaussée utilisent ce mode.
- **Relatif** ajoute les Z de la géométrie à l’altitude du terrain configuré dans la vue 3D. C’est le réglage de `houppiers_3d` et `troncs_branches_3d` dans le GeoPackage de test.
- **Terrain** prend l’altitude du sol comme base et applique la hauteur ou le décalage défini par le symbole.

Lors de la reprise d’une ancienne vue au terrain plat par défaut, le premier décor en altitude relative active le MNT du circuit. Les choix explicites de terrain faits pendant la course sont mémorisés avec la vue. **Réglages → MNT du circuit** rétablit le relief échantillonné. Pour masquer l’image aérienne, décoche **Placage raster**.

Glisser une couche dans le groupe du circuit l’intègre à ses coordonnées d’origine. Pour vérifier son emplacement, sélectionne-la dans QGIS puis clique sur **Réglages → Cadrer le décor**. La caméra libre centre la vue sur la couche et indique sa distance au circuit. Si une couche en altitude relative est entièrement hors de l’emprise du MNT, QGrandPrix affiche un aperçu aux Z du fichier pendant la course. Pour la poser sur le relief, sélectionne un MNT qui la couvre dans la configuration de la vue 3D.

### Étiquettes et données temporelles

L’option QGIS **Afficher les étiquettes** dans la configuration de la vue 3D inclut les étiquettes cartographiques dans la texture du terrain. Dans le panneau **QGrandPrix**, active **Étiquettes flottantes** pour afficher les libellés au-dessus des objets, face à la caméra.

Le jeu affiche les textes qui tiennent dans le cadre. Les propriétés **Étiquettes** de la couche déterminent le texte, le style, les chevauchements autorisés et la limite éventuelle définie dans QGIS. Les facettes adjacentes d’un même objet PolygonZ peuvent partager un libellé. Par exemple, l’expression `'Arbre ' || "id"` sur la couche des houppiers nomme les deux arbres du GeoPackage de test.

Pour afficher des positions successives ou des objets datés, configure **Propriétés de la couche → Temporel**, puis lance le **Contrôleur temporel** de la carte QGIS. Pendant la partie, la scène suit les images du contrôleur pour ces entités et leurs étiquettes.

## Retrouver la vue après la course

**Quitter la course** laisse la vue 3D à disposition pour naviguer dans QGIS. Les étiquettes flottantes appartiennent à la session QGrandPrix. Si tu fermes la fenêtre 3D, rouvre-la via **Vue → Vue 3D → QGrandPrix · nom du circuit**. Enregistre le projet QGIS après la course pour conserver la vue et sa caméra.

Lorsque le placage ou un décor en altitude relative utilise le MNT du jeu, QGrandPrix enregistre une copie échantillonnée et ajoute **GP · MNT de la vue 3D** dans l’arborescence. Si tu déplaces le projet, emporte aussi le GeoTIFF `*.relief-3d-*.tif` référencé par cette couche. Il est créé à côté du GeoPackage ou dans le profil QGIS si le dossier du circuit est en lecture seule.

La carte 2D suit le SCR d’affichage de QGIS. La scène de jeu et la physique gardent le SCR métrique du circuit. La vue conservée s’appuie sur les couches du projet et le kart appartient à la session.

## Compatibilité et tests

Les GeoPackages de QGrandPrix 0.3.0 à 0.5.0 s’ouvrent avec **Ouvrir un circuit GeoPackage** ou **Reprendre un circuit du projet**. La génération du nouveau profil passe par **Créer un circuit**. Les records des premiers parcours sont repris quand le chemin enregistré dans le profil correspond encore au circuit.

La documentation initiale rapporte des essais sous Linux avec QGIS 3.44.16 et 4.2.3. Les 21 tests Python autonomes ont été rejoués pour la préparation du dépôt. Les tests PyQGIS et la vérification graphique restent à rejouer. La validation couvre l’ajout et le retrait des arbres PolygonZ du GeoPackage de test, la reprise d’une vue existante avec décoration en altitude relative, le rétablissement du MNT et l’affichage simultané de 48 étiquettes sans chevauchement.

- [Changelog](CHANGELOG.md)
- [Architecture et validation](TECHNIQUE.md)
- [Protocole de mesure 3D](BENCHMARK.md)

## Limites du prototype

Emprise maximale de 5 km sur chaque axe. Les altitudes doivent être exprimées en mètres et le raster doit couvrir le rectangle englobant. La grille est sous-échantillonnée si nécessaire. Le rendu 3D dépend de QGIS, des pilotes graphiques et de la complexité des couches. Les étiquettes flottantes ne constituent pas un moteur complet d’occlusion 3D. L’interface de jeu est principalement en français. Aucune garantie de simulation d’ingénierie ou de réalisme physique.
