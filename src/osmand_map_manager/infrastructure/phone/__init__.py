"""Stockage téléphone : fake mémoire et adaptateur MTP en lecture."""

from osmand_map_manager.infrastructure.phone.memory import InMemoryPhoneStorage
from osmand_map_manager.infrastructure.phone.mtp import MtpPhoneStorage, PhoneStorageError

__all__ = ["InMemoryPhoneStorage", "MtpPhoneStorage", "PhoneStorageError"]
