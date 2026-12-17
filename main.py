import logging
from uuid import uuid4
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from core.config import get_settings
from core.errors import SiftError,sift_error_handler
from schemas.common import ErrorResponse



#router imports
from routers.health import router as health_router
from routers.submissions import router as submissions_router


settings = get_settings()

logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s"
)

app = FastAPI(
    title=settings.app_name,
    version=settings.pipeline_version
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"]
)

app.add_exception_handler(SiftError,sift_error_handler)

@app.exception_handler(RequestValidationError)
async def request_validation_error_handler(_: Request,exc: RequestValidationError) -> JSONResponse:
    payload = ErrorResponse(
        code="VALIDATION_ERROR",
        message="The request data is invalid",
        details={"errors":exc.errors()}
    )
    return JSONResponse(
        status_code=422,
        content=payload.model_dump(exclude_none=True)
    )

@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID",str(uuid4()))
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response

app.include_router(health_router)
app.include_router(submissions_router)