"""
LyrX Exception Hierarchy.
Explicit, honest errors so upstream failures are never silently masked as no_match.
"""

from typing import Optional, Union


class LyrxError(Exception):
    """Base exception for LyrX library errors."""


class UnknownProviderError(LyrxError):
    """Raised when an unknown lyric provider name is requested."""

    def __init__(self, source: str):
        self.source = source
        super().__init__(f"Unknown lyric provider: {source}")


class ProviderUpstreamError(LyrxError):
    """Raised when an upstream music platform returns an HTTP, network, or protocol error."""

    def __init__(
        self,
        source: str,
        message: str,
        *,
        status_code: Optional[int] = None,
        upstream_code: Optional[Union[int, str]] = None,
    ):
        self.source = source
        self.status_code = status_code
        self.upstream_code = upstream_code
        parts = [f"[{source}] {message}"]
        if status_code is not None:
            parts.append(f"http={status_code}")
        if upstream_code is not None:
            parts.append(f"code={upstream_code}")
        super().__init__(" ".join(parts))
