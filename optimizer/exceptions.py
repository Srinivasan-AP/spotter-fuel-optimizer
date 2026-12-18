class ApiError(Exception):
    """Domain error that maps to a clean JSON error response."""

    status = 400
    code = "bad_request"

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class LocationError(ApiError):
    status = 422
    code = "location_unresolved"


class OutOfCoverageError(ApiError):
    status = 422
    code = "outside_usa"


class RouteNotFoundError(ApiError):
    status = 422
    code = "no_route"


class ProviderTimeoutError(ApiError):
    status = 504
    code = "routing_timeout"


class ProviderUnavailableError(ApiError):
    status = 502
    code = "routing_provider_error"


class NoFeasiblePlanError(ApiError):
    status = 422
    code = "no_feasible_fuel_plan"
