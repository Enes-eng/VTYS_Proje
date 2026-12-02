from contextlib import asynccontextmanager
import math
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .live import live_manager
from .routers import alarms, auth, devices, health, measurements, quarantine, reports


@asynccontextmanager
async def lifespan(_: FastAPI):
    live_manager.start_consumer()
    try:
        yield
    finally:
        await live_manager.stop_consumer()


app = FastAPI(
    title="Sensör Ağı İzleme ve Yönetim Sistemi API",
    description="YMH303 Veri Tabanı Yönetim Sistemleri Dönem Projesi Backend",
    version="1.0.0",
    lifespan=lifespan,
)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_, exc: RequestValidationError):
    # NaN/Infinity reddedilse bile hata içindeki "input" sayısı JSON yanıtını bozamaz.
    detail = jsonable_encoder(exc.errors(), custom_encoder={
        float: lambda value: value if math.isfinite(value) else str(value),
    })
    return JSONResponse(status_code=422, content={"detail": detail})

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(devices.router)
app.include_router(measurements.router)
app.include_router(alarms.router)
app.include_router(quarantine.router)
app.include_router(reports.router)


@app.websocket("/ws/live")
async def websocket_live(websocket: WebSocket):
    """React canlı paneli için anlık ölçüm ve alarm akışı."""
    await live_manager.connect_ws(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        live_manager.disconnect_ws(websocket)
    except Exception:
        live_manager.disconnect_ws(websocket)
