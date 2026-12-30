"""제주 관광 대시보드에 추가할 API 3개 (스펙 연습용, 메모리 저장)."""
import hashlib
import json
import logging
import os
import re
import secrets
import traceback
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator
from starlette.exceptions import HTTPException

KST = timezone(timedelta(hours=9))
DATA_START, DATA_END = "2020-01", "2026-10"  # 1차 프로젝트 화면의 자료 기간
PASSWORD = r"^[!-~]+$"  # 영문, 숫자, 기호만. 공백과 한글은 거절한다
YEAR_MONTH = r"^20[0-9]{2}-(0[1-9]|1[0-2])$"
LEVEL_PCT = 5  # 1차 프로젝트 기관 브리핑의 기준: 평소 하루 평균보다 +5% 이상이면 붐빔, -5% 이하면 한산
AlertLevel = Literal["붐빔", "한산"]
Category = Literal["입도객", "소비", "날씨", "지역", "관광지"]

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("jeju-api")

app = FastAPI(title="jeju-api-spec")


# ---------------------------------------------------------------- 스키마
class RequestModel(BaseModel):
    """요청용 공통 규칙: 약속하지 않은 필드는 거절하고, 글자 앞뒤 공백은 지운다."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class UserCreate(RequestModel):
    email: EmailStr
    password: SecretStr = Field(min_length=8, max_length=64, json_schema_extra={"pattern": PASSWORD})
    name: str = Field(min_length=2, max_length=20)
    organization: str = Field(min_length=2, max_length=50)

    @field_validator("password", mode="before")
    @classmethod
    def password_characters(cls, value):
        """앞뒤 공백이 지워지기 전에 검사한다. 비밀번호를 말없이 바꾸지 않기 위해서다."""
        if isinstance(value, str) and not re.fullmatch(PASSWORD, value):
            raise ValueError("허용하지 않는 글자")
        return value


class UserOut(BaseModel):
    """password, password_hash, role은 여기에 없으므로 응답에 나가지 않는다."""

    id: int
    email: EmailStr
    name: str
    organization: str
    created_at: datetime


class AlertCreate(RequestModel):
    target_month: str = Field(pattern=YEAR_MONTH)
    level: AlertLevel
    # 예측 하루 평균이 평소(최근 3년 하루 평균)보다 몇 % 이상 많으면(붐빔) 또는 적으면(한산) 알릴지
    threshold_pct: int = Field(default=LEVEL_PCT, ge=LEVEL_PCT, le=20, strict=True)


class AlertOut(BaseModel):
    id: int
    target_month: str
    level: AlertLevel
    threshold_pct: int
    created_at: datetime


class DataIssueCreate(RequestModel):
    category: Category
    year_month: str = Field(pattern=YEAR_MONTH)
    title: str = Field(min_length=5, max_length=50)
    description: str = Field(min_length=10, max_length=500)

    @field_validator("year_month")
    @classmethod
    def in_data_range(cls, value: str) -> str:
        if not DATA_START <= value <= DATA_END:
            raise ValueError("자료 기간 밖")
        return value


class DataIssueOut(BaseModel):
    id: int
    category: Category
    year_month: str
    title: str
    description: str
    status: Literal["접수", "확인 중", "해결"]
    reporter_id: int
    created_at: datetime


class ErrorOut(BaseModel):
    """모든 에러의 공통 모양."""

    code: str
    message: str
    trace_id: str


def error_docs(**codes: str) -> dict:
    """/docs에 실제 에러 모양과 code 이름을 보여 준다. 예: e401="UNAUTHORIZED"."""
    return {int(key[1:]): {"model": ErrorOut, "description": text} for key, text in codes.items()}


# ---------------------------------------------------------------- 저장소 (서버를 끄면 사라진다)
USERS: list[dict] = []
ALERTS: list[dict] = []
ISSUES: list[dict] = []
TOKENS: dict[str, int] = {}  # 토큰 → 사용자 id

# 로그인 API는 이번 범위가 아니다. 직접 시험할 때만 환경 변수로 토큰을 정한다
if demo_token := os.getenv("DEMO_TOKEN"):
    TOKENS[demo_token] = 0


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}${digest.hex()}"


def forecast_months() -> list[str]:
    """다음 달부터 3개월. 1차 프로젝트의 입도객 예측 범위와 같다."""
    now = datetime.now(KST)
    first = now.year * 12 + now.month  # 0부터 센 다음 달
    return [f"{m // 12}-{m % 12 + 1:02d}" for m in range(first, first + 3)]


# ---------------------------------------------------------------- 에러와 로그
class AppError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(code)
        self.status, self.code, self.message = status, code, message


def write_log(request: Request, status: int, code: str | None = None, detail=None) -> None:
    """입력한 값은 남기지 않는다."""
    entry = {
        "time": datetime.now(KST).isoformat(timespec="milliseconds"),
        "trace_id": request.state.trace_id,
        "method": request.method,
        "path": getattr(request.scope.get("route"), "path", "<unmatched>"),
        "status": status,
        "code": code,
        "detail": detail,
    }
    logger.info(json.dumps(entry, ensure_ascii=False))


def error_response(request: Request, status: int, code: str, message: str, detail=None, headers=None):
    write_log(request, status, code, detail)
    body = {"code": code, "message": message, "trace_id": request.state.trace_id}
    headers = {**(headers or {}), "X-Trace-Id": request.state.trace_id}
    return JSONResponse(body, status_code=status, headers=headers)


@app.middleware("http")
async def add_trace_id(request: Request, call_next):
    request.state.trace_id = uuid4().hex[:8]
    response = await call_next(request)
    if response.status_code < 400:
        write_log(request, response.status_code)
    response.headers["X-Trace-Id"] = request.state.trace_id
    return response


@app.exception_handler(AppError)
async def handle_app_error(request: Request, exc: AppError):
    headers = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else None
    return error_response(request, exc.status, exc.code, exc.message, headers=headers)


@app.exception_handler(HTTPException)
async def handle_http_error(request: Request, exc: HTTPException):
    code = HTTPStatus(exc.status_code).name
    return error_response(request, exc.status_code, code, "요청을 처리할 수 없습니다", headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def handle_validation_error(request: Request, exc: RequestValidationError):
    """FastAPI 기본 422 응답에는 입력값(비밀번호 포함)이 들어가므로 직접 만든다."""
    detail = []
    for error in exc.errors():
        loc = list(error["loc"])
        if error["type"] == "extra_forbidden":  # 모르는 필드는 이름도 입력값이다
            loc[-1] = "<unknown>"
        detail.append({"field": ".".join(map(str, loc)), "rule": error["type"]})
    return error_response(request, 422, "VALIDATION_ERROR", "입력값이 올바르지 않습니다", detail)


@app.exception_handler(Exception)
async def handle_unknown_error(request: Request, exc: Exception):
    """예상 못 한 오류. 응답에는 원인을 넣지 않고, 로그에는 종류와 위치만 남긴다."""
    where = [f"{os.path.basename(f.filename)}:{f.lineno} {f.name}" for f in traceback.extract_tb(exc.__traceback__)[-3:]]
    detail = {"error_type": type(exc).__name__, "where": where}
    return error_response(request, 500, "INTERNAL", "일시적인 오류입니다", detail)


# ---------------------------------------------------------------- 인증
bearer = HTTPBearer(auto_error=False)


def current_user_id(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> int:
    if credentials is None or credentials.credentials not in TOKENS:
        raise AppError(401, "UNAUTHORIZED", "로그인이 필요합니다")
    return TOKENS[credentials.credentials]


CurrentUserId = Annotated[int, Depends(current_user_id)]


# ---------------------------------------------------------------- API
@app.post(
    "/api/users",
    response_model=UserOut,
    status_code=201,
    summary="담당자 가입",
    responses=error_docs(e409="EMAIL_ALREADY_EXISTS", e422="VALIDATION_ERROR", e500="INTERNAL"),
)
async def create_user(body: UserCreate):
    email = body.email.lower()
    if any(user["email"] == email for user in USERS):
        raise AppError(409, "EMAIL_ALREADY_EXISTS", "이미 가입한 이메일입니다")
    user = {
        "id": len(USERS) + 1,
        "email": email,
        "password_hash": hash_password(body.password.get_secret_value()),
        "name": body.name,
        "organization": body.organization,
        "role": "staff",  # 권한은 요청에서 받지 않고 서버가 정한다
        "created_at": datetime.now(KST),
    }
    USERS.append(user)
    return user


@app.post(
    "/api/alerts",
    response_model=AlertOut,
    status_code=201,
    summary="홍보 시기 알림 등록",
    responses=error_docs(
        e401="UNAUTHORIZED",
        e409="ALERT_ALREADY_EXISTS",
        e422="VALIDATION_ERROR 또는 MONTH_NOT_IN_FORECAST",
        e500="INTERNAL",
    ),
)
async def create_alert(body: AlertCreate, user_id: CurrentUserId):
    if body.target_month not in forecast_months():
        raise AppError(422, "MONTH_NOT_IN_FORECAST", "다음 달부터 3개월 안의 달만 등록할 수 있습니다")
    key = (user_id, body.target_month, body.level, body.threshold_pct)
    if any((a["user_id"], a["target_month"], a["level"], a["threshold_pct"]) == key for a in ALERTS):
        raise AppError(409, "ALERT_ALREADY_EXISTS", "이미 등록한 알림입니다")
    alert = {
        "id": len(ALERTS) + 1,
        "user_id": user_id,
        **body.model_dump(),
        "created_at": datetime.now(KST),
    }
    ALERTS.append(alert)
    return alert


@app.post(
    "/api/data-issues",
    response_model=DataIssueOut,
    status_code=201,
    summary="데이터 이상 신고",
    responses=error_docs(
        e401="UNAUTHORIZED", e409="ISSUE_ALREADY_EXISTS", e422="VALIDATION_ERROR", e500="INTERNAL"
    ),
)
async def create_data_issue(body: DataIssueCreate, user_id: CurrentUserId):
    key = (user_id, body.category, body.year_month, body.title)
    if any((i["reporter_id"], i["category"], i["year_month"], i["title"]) == key for i in ISSUES):
        raise AppError(409, "ISSUE_ALREADY_EXISTS", "이미 신고한 내용입니다")
    issue = {
        "id": len(ISSUES) + 1,
        **body.model_dump(),
        "status": "접수",
        "reporter_id": user_id,
        "created_at": datetime.now(KST),
    }
    ISSUES.append(issue)
    return issue
