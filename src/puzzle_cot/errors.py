"""FILE PURPOSE: stable, user-actionable failure categories.

The harness crosses several trust boundaries: author-created datasets,
experiment configuration, model-provider networks, model-generated JSON, and
human adjudication files. This module provides a small exception vocabulary so
the CLI can turn expected operational failures into concise messages and exit
code 2 without hiding unexpected programmer errors behind a broad catch.

``ValidationError`` means local input violated a declared contract;
``ProviderError`` means a remote or fixture model call could not produce a
usable provider response. Add new subclasses only when callers can take a
meaningfully different recovery action. Detailed domain checks should stay in
the module that understands them and raise one of these public categories.
"""


class HarnessError(Exception):
    """Base class for actionable harness failures."""


class ValidationError(HarnessError):
    """A dataset, configuration, or response failed validation."""


class ProviderError(HarnessError):
    """A model provider request failed.

    Carries optional transport metadata so the runner can distinguish
    rate-limit responses (worth long, header-guided waits) from ordinary
    transport failures (worth short exponential backoff): ``status_code`` is
    the HTTP status when one exists, and ``retry_after`` is the parsed
    Retry-After header in seconds when the provider supplied one. Both
    default to None so existing raise sites remain valid.
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retry_after = retry_after
