class ServiceError(Exception):
    """An expected domain failure; the API renders it as the error envelope."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def not_found(what: str) -> ServiceError:
    # Same answer whether the row is missing or belongs to someone else.
    return ServiceError(404, "not_found", f"{what} not found.")


def idempotency_conflict(status: int) -> ServiceError:
    return ServiceError(
        status,
        "idempotency_conflict",
        "This idempotency key was already used for a different request.",
    )
