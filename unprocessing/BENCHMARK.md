# Mesurer le rendu de Grand Prix

1. Ouvre la démonstration ou un GeoPackage fixe. Utilise la même vue de poursuite, la même dimension de fenêtre 3D, les mêmes couches raster et les mêmes styles à chaque passage. Décoche **Filaire** pour mesurer le rendu de course habituel.
2. Ouvre **Réglages**. Note le mode affiché, les FPS et les jobs après chargement de la scène à l’arrêt.
3. Relance la course. Effectue le même trajet pendant 30 secondes, trois fois. Note les compteurs toutes les cinq secondes.
4. Si **Qt3D direct** est actif, coche **Compatibilité 3D** et répète les passages. La cible **Auto** utilise 60 Hz en mode direct et s’adapte aux FPS en mode couche. Pour isoler l’effet du mode de rendu, choisis une même cible explicite, par exemple 30 ou 60 Hz.
5. Compare les reconstructions, les jobs, la cadence physique et les FPS. Observe aussi la visibilité du kart dans les virages et sa latence par rapport à la carte 2D. Les compteurs de transformations et de reconstructions indiquent les mises à jour soumises, tandis que le compteur FPS décrit les images rendues.

| Mode | Cible | FPS | Physique Hz | Transformations/s | Reconstructions/s | Jobs | Reportées |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Qt3D direct | 30 Hz | | | | | | |
| Couche QGIS | 30 Hz | | | | | | |

En Qt3D direct, les déplacements ordinaires changent la transformation de l’objet 3D. Sur QGIS 4, quelques reconstructions servent à déplacer les limites géographiques du maillage lorsque le kart s’éloigne de son point d’ancrage. Une réinitialisation de la scène, un changement de palette ou une édition du projet peuvent aussi faire recréer la couche 3D.
