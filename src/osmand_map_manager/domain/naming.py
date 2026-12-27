"""Normalisation des noms de cartes OsmAnd.

Le catalogue publie ``France_ile-de-france_europe_2.obf.zip``. Le fichier
extrait garde souvent ``_2``. OsmAnd installe en général
``France_ile-de-france_europe.obf``. La clé de comparaison ignore le suffixe
de format et les extensions.
"""

from pathlib import PurePosixPath

# Suffixe de format observé (BINARY_MAP_VERSION). Traité comme une donnée.
MAP_FORMAT_SUFFIX = "_2"


def normalize_map_name(filename: str) -> str:
    """Retourne la clé locale sans ``.zip``, ``.obf`` ni suffixe ``_2``."""
    name = PurePosixPath(filename.strip()).name
    lowered = name.lower()
    if lowered.endswith(".zip"):
        name = name[: -len(".zip")]
        lowered = name.lower()
    if lowered.endswith(".obf"):
        name = name[: -len(".obf")]
    if name.endswith(MAP_FORMAT_SUFFIX):
        name = name[: -len(MAP_FORMAT_SUFFIX)]
    return name


def local_obf_filename(filename: str) -> str:
    """Nom attendu sur le téléphone après installation OsmAnd."""
    return f"{normalize_map_name(filename)}.obf"


def is_standard_obf_filename(filename: str) -> bool:
    """Vrai pour une carte standard ``.obf``, hors roads-only et wiki."""
    name = PurePosixPath(filename.strip()).name.lower()
    if not name.endswith(".obf"):
        return False
    if name.endswith(".road.obf") or name.endswith(".wiki.obf"):
        return False
    return True
