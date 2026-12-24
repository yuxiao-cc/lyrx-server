"""
L1 Provider Registry.
"""

from typing import Dict, Tuple, Type

import httpx

from .base import BaseProvider
from .kugou import KugouProvider
from .lrclib import LrclibProvider
from .netease import NeteaseProvider
from .qq import QQMusicProvider

DEFAULT_PROVIDER_ORDER: Tuple[str, ...] = ("QQMusic", "Netease", "Kugou", "Lrclib")

PROVIDER_CLASSES: Dict[str, Type[BaseProvider]] = {
    "QQMusic": QQMusicProvider,
    "Netease": NeteaseProvider,
    "Kugou": KugouProvider,
    "Lrclib": LrclibProvider,
}


def create_providers(
    client: httpx.AsyncClient,
    user_agent: str = "LyrX/2.0",
) -> Dict[str, BaseProvider]:
    """Instantiate all registered providers sharing one injected httpx.AsyncClient."""
    return {
        name: cls(client=client, user_agent=user_agent)
        for name, cls in PROVIDER_CLASSES.items()
    }


__all__ = [
    "BaseProvider",
    "QQMusicProvider",
    "NeteaseProvider",
    "KugouProvider",
    "LrclibProvider",
    "DEFAULT_PROVIDER_ORDER",
    "PROVIDER_CLASSES",
    "create_providers",
]
