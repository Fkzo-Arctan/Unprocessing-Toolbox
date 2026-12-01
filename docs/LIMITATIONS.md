# Limites connues de la version 0.1

## Données et génération

- L'emprise doit mesurer au plus 5 km en largeur et en hauteur. Les parcelles trop étroites ou des formes très contraintes peuvent ne pas accepter de circuit fermé. Essaie une largeur de piste moindre, une autre graine ou une emprise plus large.
- Le raster d'altitude doit couvrir le rectangle englobant, sans NoData aux échantillons, avec des cotes en mètres. Le SCR horizontal est transformé ; le plugin ne réalise pas de conversion de référentiel vertical.
- Le pas demandé (0,5 à 25 m) est une cible : la grille est réduite autour d'un budget de 10 000 cellules et d'environ 220 subdivisions par axe. Le MNT LiDAR n'est donc pas reproduit à sa résolution brute.
- La chaussée sur relief vise une pente maximale de 12 % sur le modèle calculé. Les ouvrages et les géométries restent des représentations ludiques, pas des dimensionnements d'infrastructure.

## Jeu et rendu

- Un seul jeu et une seule session active sont disponibles dans le paquet. Pas de multijoueur, d'adversaires IA ou de mode réseau implémentés.
- Les collisions utilisent les glissières, bâtiments, troncs et garde-corps du circuit. Les couches décoratives ajoutées ne sont pas automatiquement intégrées à la physique ; la visibilité d'un obstacle ne définit pas son état de collision.
- Les modifications de géométries et du tracé peuvent nécessiter un rafraîchissement des index ou une reprise du circuit. Les changements de style ne modifient pas les règles de conduite.
- Le rendu repose sur la vue native, y compris les détails internes Qt3D utilisés pour accélérer le déplacement du kart. Des changements de QGIS/Qt peuvent casser ce mode ; le mode **Compatibilité 3D** force le chemin par couche.
- Les étiquettes flottantes sont une superposition 2D de textes projetés ; le recouvrement à l'écran est géré mais le masquage par les géométries 3D n'est pas garanti. Les modèles importés et les expressions complexes peuvent demander des essais.
- Les symboles spécialisés, les styles complexes, l'affichage temporel et les couches 3D volumineuses doivent être testés au cas par cas. La cadence demandée ne correspond pas nécessairement aux FPS affichés.

## Persistance et environnement

- Les GeoPackages, styles, vues, thèmes et rasters auxiliaires sont enregistrés localement. Utiliser une copie de travail, notamment pour un projet de production.
- Les records sont propres au profil QGIS et à l'identifiant du circuit (ou à son chemin pour les anciens formats) ; ils ne sont pas exportés dans le fichier de circuit.
- La sauvegarde du projet après la course conserve la vue native et ses ressources persistantes ; les étiquettes flottantes et le kart sont liés à la session.
- Les jeux tiers sont des paquets Python exécutés dans QGIS, sans bac à sable dédié. Installer seulement des extensions de confiance.
- L'interface est principalement française. Le son requiert un backend Qt Multimedia et un périphérique compatible ; les tests autonomes ne vérifient ni le son ni la fenêtre 3D.
