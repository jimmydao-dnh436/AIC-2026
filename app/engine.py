from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.container import Container
from app.handler.router import router


def create_app(container: Container | None = None) -> FastAPI:
    """Khởi tạo và cấu hình ứng dụng FastAPI, đăng ký middleware CORS và kết nối Dependency Injection."""
    container = container or Container()
    container.wire(modules=["app.handler.router"])

    app = FastAPI(
        title="AIC-2026 Video Retrieval API",
        description="Multi-modal keyframe search API cho cuộc thi AIC 2026.",
        version="0.4.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.container = container
    app.include_router(router)
    return app
