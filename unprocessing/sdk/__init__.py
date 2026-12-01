from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Protocol, TYPE_CHECKING

if TYPE_CHECKING:
    from qgis.core import QgsProject
    from qgis.gui import QgisInterface

SDK_VERSION = 1
ENTRY_POINT_GROUP = 'unprocessing.games'


class GameSession(Protocol):
    def start(self) -> None: ...
    def show(self) -> None: ...
    def stop(self) -> None: ...


@dataclass(frozen=True)
class GameContext:
    iface: QgisInterface
    project: QgsProject
    launch: Callable[[GameSession], None]
    stopped: Callable[[GameSession], None]
    is_running: Callable[[], bool]


@dataclass(frozen=True)
class GameAction:
    label: str
    run: Callable[[], None]


@dataclass(frozen=True)
class GameSpec:
    id: str
    title: str
    description: str
    actions: tuple[GameAction, ...]
    cancel_pending: Callable[[], None] | None = None
    api_version: int = SDK_VERSION
