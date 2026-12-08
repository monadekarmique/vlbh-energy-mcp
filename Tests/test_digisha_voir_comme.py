"""« Voir comme » : le tour est celui de la personne observée (carte 5142f03a, décision b. de Patrick du 05.12.2026).

Sans en-tête de surface envoyé par l'app, rien ne change (aucun appel de plus, aucun en-tête). Avec : l'en-tête part sur
les appels à la base faits avec le jeton de la personne connectée, la personne observée est lue par coach_view_target(),
et son profil — stade, profondeur, svlbh_id — devient l'identité du tour ; la réponse dit qui est observée, et un dépôt
que la base n'écrit pas en « voir comme » se dit avec sa raison."""
import asyncio
import json as json_
import types

import httpx
import pytest

from routers import digisha as d
from routers import digisha_non_garde as ng
from routers import digisha_voir_comme as vc

COACH = "11111111-1111-4111-8111-111111111111"
CIBLE = "44444444-4444-4444-8444-444444444444"
SEANCE = "33333333-3333-4333-8333-333333333333"


@pytest.fixture(autouse=True)
def sans_surface():
    vc.poser_surface(None)
    yield
    vc.poser_surface(None)


def _ident():
    return {"uid": "u", "svlbh_id": COACH, "profondeur": True, "stx": "ST6"}


def _resoudre(ident, cible=CIBLE, profil=None):
    appels = []

    async def rpc(nom, corps):
        appels.append(nom)
        return cible

    async def lire(sid):
        appels.append(f"profil:{sid}")
        return profil

    return asyncio.run(vc.resoudre(ident, rpc, lire)), appels


# ── Le module ────────────────────────────────────────────────────────────────────────────────────────────────────

def test_sans_entete_rien_ne_change():
    r, appels = _resoudre(_ident())
    assert r == _ident() and appels == [] and vc.entete() == {} and vc.cible() is None


def test_un_entete_hors_forme_est_ignore():
    for v in ("priv web", "x" * 60, "é", "a\r\nb"):
        vc.poser_surface(v)
        assert vc.entete() == {}
    vc.poser_surface(" Priv-Web ")
    assert vc.entete() == {"x-svlbh-surface": "priv-web"}


def test_en_voir_comme_le_tour_est_le_sien():
    vc.poser_surface("priv-web")
    profil = {"svlbh_id": CIBLE, "profondeur": False, "stx": "ST3"}
    r, appels = _resoudre(_ident(), profil=profil)
    assert appels == ["coach_view_target", f"profil:{CIBLE}"]
    assert r["svlbh_id"] == CIBLE and r["stx"] == "ST3" and r["profondeur"] is False and r["uid"] == "u"
    assert r["voir_comme"] == {"coach": COACH, "cible": CIBLE}
    # vc.cible() vit dans le contexte de l'appel (asyncio.run en fait une copie) : la route le prouve plus bas.


def test_sans_session_ouverte_ou_sur_soi_rien_ne_change():
    vc.poser_surface("priv-web")
    for cible in (None, "", COACH.upper()):
        r, appels = _resoudre(_ident(), cible=cible)
        assert r == _ident() and appels == ["coach_view_target"]


def test_une_personne_sans_profil_garde_un_stade_vide():
    vc.poser_surface("priv-web")
    r, _ = _resoudre(_ident(), profil=None)
    assert r["svlbh_id"] == CIBLE and r["stx"] == "" and r["profondeur"] is False


# ── Le serveur ───────────────────────────────────────────────────────────────────────────────────────────────────

class _Client:
    def __init__(self, rpc=None):
        self.rpc = rpc or {}
        self.entetes = {}

    async def post(self, url, json=None, headers=None, timeout=None, **kw):
        if url == d.ANTHROPIC_URL:
            return httpx.Response(200, json={"content": [{"type": "text", "text": "R"}], "stop_reason": "end_turn",
                                             "usage": {"input_tokens": 1, "output_tokens": 1}})
        nom = url.rsplit("/", 1)[1]
        self.entetes[nom] = dict(headers or {})
        return httpx.Response(200, content=json_.dumps(self.rpc.get(nom)).encode(),
                              headers={"content-type": "application/json"})


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("DIGISHA_SUPABASE_URL", "https://base.test")
    monkeypatch.setenv("DIGISHA_SUPABASE_SERVICE_KEY", "cle-serveur")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")


def test_l_entete_part_avec_le_jeton_de_la_personne(env, monkeypatch):
    c = _Client()
    monkeypatch.setattr(d, "_http", lambda: c)
    asyncio.run(d._rpc_personne("Bearer t", "is_owner_st6", {}))
    assert "x-svlbh-surface" not in c.entetes["is_owner_st6"]
    vc.poser_surface("priv-web")
    asyncio.run(d._rpc_personne("Bearer t", "is_owner_st6", {}))
    assert c.entetes["is_owner_st6"]["x-svlbh-surface"] == "priv-web"
    assert c.entetes["is_owner_st6"]["Authorization"] == "Bearer t"


def test_gate_subscription_rend_la_personne_observee(env, monkeypatch):
    async def connectee(a):
        return _ident()

    async def rpc(a, nom, corps):
        return CIBLE if nom == "coach_view_target" else None

    async def profil(sid):
        return {"svlbh_id": sid, "profondeur": False, "stx": "ST3"}

    monkeypatch.setattr(d, "_gate_connectee", connectee)
    monkeypatch.setattr(d, "_rpc_personne", rpc)
    monkeypatch.setattr(d, "_profil_observe", profil)
    assert asyncio.run(d.gate_subscription("Bearer t")) == _ident()           # sans en-tête : Patrick
    vc.poser_surface("priv-web")
    r = asyncio.run(d.gate_subscription("Bearer t"))
    assert r["svlbh_id"] == CIBLE and r["stx"] == "ST3"


def test_profil_observe_desactive_rend_402(env, monkeypatch):
    async def lignes(*a, **k):
        return [{"svlbh_id": CIBLE, "pro_status": "SUSPENDED", "stx": "ST3"}]

    monkeypatch.setattr(d, "_lignes_profil", lignes)
    with pytest.raises(d.HTTPException) as e:
        asyncio.run(d._profil_observe(CIBLE))
    assert e.value.status_code == 402


def _route(monkeypatch, rpc, surface):
    c = _Client(rpc)
    couts = []

    async def rien(*a, **k):
        return None

    async def connectee(a):
        return _ident()

    async def profil(sid):
        return {"svlbh_id": sid, "profondeur": False, "stx": "ST3"}

    async def prompt():
        return {"core": "C", "tuteur_frame": "T", "accompagnement_frame": "A", "st3": "S", "version": "t"}

    async def historique(client, key, msgs, cout=None):
        return None, msgs, 0

    async def canal(*a, **k):
        return "z2"

    async def vide(*a, **k):
        return ""

    async def zero(*a, **k):
        return 0

    async def liste(*a, **k):
        return []

    async def cout(*a, svlbh_id=None, **k):
        couts.append(svlbh_id)

    for nom, f in {"authorize_caller": rien, "_gate_connectee": connectee, "_profil_observe": profil,
                   "fetch_prompt": prompt, "_compter_accompagnement": zero, "preparer_historique": historique,
                   "canal_digisha": canal, "contexte_personne": vide, "relecture_pour": vide, "peut_relire": rien,
                   "savoir_pour": vide, "fetch_banque_qr": liste, "lexique_patrick": vide, "journaliser_cout": cout,
                   "log_exchange": rien}.items():
        monkeypatch.setattr(d, nom, f)
    monkeypatch.setattr(d, "journaliser_usage", lambda *a, **k: None)
    monkeypatch.setattr(d, "passer_en_5_5", lambda payload, svlbh: payload["model"])
    monkeypatch.setattr(d, "_http", lambda: c)
    requete = types.SimpleNamespace(headers={"x-svlbh-surface": surface} if surface else {})
    r = asyncio.run(d.digisha_accompagnement(
        request=requete, body=d.AccompagnementRequest(messages=[d.ChatTurn(role="user", content="Q")]),
        x_digisha_token=None, authorization="Bearer t"))
    return r, c, couts


def test_route_sans_entete_comme_avant(env, monkeypatch):
    r, c, couts = _route(monkeypatch, {"digisha_fil_deposer": SEANCE}, None)
    assert r.voir_comme is None and r.non_garde is False
    assert "coach_view_target" not in c.entetes and couts == [COACH]


def test_route_en_voir_comme_compte_chez_elle_et_dit_le_depot_non_fait(env, monkeypatch):
    """Tant que la pose de la décision b. n'est pas faite, digisha_fil_deposer rend NULL en « voir comme »."""
    r, c, couts = _route(monkeypatch, {"coach_view_target": CIBLE, "digisha_fil_deposer": None}, "priv-web")
    assert r.voir_comme == CIBLE
    assert c.entetes["digisha_fil_deposer"]["x-svlbh-surface"] == "priv-web"
    assert couts and set(couts) == {CIBLE}
    assert r.non_garde is True and r.non_garde_motif == ng.MOTIFS_TOUR["voir_comme"]


def test_route_en_voir_comme_depot_fait_rien_a_dire(env, monkeypatch):
    r, c, couts = _route(monkeypatch, {"coach_view_target": CIBLE, "digisha_fil_deposer": SEANCE}, "priv-web")
    assert r.voir_comme == CIBLE and r.non_garde is False
