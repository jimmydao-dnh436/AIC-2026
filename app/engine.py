import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.container import Container
from app.handler.router import router

logger = logging.getLogger("app.engine")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Quản lý vòng đời ứng dụng FastAPI: Pre-load mô hình Active duy nhất lên RAM khi khởi động."""
    try:
        def _warmup():
            vss = app.container.vector_search_service()
            active_m = vss.active_model.upper()
            logger.info("=================================================================")
            logger.info("[START] KHOI DONG VA WARM-UP MO HINH ACTIVE [%s] LEN RAM...", active_m)
            logger.info("=================================================================")
            # Warm up encoder duy nhất lên RAM với 1 câu mẫu
            vss.encoder.encode_text(["khoi dong mo hinh tim kiem"])
            logger.info("[READY] MO HINH [%s] DA SAN SANG 100%% TREN RAM - TOI UU HOA HIEU NANG!", active_m)
            logger.info("=================================================================")

        await asyncio.to_thread(_warmup)
    except Exception as e:
        logger.warning("[WARNING] Ghi chu khoi dong model: %s", e)
    
    yield
    logger.info("Dang dong ung dung...")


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
        lifespan=lifespan,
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
