"""
FastAPI Application - Live Trading Dashboard
"""
import asyncio
import os
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse
from fastapi.middleware.cors import CORSMiddleware

from .websocket_manager import ws_manager
from .routes import api_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events"""
    # Start background tasks
    price_task = asyncio.create_task(ws_manager.start_price_feed())
    analysis_task = asyncio.create_task(ws_manager.start_analysis_feed())

    yield

    # Cancel background tasks on shutdown
    price_task.cancel()
    analysis_task.cancel()


def create_app() -> FastAPI:
    """Create and configure FastAPI application"""

    app = FastAPI(
        title="ICT Trading Dashboard",
        description="Real-time ICT Trading Analysis Dashboard",
        version="1.0.0",
        lifespan=lifespan,
    )

    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Get directory paths
    web_dir = Path(__file__).parent
    templates_dir = web_dir / "templates"
    static_dir = web_dir / "static"

    # Mount static files
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    # Templates
    templates = Jinja2Templates(directory=str(templates_dir))

    # Include API routes
    app.include_router(api_router, prefix="/api")

    @app.get("/", response_class=HTMLResponse)
    async def dashboard(request: Request):
        """Main dashboard page"""
        return templates.TemplateResponse("dashboard.html", {"request": request})

    @app.get("/replay", response_class=HTMLResponse)
    async def replay(request: Request):
        """Trade replay simulator page"""
        return templates.TemplateResponse("replay.html", {"request": request})

    @app.get("/paper", response_class=HTMLResponse)
    async def paper_trading(request: Request):
        """Paper trading page"""
        return templates.TemplateResponse("paper.html", {"request": request})

    @app.websocket("/ws/prices")
    async def websocket_prices(websocket: WebSocket):
        """WebSocket endpoint for real-time prices"""
        await ws_manager.connect(websocket, "prices")
        try:
            while True:
                # Keep connection alive, handle incoming messages
                data = await websocket.receive_text()
                # Can handle client messages here if needed
        except WebSocketDisconnect:
            await ws_manager.disconnect(websocket, "prices")

    @app.websocket("/ws/analysis")
    async def websocket_analysis(websocket: WebSocket):
        """WebSocket endpoint for real-time ICT analysis"""
        await ws_manager.connect(websocket, "analysis")
        try:
            while True:
                data = await websocket.receive_text()
        except WebSocketDisconnect:
            await ws_manager.disconnect(websocket, "analysis")

    @app.websocket("/ws/alerts")
    async def websocket_alerts(websocket: WebSocket):
        """WebSocket endpoint for real-time alerts"""
        await ws_manager.connect(websocket, "alerts")
        try:
            while True:
                data = await websocket.receive_text()
        except WebSocketDisconnect:
            await ws_manager.disconnect(websocket, "alerts")

    return app


# Create app instance
app = create_app()
