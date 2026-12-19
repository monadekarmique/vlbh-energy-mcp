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
                       "/digisha/suite/videos",
                       # /digisha/videotheque : joindre soi-même une vidéo, dès ST3 (carte e812f1cb, 16.12.2026)
                       # /digisha/etude-cle/devinette : la devinette du jour 5 de l'étude de la clé (carte eac6b984)
                       "/digisha/videotheque", "/digisha/etude-cle/devinette",
                       # /digisha/savoir-adresse/… : le savoir adressé, pose 2026-12-19c (carte 39a78383, 19.12.2026)
                       "/digisha/savoir-adresse/destinataires", "/digisha/savoir-adresse/garder",
                       "/digisha/savoir-adresse/apercu", "/digisha/savoir-adresse/envoyer",
                       "/digisha/savoir-adresse/annuler", "/digisha/savoir-adresse/{savoir_id}",
                       "/digisha/savoir-adresse/{savoir_id}/journal"}


def test_compare_n_existe_plus(client):
    assert client.post("/digisha/chat", json={}).status_code == 422          # la route vivante répond
    assert client.post("/digisha/compare", json={"message": "x"}).status_code == 404
