"""Joindre soi-même une vidéo de la Vidéothèque à son message dans DiGiSha (digisha, 16.12.2026, carte e812f1cb).

Patrick, 16.12 vers 11:10 (fenêtre de mother bee chroma apps apple) : « J'aimerais moi aussi ajouter des vidéos dans DiGiSha
depuis la viédothèque - possible ? » ; à 14:08 : « Chaque personne de DiGiSha » (dès ST3). Le banc joue /digisha/chat et
/digisha/accompagnement avec le vrai dépôt devant une base de théâtre (comme test_digisha_non_garde)."""
import asyncio
import json as json_

import httpx
import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from routers import digisha as d
from routers import digisha_videos as vi

MOI = "11111111-1111-4111-8111-111111111111"
SEANCE = "33333333-3333-4333-8333-333333333333"
V1 = "e190086d-1111-4111-8111-111111111111"
V2 = "40bd5d53-2222-4222-8222-222222222222"
V3 = "b690ac11-3333-4333-8333-333333333333"          # pas encore déposée
LIGNES = {
    V1: {"video_id": V1, "titre": "Le sac à dos", "nom_origine": "IMG_1857.MOV", "resume": "Le poids des ancêtres.",
         "duree_s": 162.9, "langue_detectee": "fr", "chemin_video": f"{V1}.mp4", "date_prise": "2026-11-02",
         "segments": [{"d": 0, "f": 12, "t": "Bonjour à toutes"}, {"d": 30, "f": 41, "t": "le poids des ancêtres sur le dos"},
                      {"d": 90, "f": 99, "t": "et la libération"}]},
    V2: {"video_id": V2, "titre": "La colère", "nom_origine": "IMG_1858.MOV", "resume": "Une colère qui manque.",
         "duree_s": 50.0, "langue_detectee": "fr", "chemin_video": f"{V2}.mp4", "date_prise": "2026-11-03", "segments": []},
    V3: {"video_id": V3, "titre": "Pas encore là", "duree_s": 80.0, "chemin_video": None, "segments": []},
}


class _Base:
    def __init__(self):
        self.rpc = {"digisha_fil_deposer": (200, SEANCE), "digisha_page_pieces_ajouter": (200, 1)}
        self.modele, self.appels = [], []

    async def post(self, url, json=None, headers=None, timeout=None, content=None, **kw):
        if url == d.ANTHROPIC_URL:
            self.modele.append(json)
            return httpx.Response(200, json={"content": [{"type": "text", "text": "R"}], "stop_reason": "end_turn",
                                             "usage": {"input_tokens": 1, "output_tokens": 1}})
        assert "/rest/v1/rpc/" in url, url
        nom = url.rsplit("/", 1)[1]
        self.appels.append((nom, json))
        code, corps = self.rpc.get(nom, (200, None))
        return httpx.Response(code, content=json_.dumps(corps).encode(), headers={"content-type": "application/json"})

    def appel(self, nom):
        return [c for n, c in self.appels if n == nom]


def _faux_lire(lus):
    async def lire(chemin, timeout=10):
        lus.append(chemin)
        if "video_id=eq." in chemin:
            i = chemin.split("video_id=eq.", 1)[1].split("&", 1)[0]
            return [dict(LIGNES[i])] if i in LIGNES else []
        if "video_id=gte." in chemin:
            c = chemin.split("video_id=gte.", 1)[1][:8]
            return [dict(v) for k, v in LIGNES.items() if k.startswith(c)]
        if "chemin_video=is.null" in chemin:
            return [{"video_id": V3}]
        if "order=deposee_le.desc" in chemin:
            return [dict(LIGNES[V2]), dict(LIGNES[V1])]
        return [dict(LIGNES[V2]), dict(LIGNES[V1])]
    return lire


async def _faux_signer(seau, chemin, secondes):
    return f"https://base.test/sign/{seau}/{chemin}?t={secondes}"


@pytest.fixture
def base(monkeypatch):
    b = _Base()
    b.stx = "ST3"
    b.lus = []

    async def rien(*a, **k):
        return None

    async def ident(*a, **k):
        return {"svlbh_id": MOI, "uid": "u", "stx": b.stx}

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
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setenv("DIGISHA_SUPABASE_URL", "https://base.test")
    monkeypatch.setenv("DIGISHA_SUPABASE_SERVICE_KEY", "cle-serveur")
    for nom, f in {"authorize_caller": rien, "gate_subscription": ident, "fetch_prompt": prompt,
                   "_compter_accompagnement": zero, "preparer_historique": historique, "canal_digisha": canal,
                   "contexte_personne": vide, "relecture_pour": vide, "peut_relire": rien, "savoir_pour": vide,
                   "fetch_banque_qr": liste, "lexique_patrick": vide, "journaliser_cout": rien, "log_exchange": rien,
                   "_lire_service": _faux_lire(b.lus), "signer_service": _faux_signer}.items():
        monkeypatch.setattr(d, nom, f)
    monkeypatch.setattr(d, "journaliser_usage", lambda *a, **k: None)
    monkeypatch.setattr(d, "passer_en_5_5", lambda payload, svlbh: payload["model"])
    monkeypatch.setattr(d, "_http", lambda: b)
    return b


def _tour(contenu="Que porte-t-elle ?"):
    return [d.ChatTurn(role="user", content=contenu)]


def _chat(**k):
    return asyncio.run(d.digisha_chat(request=None, body=d.ChatRequest(messages=_tour(), **k), x_digisha_token=None,
                                      authorization="Bearer t"))


def _accompagnement(**k):
    return asyncio.run(d.digisha_accompagnement(request=None, body=d.AccompagnementRequest(messages=_tour(), **k),
                                                x_digisha_token=None, authorization="Bearer t"))


def _dernier_tour_vu_par_le_modele(base) -> str:
    contenu = base.modele[-1]["messages"][-1]["content"]
    if isinstance(contenu, list):
        return "\n".join(b.get("text", "") for b in contenu if isinstance(b, dict))
    return contenu


def test_le_chat_lit_l_extrait_joint_et_le_garde_du_cote_de_la_personne(base):
    r = _chat(video_jointe={"code": "E190086D", "debut_s": 30, "fin_s": 60})
    vu = _dernier_tour_vu_par_le_modele(base)
    assert "Que porte-t-elle ?" in vu and "Vidéo jointe à ce message" in vu and "« Le sac à dos »" in vu
    assert "extrait 0:30–1:00" in vu and "Résumé : Le poids des ancêtres." in vu
    assert "[0:30-0:41] « le poids des ancêtres sur le dos »" in vu
    assert "Bonjour à toutes" not in vu and "et la libération" not in vu                # hors de l'extrait
    (depot,) = base.appel("digisha_fil_deposer")
    assert depot["p_question"] == "Que porte-t-elle ?\n[vidéo : Le sac à dos]"          # la page : le marqueur seul
    assert "Résumé" not in depot["p_question"]
    (ajout,) = base.appel("digisha_page_pieces_ajouter")
    (piece,) = ajout["p_pieces"]
    assert ajout["p_session"] == SEANCE and "role" not in piece
    assert {k: piece[k] for k in ("genre", "seau", "chemin", "media_type", "titre", "video_id", "debut_s", "fin_s")} == {
        "genre": "video", "seau": "videotheque", "chemin": f"{V1}.mp4", "media_type": "video/mp4",
        "titre": "Le sac à dos", "video_id": V1, "debut_s": 30, "fin_s": 60}
    assert r.video_jointe == piece and r.video_jointe["url"].endswith("?t=604800")
    assert r.illustrations is None and r.non_garde is False


def test_l_accompagnement_lit_la_video_entiere(base):
    r = _accompagnement(video_jointe={"video_id": V1})
    vu = _dernier_tour_vu_par_le_modele(base)
    assert "la vidéo entière" in vu and "Bonjour à toutes" in vu and "et la libération" in vu
    assert r.video_jointe["debut_s"] is None and r.video_jointe["video_id"] == V1
    assert base.appel("digisha_fil_deposer")[0]["p_question"].endswith("\n[vidéo : Le sac à dos]")


def test_sans_video_jointe_rien_ne_change(base):
    r = _chat()
    assert r.video_jointe is None and base.appel("digisha_page_pieces_ajouter") == []
    assert base.appel("digisha_fil_deposer")[0]["p_question"] == "Que porte-t-elle ?"
    assert _dernier_tour_vu_par_le_modele(base).endswith("Que porte-t-elle ?")


@pytest.mark.parametrize("stx, video, code, motif", [
    ("ST2", {"video_id": V1}, 403, "dès ST3"),
    ("ST3", {"video_id": V3}, 422, "pas encore déposée"),
    ("ST3", {"video_id": "00000000-0000-4000-8000-000000000001"}, 422, "inconnue"),
    ("ST3", {"code": "deadbeef"}, 422, "inconnue"),
    ("ST3", {"video_id": V2, "debut_s": 10, "fin_s": 51}, 422, "hors de la vidéo"),
])
def test_un_refus_arrive_avant_le_modele(base, stx, video, code, motif):
    base.stx = stx
    for appeler in (_chat, _accompagnement):
        with pytest.raises(HTTPException) as e:
            appeler(video_jointe=video)
        assert e.value.status_code == code and motif in e.value.detail, e.value.detail
    assert base.modele == [] and base.appels == []                       # ni modèle, ni dépôt


def test_un_code_qui_designe_deux_videos_demande_son_uuid(base, monkeypatch):
    jumelle = dict(LIGNES[V1], video_id="e190086d-9999-4999-8999-999999999999")
    monkeypatch.setitem(LIGNES, jumelle["video_id"], jumelle)
    with pytest.raises(HTTPException) as e:
        _chat(video_jointe={"code": "e190086d"})
    assert e.value.status_code == 422 and "plusieurs vidéos" in e.value.detail and base.modele == []


@pytest.mark.parametrize("video", [{}, {"debut_s": 1, "fin_s": 2}, {"video_id": V1, "debut_s": 10},
                                   {"video_id": V1, "debut_s": 20, "fin_s": 10}, {"code": "e19008"},
                                   {"video_id": "pas-un-uuid"}])
def test_une_video_jointe_illisible_est_refusee_a_l_entree(video):
    with pytest.raises(ValidationError):
        d.ChatRequest(messages=_tour(), video_jointe=video)


def test_la_videotheque_s_ouvre_des_st3_avec_ou_sans_mots(base):
    r = asyncio.run(d.videotheque(d.VideothequeRequest(q="le poids des ancêtres"), "Bearer t"))
    assert [v["video_id"] for v in r["videos"]] == [V1, V2] and r["non_deposees"] == 1
    v = r["videos"][0]
    assert v["langue"] == "fr" and v["code"] == "e190086d" and v["url"].endswith("?t=3600")
    assert v["passages"] == [{"d": 30, "f": 41, "t": "le poids des ancêtres sur le dos"}]
    recentes = asyncio.run(d.videotheque(d.VideothequeRequest(), "Bearer t"))
    assert [v["video_id"] for v in recentes["videos"]] == [V2, V1]        # l'ordre du dépôt, le plus récent d'abord
    assert all(v["passages"] == [] for v in recentes["videos"]) and recentes["non_deposees"] == 0
    assert any("order=deposee_le.desc" in c for c in base.lus)
    with pytest.raises(HTTPException) as e:
        asyncio.run(d.videotheque(d.VideothequeRequest(q="le la de"), "Bearer t"))
    assert e.value.status_code == 422
    base.stx = "ST2"
    with pytest.raises(HTTPException) as e:
        asyncio.run(d.videotheque(d.VideothequeRequest(q="poids"), "Bearer t"))
    assert e.value.status_code == 403


def test_le_texte_lu_d_une_video_est_borne():
    longue = dict(LIGNES[V1], segments=[{"d": i, "f": i + 1, "t": "x" * 200} for i in range(200)])
    t = vi.texte_jointe(longue, None, None)
    assert len(t) <= vi.MAX_CAR_JOINTE + 80 and t.endswith("(… la suite de la transcription n'est pas lue ici)")
    muette = {"video_id": V2, "titre": "Muette", "duree_s": 5, "segments": [], "resume": ""}
    assert "(ni résumé ni transcription pour cette vidéo)" in vi.texte_jointe(muette, None, None)
