from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import close_db, init_db
from app.services.ai_config_store import load_on_startup
from app.routers import (
    admin,
    ai,
    authoring,
    auth,
    books,
    chapters,
    character_graph,
    characters,
    export,
    feedback,
    foreshadowing,
    models,
    narrative_state,
    outlines,
    tools,
    workspace,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_on_startup()
    await init_db()
    yield
    await close_db()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="世界线编辑器 API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(ai.router)
    app.include_router(authoring.router)
    app.include_router(auth.router)
    app.include_router(books.router)
    app.include_router(chapters.router)
    app.include_router(characters.router)
    app.include_router(character_graph.router)
    app.include_router(outlines.router)
    app.include_router(foreshadowing.router)
    app.include_router(admin.router)
    app.include_router(feedback.router)
    app.include_router(workspace.router)
    app.include_router(tools.router)
    app.include_router(export.router)
    app.include_router(models.router)
    app.include_router(narrative_state.router)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app


app = create_app()
