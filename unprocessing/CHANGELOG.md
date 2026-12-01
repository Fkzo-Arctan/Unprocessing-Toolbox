# UNPROCESSING 0.1 expérimentale

Première version publique, issue de la version de développement 0.10.0. Les versions antérieures ci-dessous sont des jalons internes, pas des versions publiques successives.

- Ajout et retrait du décor par le groupe QGrandPrix. Les couches sorties du groupe quittent la scène et l’étiquetage flottant.
- Initialisation du MNT du circuit à l’arrivée du premier décor en altitude relative dans une vue rouverte au terrain plat par défaut. Les choix explicites du terrain sont mémorisés.
- Cadrage de la couche de décor sélectionnée, indication de sa distance au circuit et aperçu des couches relatives situées hors de l’emprise du MNT.
- Commande **Étiquettes flottantes** indépendante du réglage natif des étiquettes QGIS. Suppression du plafond de 32 textes et reprise des réglages d’étiquetage des couches.

# UNPROCESSING 0.9.0 expérimentale

- Étiquettes au-dessus des objets dans la vue de course, avec le texte et le style QGIS. La projection suit la caméra et l’altitude du décor.
- Association des styles 3D importés à leur couche. Les houppiers, troncs et branches PolygonZ du GeoPackage de test apparaissent avec leurs matériaux d’origine.
- Conservation du terrain choisi dans la vue 3D. **Réglages → MNT du circuit** rétablit le relief du circuit pour le décor en altitude relative.

# UNPROCESSING 0.8.0 expérimentale

- Ajout et modification en direct du décor dans la scène native. QGrandPrix reprend les symbologies 3D existantes et propose une symbologie de base pour les nouvelles couches vectorielles cochées dans le groupe du circuit.
- Mise à jour de la scène suivant la visibilité des groupes et l’ordre des couches. L’emprise de la vue s’étend pour inclure les nouveaux décors du circuit.
- Étiquettes QGIS au sol en option, y compris sans placage raster. Les couches vectorielles temporelles suivent les images du Contrôleur temporel pendant la course.
- Compte à rebours **1 → 2 → 3 → START !** et bips réglables. La première accélération l’amorce. Le kart et le chrono commencent au signal.

# UNPROCESSING 0.7.0 expérimentale

- Retour de GP · Terrain lorsque le placage raster est désactivé. Fond issu de la symbologie du terrain GP quand le décor dépend d’altitudes relatives.
- Vue 3D native conservée après la course. Réouverture depuis le menu QGIS, sauvegarde dans le projet et réutilisation à la prochaine partie.
- Accélérations, freinage et direction plus vifs. Vitesse de 79 km/h sur la piste et 108 km/h en turbo.
- Collisions testées le long du déplacement. Retour automatique au dernier secteur validé après une sortie de piste.

# UNPROCESSING 0.6.0 expérimentale

- Génération sur MNT ou MNS accidenté avec recherche de tracé, chaussée à pente limitée, ponts et garde-corps. La pose du kart suit la chaussée en 3D et la caméra tient aussi compte du relief du décor.
- Reprise dans le lanceur des circuits déjà présents dans l’arborescence. Réutilisation des couches, des styles, des géométries éditées et des records.
- Core géographique indépendant, Game SDK versionné et Game Manager. Découverte des paquets tiers via le point d’entrée Python `unprocessing.games`. Le code, les contrôles et les sons de QGrandPrix sont regroupés dans Racing.

# UNPROCESSING 0.5.0 expérimentale

- Sélecteur de jeux extensible avec QGrandPrix et accès direct à la démonstration.
- Changement de SCR en cours de jeu. Empreinte du kart, maillage et MNT de rendu sortis du registre des couches du projet.
- Groupe de circuit organisé en Piste, Décor, Relief et repères. Synchronisation de la scène avec les couches visibles ayant un renderer 3D.
- Placage raster natif sur le relief du circuit. Prise en compte des altitudes relatives au terrain.
- Mise à jour à chaud des couleurs, de l’opacité et des propriétés 3D compatibles. Mode filaire des polygones et du kart activable avec I.
- Commandes visibles, compteur FPS dans la vue native, historique des dix meilleurs tours et reprise de l’ancien meilleur temps.
- Moteur réactif à la vitesse et musique de fond originaux, avec commandes séparées.

# UNPROCESSING 0.4.0 expérimentale

- Déplacement du maillage natif du kart par transformation Qt3D lorsque la structure de scène le permet. Repli automatique par couche QGIS et réglage pour forcer ce mode.
- Kart redessiné avec châssis, roues et jantes, pilote et moteur. Empreinte 2D native plus légère. Relevé du terrain sous les quatre roues pour l’inclinaison 3D.
- Vibreurs rouges et blancs, lignes de rive, flèches sur les turbos, damier noir et blanc, portique et cimes facettées dans les nouveaux circuits.
- Caméra de poursuite adaptée à la vitesse, avec anticipation du virage et dégagement par rapport au relief. Direction progressive, freinage et reprise de vitesse ajustés.
- Secteurs obligatoires dans le sens de la course et replacement au dernier secteur validé. Tableau de bord en français, suivi de tour et réglages de performance.
- Démonstration accessible depuis le lanceur. Lecture des GeoPackages de la 0.3.0.

# UNPROCESSING 0.3.0 expérimentale

- Dessin polygonal avec aperçu en cours de saisie, annulation et retrait du dernier sommet. Rectangle et sélection des entités conservés. Aperçu de la piste avant création, avec nouvelle graine sur la même emprise.
- Six profils de tracé, dont un tirage déterministe par graine. Sur les emprises difficiles, le générateur peut choisir un tracé qui suit le contour intérieur.
- Groupe ajouté en tête de l’arborescence et couches principales activées au lancement. Zoom calculé dans le SCR réel du canevas 2D. Le SCR du projet est conservé même quand le circuit fournit les premières couches.
- Commandes consommées sur les surfaces de jeu. Le mode caméra libre restitue les commandes de navigation dans la vue 3D. Suivi 2D activable avec F.
- Caméra de poursuite recalculée à partir d’un point de visée devant le kart et six modes de vue. Lissage temporel de la position et du cap.
- Réapparition au dernier quart de circuit validé.
- Kart natif en une couche mémoire et quatre entités stables. Roues cylindriques à dix facettes, carrosserie, siège et moteur. Le châssis suit le plan estimé à partir des quatre contacts au sol.
- Simulation à 60 pas/s. Pose interpolée, rafraîchissement 2D demandé à 20 Hz et cibles 3D de 10 à 120 Hz, automatique et expérimentale. Une seule invalidation de couche par pose 3D soumise. La file de jobs et le temps de présentation de la scène régulent les soumissions.
- Réduction des artefacts d’éclairage en évitant les faces 3D dupliquées et en normalisant les contours des surfaces générées.
- Dock de course compact et diagnostics facultatifs. Les GeoPackages de schéma 2 restent compatibles.
