"""Les routes DiGiSha exposées : /chat et /accompagnement, rien d'autre."""
from fastapi.openapi.utils import get_openapi

import main


def test_les_routes_digisha(client):
    schema = get_openapi(title="t", version="0", routes=main.app.routes)
    chemins = {p for p in schema["paths"] if p.startswith("/digisha")}
    # /digisha/savoirs : les savoirs tels que DiGiSha les a, propriétaire seul (7742ee7, 04.12.2026)
    # /digisha/suite/… : des bulles choisies deviennent un savoir, propriétaire seul (carte f8629bdf, 14.12.2026)
    # /digisha/suite/videos : la recherche de la feuille Savoir dans la Vidéothèque, propriétaire seul (carte c9242775, 16.12.2026)
    assert chemins == {"/digisha/chat", "/digisha/accompagnement", "/digisha/savoirs",
                       "/digisha/suite/resumer", "/digisha/suite/enregistrer", "/digisha/suite/retirer",
                       "/digisha/suite/videos"}


def test_compare_n_existe_plus(client):
    assert client.post("/digisha/chat", json={}).status_code == 422          # la route vivante répond
    assert client.post("/digisha/compare", json={"message": "x"}).status_code == 404
