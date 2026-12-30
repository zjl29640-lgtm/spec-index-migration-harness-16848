"""Typed errors shared by the service layer and the HTTP adapter.

Every failure that can cross a process boundary is expressed as an
IndexServiceError carrying a stable machine readable code, an HTTP status
and a human readable message. Internal helpers raise these types instead
of bare strings so the HTTP layer can map them without guessing, and the
offline pipeline can assert on codes rather than message text.
Mapping policy: validation failures answer 400, missing documents and
routes answer 404, dependency outages answer 503, and anything
unexpected answers 500 with the original message preserved for logs.
Callers should branch on the stable code field rather than parsing the
message, which may gain detail without breaking the contract.
"""

from __future__ import annotations


class IndexServiceError(Exception):
    """Base class for errors that are safe to report to a caller."""

    code = "index_service_error"
    http_status = 500

    def __init__(self, message, code=None, http_status=None):
        super().__init__(message)
        self.message = str(message)
        if code is not None:
            self.code = code
        if http_status is not None:
            self.http_status = int(http_status)

    def to_payload(self):
        return {"error": {"code": self.code, "message": self.message}}


class ValidationError(IndexServiceError):
    code = "validation_error"
    http_status = 400


class NotFoundError(IndexServiceError):
    code = "not_found"
    http_status = 404


class DependencyError(IndexServiceError):
    code = "dependency_unavailable"
    http_status = 503


class MigrationError(IndexServiceError):
    code = "migration_error"
    http_status = 422


def error_payload(exc):
    """Convert any exception into the wire payload and status pair."""
    if isinstance(exc, IndexServiceError):
        return exc.http_status, exc.to_payload()
    if isinstance(exc, ValueError):
        wrapped = ValidationError(str(exc))
        return wrapped.http_status, wrapped.to_payload()
    if isinstance(exc, KeyError):
        wrapped = NotFoundError("missing key: %s" % (exc.args[0] if exc.args else ""))
        return wrapped.http_status, wrapped.to_payload()
    wrapped = IndexServiceError("internal error: %s" % exc)
    return wrapped.http_status, wrapped.to_payload()


def require(condition, message):
    """Raise ValidationError with message when condition is false."""
    if not condition:
        raise ValidationError(message)
    return True


def describe(exc):
    """Short one line description used in audit events."""
    if isinstance(exc, IndexServiceError):
        return "%s: %s" % (exc.code, exc.message)
    return "%s: %s" % (type(exc).__name__, exc)
