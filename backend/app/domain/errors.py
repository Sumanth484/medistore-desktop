"""Expected business errors. The API layer maps them to HTTP status codes."""


class DomainError(Exception):
    """Base class for expected business errors."""


class InvalidInputError(DomainError):
    """Input failed a business rule."""


class NotFoundError(DomainError):
    """A requested record does not exist."""


class AlreadyInitializedError(DomainError):
    """The shop already has an owner account."""


class DuplicateUsernameError(DomainError):
    """Another account uses this username."""


class InvalidCredentialsError(DomainError):
    """Wrong username or password."""


class AccountDisabledError(DomainError):
    """The account is disabled."""


class AccountLockedError(DomainError):
    """The account is locked after failed logins."""


class SessionInvalidError(DomainError):
    """The session token is missing, revoked or expired."""


class SessionLockedError(DomainError):
    """The session is locked after idle time."""


class PermissionDeniedError(DomainError):
    """The signed-in user does not hold the needed permission."""


class PrinterNotConfiguredError(DomainError):
    """No invoice printer queue is selected in settings."""


class PrinterQueueUnavailableError(DomainError):
    """The configured Windows printer queue cannot be used."""


class PrinterOfflineError(DomainError):
    """The printer reports a state that stops printing."""


class PrintSubmissionError(DomainError):
    """Windows spooler did not accept the print job."""
