"""Application exception types."""


class ServiceNotConfiguredError(RuntimeError):
    """Raised when an external service is required but not configured."""
