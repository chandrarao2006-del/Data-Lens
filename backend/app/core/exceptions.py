from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class DataLensError(Exception):
    """Base application exception with user-friendly message and HTTP status."""

    def __init__(self, message: str, status_code: int = 400, code: str = "bad_request"):
        self.message = message
        self.status_code = status_code
        self.code = code
        super().__init__(message)


class SessionAuthError(DataLensError):
    """Raised when the httpOnly session cookie is missing, invalid, or expired."""

    def __init__(self, message: str = "Invalid or missing session."):
        super().__init__(message=message, status_code=401, code="session_unauthorized")


def register_exception_handlers(app: FastAPI) -> None:
    """Register clean JSON error handlers so internal tracebacks never leak to UI."""

    @app.exception_handler(DataLensError)
    async def datalens_error_handler(_request: Request, exc: DataLensError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(_request: Request, _exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_error",
                    "message": "Something went wrong while processing your request. Please try again.",
                }
            },
        )
