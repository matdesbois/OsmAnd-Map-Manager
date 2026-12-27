"""Types du domaine : cartes locales, cartes distantes, plan de mise à jour."""

from dataclasses import dataclass
from enum import Enum


class MapStatus(Enum):
    UP_TO_DATE = "up_to_date"
    UPDATE_AVAILABLE = "update_available"
    UNMATCHED = "unmatched"


@dataclass(frozen=True)
class RemoteMap:
    """Entrée catalogue d'une carte standard."""

    catalog_name: str
    key: str
    content_size: int
    date: str | None = None
    container_size: int | None = None
    timestamp_ms: int | None = None


@dataclass(frozen=True)
class LocalMap:
    """Carte déjà présente sur le téléphone."""

    filename: str
    key: str
    size_bytes: int


@dataclass(frozen=True)
class UpdateProposal:
    local: LocalMap
    remote: RemoteMap | None
    status: MapStatus

    @property
    def needs_update(self) -> bool:
        return self.status is MapStatus.UPDATE_AVAILABLE


@dataclass(frozen=True)
class UpdatePlan:
    """Cartes déjà présentes, classées selon la taille locale vs contentSize."""

    proposals: tuple[UpdateProposal, ...]
    installable: tuple[RemoteMap, ...] = ()

    @property
    def updates(self) -> tuple[UpdateProposal, ...]:
        return tuple(item for item in self.proposals if item.needs_update)

    @property
    def up_to_date(self) -> tuple[UpdateProposal, ...]:
        return tuple(
            item for item in self.proposals if item.status is MapStatus.UP_TO_DATE
        )

    @property
    def unmatched(self) -> tuple[UpdateProposal, ...]:
        return tuple(
            item for item in self.proposals if item.status is MapStatus.UNMATCHED
        )
