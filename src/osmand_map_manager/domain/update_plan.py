"""Plan de mise à jour : cartes déjà présentes, taille locale vs contentSize."""

from collections.abc import Sequence

from osmand_map_manager.domain.maps import (
    LocalMap,
    MapStatus,
    RemoteMap,
    UpdatePlan,
    UpdateProposal,
)


def plan_updates(
    local_maps: Sequence[LocalMap],
    catalog: Sequence[RemoteMap],
) -> UpdatePlan:
    """Propose une mise à jour seulement si la carte est déjà là et si
    ``size_bytes`` diffère de ``contentSize``.

    La date fichier n'entre pas dans la décision. Les cartes du catalogue
    absentes du téléphone ne sont pas proposées à l'installation.
    """
    remote_by_key = {remote.key: remote for remote in catalog}
    proposals: list[UpdateProposal] = []

    for local in local_maps:
        remote = remote_by_key.get(local.key)
        if remote is None:
            status = MapStatus.UNMATCHED
        elif local.size_bytes != remote.content_size:
            status = MapStatus.UPDATE_AVAILABLE
        else:
            status = MapStatus.UP_TO_DATE
        proposals.append(UpdateProposal(local=local, remote=remote, status=status))

    return UpdatePlan(proposals=tuple(proposals))
