"""main.py — VLBH Energy MCP + iTherapeut 6.0

All routers consolidated on main.
"""
from __future__ import annotations
import asyncio
import os
import time
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from routers import slm, sla, session, lead, tore, billing, dashboard, workspace, flux_whatsapp
from routers import auth
from routers import invite
from routers import tarif590
from routers import digisha
from routers import digisha_savoir_adresse
from routers.digisha_corps import LimiteCorpsDigisha
from routers import digisha_semantique
from routers import comms
from services.make_service import MakeService
from fastapi_mcp import FastApiMCP


@asynccontextmanager
async def lifespan(app: FastAPI):
    push_url = os.environ["MAKE_WEBHOOK_PUSH_URL"]
    pull_url = os.environ["MAKE_WEBHOOK_PULL_URL"]
    app.state.make_service = MakeService(push_url=push_url, pull_url=pull_url)
    # Recherche sémantique du fil (carte b8d68119) : chargée en arrière-plan, ne retarde pas le démarrage.
    asyncio.create_task(digisha_semantique.precharger())
    yield
    await app.state.make_service.close()
    await digisha.close_http()


def _active(env: dict | None, nom: str) -> bool:
    valeur = (env if env is not None else os.environ).get(nom, "")
    return valeur.strip().lower() in ("1", "true", "yes", "oui")


def docs_urls(env: dict | None = None) -> dict:
    """/docs, /redoc and /openapi.json are served only when EXPOSE_API_DOCS=1 (local development)."""
    if _active(env, "EXPOSE_API_DOCS"):
        return {"docs_url": "/docs", "redoc_url": "/redoc", "openapi_url": "/openapi.json"}
    return {"docs_url": None, "redoc_url": None, "openapi_url": None}


def monter_mcp(app: FastAPI, env: dict | None = None) -> FastApiMCP | None:
    """/mcp (every route as an MCP tool) is mounted only when EXPOSE_MCP=1 (local development).
    fastapi-mcp builds its tools from the routes (get_openapi), not from /openapi.json."""
    if not _active(env, "EXPOSE_MCP"):
        return None
    serveur = FastApiMCP(app)
    serveur.mount()
    return serveur


app = FastAPI(
    title="VLBH Energy MCP",
    description="MCP server for SVLBHPanel — Scores de Lumière sync via Make.com + iTherapeut 6.0",
    version="2.3.0",
    lifespan=lifespan,
    **docs_urls(),
)

# /digisha/* : body size checked before authentication and before the JSON is read (413).
app.add_middleware(LimiteCorpsDigisha)

app.mount("/static", StaticFiles(directory="static"), name="static")
app.include_router(dashboard.router)
app.include_router(slm.router)
app.include_router(sla.router)
app.include_router(session.router)
app.include_router(lead.router)
app.include_router(tore.router)
app.include_router(billing.router)
app.include_router(workspace.router)
app.include_router(flux_whatsapp.router)
app.include_router(comms.router)
app.include_router(auth.router)
# praticienne invite-token — premier-lien Apple/Google (C4 Option B), prototype
app.include_router(invite.router)

# Tarif 590 — premier PDF praticienne au standard WeasyPrint (DEC Patrick 2026-08-08)
app.include_router(tarif590.router)

# digiSha — tuteur formation « Les 26 ponts » + accompagnement (auth X-DigiSha-Token)
app.include_router(digisha.router)
# Le savoir adressé (19.12.2026, carte 39a78383) : garder, aperçu, envoi, journal, lecture
app.include_router(digisha_savoir_adresse.router)

mcp = monter_mcp(app)


@app.get("/health", tags=["System"], summary="Render health check")
async def health() -> JSONResponse:
    return JSONResponse({"status": "ok", "service": "vlbh-energy-mcp", "ts": int(time.time())})
