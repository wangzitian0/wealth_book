"""The one error body: `{error_id, detail, request_id}`."""

from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from infra2_sdk.telemetry import current_request_id
from starlette.exceptions import HTTPException

from wealth_book.money import InvalidCurrencyError
from wealth_book.platform import errors

_STATUS = {
    errors.NotFound: (404, "not_found"),
    errors.Conflict: (409, "conflict"),
    errors.Invalid: (422, "unprocessable_entity"),
    errors.TooLarge: (413, "content_too_large"),
    errors.Unavailable: (503, "service_unavailable"),
    errors.NotBuilt: (501, "not_implemented"),
}


def _body(status: int, error_id: str, detail: Any, headers: dict[str, str] | None = None) -> JSONResponse:
    content = {"error_id": error_id, "detail": detail, "request_id": current_request_id()}
    return JSONResponse(content, status_code=status, headers=headers)


def install(app: FastAPI) -> None:
    @app.exception_handler(errors.AppError)
    async def app_error(request: Request, error: errors.AppError) -> JSONResponse:
        status, error_id = _STATUS[type(error)]
        return _body(status, error_id, str(error), {"WWW-Authenticate": "Bearer"} if status == 401 else None)

    @app.exception_handler(InvalidCurrencyError)
    async def no_currency(request: Request, error: InvalidCurrencyError) -> JSONResponse:
        return _body(422, "unprocessable_entity", "That is not a currency code.")

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException) -> JSONResponse:
        # A status that an app error also has keeps that error's id, whatever Python calls the status.
        error_id = dict(_STATUS.values()).get(error.status_code) or HTTPStatus(error.status_code).name.lower()
        headers = error.headers
        if error.status_code == 401 and not headers:
            headers = {"WWW-Authenticate": "Bearer"}
        return _body(error.status_code, error_id, error.detail, headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
        # `input` and `ctx` echo the request: only where it is wrong, and why, goes back.
        detail = [{key: item[key] for key in ("loc", "msg", "type")} for item in error.errors()]
        for item in detail:
            if item["type"].startswith("uuid"):  # why it is no id is of no use to a person
                nowhere = item["loc"][0] == "path"
                item["msg"] = "There is nothing at this address" if nowhere else "This is not an id"
        return _body(422, "unprocessable_entity", detail)

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, error: Exception) -> JSONResponse:
        return _body(500, "internal_error", "An internal server error occurred.")
