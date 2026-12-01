# Game SDK d’UNPROCESSING

Le SDK 1 expose le contrat de chargement dans `unprocessing.sdk`. Un jeu Python peut utiliser directement PyQGIS, ses canevas et le projet ouvert. Il apporte ses règles, ses commandes et ses ressources.

| Emplacement | Rôle |
| --- | --- |
| `core/` | Utilitaires de couches, de SCR, de relief, de scène et de boucle. Leur interface interne peut évoluer. |
| `sdk/` | Contrat public des jeux et version de l’API. |
| `game_manager.py` | Découverte, vérification de la version et cycle de vie des sessions. |
| `games/racing/` | QGrandPrix, y compris tracés, conduite, caméra, interface et sons. |
| `assets/` | Ressources du lanceur. Chaque jeu peut livrer ses propres ressources dans son paquet. |

## Ajouter un jeu indépendant

Dans le `pyproject.toml` du jeu, déclare une fabrique de jeu sous le groupe `unprocessing.games`. Le jeu doit être installé dans l’environnement Python utilisé par QGIS. Au prochain chargement d’UNPROCESSING, il apparaît dans la liste **Jeu**.

```toml
[project.entry-points."unprocessing.games"]
repere = "repere:creer_jeu"
```

La fabrique reçoit un `GameContext` contenant `iface`, `project` et les fonctions de session. Elle renvoie un `GameSpec` avec un identifiant unique, des libellés et les actions du jeu. La sélection appelle une action. Celle-ci peut ouvrir des réglages, construire une session, puis appeler `context.launch(session)`.

Voici un module minimal `repere.py`. Il propose de cliquer au centre de la carte ouverte et mesure l’écart en pixels sur le canevas à l’échelle de départ.

```python
import math

from qgis.core import Qgis
from qgis.gui import QgsMapToolEmitPoint
from unprocessing.sdk import GameAction, GameSpec


class Session:
    def __init__(self, context):
        self.context = context
        self.canvas = context.iface.mapCanvas()
        self.tool = None

    def start(self):
        self.previous_tool = self.canvas.mapTool()
        self.target = self.canvas.extent().center()
        self.scale = self.canvas.mapUnitsPerPixel()
        self.tool = QgsMapToolEmitPoint(self.canvas)
        self.tool.canvasClicked.connect(self.score)
        self.canvas.setMapTool(self.tool)
        self.show()

    def show(self):
        self.context.iface.messageBar().pushMessage(
            'Repère', 'Clique au centre de la carte.', level=Qgis.MessageLevel.Info, duration=5,
        )

    def score(self, point, button):
        pixels = math.hypot(point.x() - self.target.x(), point.y() - self.target.y()) / self.scale
        self.context.iface.messageBar().pushMessage(
            'Repère', f'Écart au centre {pixels:.0f} px.', level=Qgis.MessageLevel.Success, duration=5,
        )
        self.stop()

    def stop(self):
        if self.tool is not None:
            if self.canvas.mapTool() == self.tool:
                self.canvas.unsetMapTool(self.tool)
                if self.previous_tool is not None:
                    self.canvas.setMapTool(self.previous_tool)
            self.tool.deleteLater()
            self.tool = None
        self.context.stopped(self)


def creer_jeu(context):
    return GameSpec('repere', 'Repère', 'Viser le centre de la carte QGIS.',
                    (GameAction('Jouer', lambda: context.launch(Session(context))),), api_version=1)
```

## Cycle de vie

- La fabrique décrit les actions. `start()` initialise la session lorsque le joueur lance la partie. Le gestionnaire accepte une session à la fois.
- `show()` remet l’interface de jeu à disposition lorsque le joueur rappelle le lanceur. `stop()` libère les outils, connexions, minuteurs et vues du jeu. Il peut aussi être appelé après une initialisation partielle.
- Lorsque le jeu se termine de lui-même, appelle `context.stopped(self)` à la fin de `stop()`. Pour une préparation interactive hors session, fournis `GameSpec.cancel_pending` afin que le lanceur puisse l’annuler.
- Un jeu intégré expose `create_game(context)` dans son paquet sous `games/`. Un jeu tiers utilise le point d’entrée Python. Le gestionnaire signale les erreurs de chargement dans le journal **UNPROCESSING** de QGIS.
