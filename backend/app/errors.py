"""에러 형식 통일: {"error": {"code": "...", "message": "한국어 안내"}}"""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message


def not_found(what: str = "항목") -> AppError:
    # 남의 데이터도 '없음'으로 응답한다 (존재 노출 금지)
    return AppError(404, "not_found", f"{what}을(를) 찾을 수 없습니다.")


def _body(code: str, message: str, status: int) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


_HTTP_MESSAGES = {
    401: ("unauthorized", "로그인이 필요합니다."),
    403: ("forbidden", "권한이 없습니다."),
    404: ("not_found", "찾을 수 없습니다."),
    405: ("method_not_allowed", "지원하지 않는 요청 방식입니다."),
    413: ("payload_too_large", "요청이 너무 큽니다."),
}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        return _body(exc.code, exc.message, exc.status)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException):
        code, message = _HTTP_MESSAGES.get(exc.status_code, ("http_error", "요청을 처리할 수 없습니다."))
        return _body(code, message, exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError):
        # 입력값(일기 본문 등)은 응답·로그에 다시 싣지 않고 위치만 알려준다
        fields = sorted({".".join(str(p) for p in e.get("loc", ()) if p != "body") for e in exc.errors()})
        return _body("validation_error", f"입력값을 확인해 주세요: {', '.join(f for f in fields if f) or '요청 본문'}", 422)
