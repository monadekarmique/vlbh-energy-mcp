"""Des vidéos de la Vidéothèque dans un savoir fait de bulles (digisha, 16.12.2026, carte c9242775 ; pose 2026-12-16a).

Patrick, 16.12.2026 : « comment est ce que j'ajoute une vidéo dans DiGiSha depuis la vidéothpèque ? », puis « oui tu prépares
la spec pour les voix qui devront implémenter cela » et « oui tu commnces ». Repris du 13.12 : 5 vidéos au plus, la vibration
(excès ou manque), un extrait minuté ou la vidéo entière."""
import asyncio

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from routers import digisha as dg
from routers import digisha_savoirs as sv
from routers import digisha_suites as su
from routers import digisha_videos as vi

V1 = "e190086d-1111-4111-8111-111111111111"
V2 = "40bd5d53-2222-4222-8222-222222222222"
V3 = "b690ac11-3333-4333-8333-333333333333"          # pas encore déposée
LIGNES = {
    V1: {"video_id": V1, "titre": "Le sac à dos", "nom_origine": "IMG_1857.MOV", "resume": "Le poids des ancêtres.",
         "duree_s": 162.9, "langue_detectee": "fr", "chemin_video": f"{V1}.mp4",
         "segments": [{"d": 0, "f": 12, "t": "Bonjour"}, {"d": 30, "f": 41, "t": "le poids des ancêtres sur le dos"}]},
    V2: {"video_id": V2, "titre": "La colère", "nom_origine": "IMG_1858.MOV", "resume": "Une colère qui manque.",
         "duree_s": 50.0, "langue_detectee": "fr", "chemin_video": f"{V2}.mp4", "segments": []},
    V3: {"video_id": V3, "titre": "Pas encore là", "duree_s": 80.0, "chemin_video": None},
}
AVEC_VIDEOS = {"suite_id": "77777777-7777-7777-7777-777777777777", "titre": "Le poids des ancêtres", "stade": 3,
               "resume": "Ce que porte le dos.", "bulles": [{"role": "user", "texte": "Et le dos ?", "heure": "11h02"}],
               "app": "cle_electro", "cree_le": "2026-12-16T10:00:00+00:00", "photos": [],
               "videos": [{"video_id": V1, "debut_s": 30, "fin_s": 60, "vibration": "manque", "libelle": "le passage"},
                          {"video_id": V2, "debut_s": None, "fin_s": None, "vibration": "exces", "libelle": None},
                          {"vibration": "manque"},                                   # sans identifiant : écartée
                          {"video_id": V2, "vibration": "autre"}]}                   # vibration inconnue : écartée


@pytest.fixture(autouse=True)
def _sans_vivant():
    sv.VIVANTS.pop(su.SUITES_ID, None)
    su._cache["t"] = 0.0
    yield
    sv.VIVANTS.pop(su.SUITES_ID, None)
    su._cache["t"] = 0.0


def _faux_rpc(appels, retour="55555555-5555-5555-5555-555555555555"):
    async def rpc(authorization, nom, corps, timeout=10):
        appels.append((nom, corps))
        if nom == "is_owner_st6":
            return authorization == "Bearer patrick"
        return retour
    return rpc


def _faux_lire(lus):
    """Le REST de la Vidéothèque : `video_id=in.(…)` rend ces lignes ; une recherche rend les déposées ou celles en attente."""
    async def lire(chemin, timeout=10):
        lus.append(chemin)
        if "video_id=in.(" in chemin:
            ids = chemin.split("video_id=in.(", 1)[1].split(")", 1)[0].split(",")
            return [dict(LIGNES[i]) for i in ids if i in LIGNES
                    and ("chemin_video=not.is.null" not in chemin or LIGNES[i].get("chemin_video"))]
        if "chemin_video=is.null" in chemin:
            return [{"video_id": V3}]
        return [dict(LIGNES[V2]), dict(LIGNES[V1])]
    return lire


async def _faux_signer(seau, chemin, secondes):
    return f"https://base.test/sign/{seau}/{chemin}?t={secondes}"


def test_les_videos_d_une_suite_entrent_dans_son_savoir_et_sa_ligne_montrer():
    st3 = {e["cle"]: e for e in su.savoir_des_suites([AVEC_VIDEOS])["versions"][0]["entrees"]}
    r, b = st3["Le poids des ancêtres"], st3["Le poids des ancêtres › bulles"]
    assert r["videos"] == ["vidéo 1 : le passage — 0:30–1:00 — manque", "vidéo 2 — vidéo entière — excès"]
    assert r["montrer"] == "⟦Montrer : Le poids des ancêtres⟧" and b["montrer"] == "⟦Montrer : Le poids des ancêtres › bulles⟧"
    assert [v["video_id"] for v in r["videos_choisies"]] == [V1, V2] == [v["video_id"] for v in b["videos_choisies"]]
    assert "illustrations" not in r and "photos" not in r                          # des vidéos sans photo
    sans = su.savoir_des_suites([dict(AVEC_VIDEOS, videos=[])])["versions"][0]["entrees"]
    assert not any("montrer" in e or "videos" in e or "videos_choisies" in e for e in sans)
    vieille = {k: v for k, v in AVEC_VIDEOS.items() if k != "videos"}             # une ligne d'avant la pose 2026-12-16a
    assert not any("videos_choisies" in e for e in su.savoir_des_suites([vieille])["versions"][0]["entrees"])


def test_un_extrait_boiteux_devient_la_video_entiere_et_cinq_au_plus():
    vs = su.videos_lisibles([{"video_id": V1, "debut_s": 50, "fin_s": 20, "vibration": "manque"}]
                            + [{"video_id": V2, "vibration": "exces"}] * 7)
    assert vs[0] == {"video_id": V1, "debut_s": None, "fin_s": None, "vibration": "manque", "libelle": None}
    assert len(vs) == su.MAX_VIDEOS == 5


def test_les_videos_d_un_savoir_se_lisent_a_son_stade_sans_doublon():
    sv.VIVANTS[su.SUITES_ID] = su.savoir_des_suites([AVEC_VIDEOS])
    assert [v["video_id"] for v in sv.videos_des_savoirs(["Le poids des ancêtres"], stade=3)] == [V1, V2]
    # les deux entrées citées : mêmes vidéos, une fois
    assert len(sv.videos_des_savoirs(["le poids des ancêtres", "Le poids des ancêtres › bulles"], stade=6)) == 2
    assert sv.videos_des_savoirs(["Le poids des ancêtres"], stade=2) == []          # suite ST3 : pas lue en ST2
    assert sv.videos_des_savoirs(["Le poids des ancêtres"], stade=3, plafond=1)[0]["video_id"] == V1
    assert sv.videos_des_savoirs(["Autre chose"], stade=6) == []


def test_les_videos_choisies_partent_en_pieces_video_a_leur_extrait():
    lus = []
    r = vi.Recherche(_faux_lire(lus))
    choix = [{"video_id": V1, "debut_s": 30, "fin_s": 60, "vibration": "manque", "libelle": "le passage"},
             {"video_id": V3, "debut_s": None, "fin_s": None, "vibration": "exces", "libelle": None},     # pas déposée
             {"video_id": V2, "debut_s": None, "fin_s": None, "vibration": "exces", "libelle": None}]
    pieces = asyncio.run(vi.pieces_choisies(choix, r, _faux_signer, "11h05"))
    assert [(p["video_id"], p["debut_s"], p["fin_s"], p["vibration"], p["titre"]) for p in pieces] == [
        (V1, 30, 60, "manque", "le passage"), (V2, None, None, "exces", "La colère")]
    assert all(p["genre"] == "video" and p["seau"] == "videotheque" and p["media_type"] == "video/mp4"
               and p["url"].endswith("?t=604800") and p["heure"] == "11h05" for p in pieces)
    assert len(lus) == 1 and "chemin_video=not.is.null" in lus[0]                  # une seule lecture, les déposées
    assert vi.code(V1) in r.candidates                                             # DiGiSha peut y renvoyer


def test_les_videos_de_patrick_passent_avant_celles_de_digisha_et_cinq_au_plus():
    a = [{"video_id": V1, "debut_s": 30, "fin_s": 60}, {"video_id": V1, "debut_s": 90, "fin_s": 100}]
    b = [{"video_id": V1, "debut_s": None, "fin_s": None}] + [{"video_id": f"x{i}"} for i in range(6)]
    f = vi.fusion(a, b)
    assert f[:2] == a and [p["video_id"] for p in f[2:]] == ["x0", "x1", "x2"] and len(f) == vi.MAX_VIDEOS


def test_digisha_montre_les_videos_quand_elle_cite_la_suite(monkeypatch):
    sv.VIVANTS[su.SUITES_ID] = su.savoir_des_suites([AVEC_VIDEOS])
    monkeypatch.setattr(dg, "signer_service", _faux_signer)
    r = vi.Recherche(_faux_lire([]))
    texte, vids = asyncio.run(dg.videos_montrees("Regarde.", ["Le poids des ancêtres"], 3, r))
    assert texte == "Regarde." and [(v["video_id"], v["debut_s"]) for v in vids] == [(V1, 30), (V2, None)]
    assert asyncio.run(dg.videos_montrees("Regarde.", ["Le poids des ancêtres"], 2, r)) == ("Regarde.", [])
    assert asyncio.run(dg.videos_montrees("Regarde.", [], 6, r)) == ("Regarde.", [])


def _corps(videos, photos=()):
    return dg.SuiteEnregistrerRequest(titre="t", stade=3, resume="r", bulles=[{"role": "user", "texte": "x"}],
                                      photos=list(photos), videos=videos)


def test_enregistrer_garde_les_videos_verifiees_dans_la_videotheque(monkeypatch):
    appels, lus = [], []
    monkeypatch.setattr(dg, "_rpc_personne", _faux_rpc(appels))
    monkeypatch.setattr(dg, "_lire_service", _faux_lire(lus))

    async def service(nom, corps, timeout=10):
        return [AVEC_VIDEOS]
    monkeypatch.setattr(dg, "_rpc_service", service)
    corps = _corps([{"video_id": V1.upper(), "debut_s": 30, "fin_s": 163, "vibration": "Manque", "libelle": " le passage "},
                    {"video_id": V2, "vibration": "excès"}])
    r = asyncio.run(dg.suite_enregistrer(corps, "Bearer patrick"))
    assert r["videos"] == 2 and r["photos"] == 0
    nom, envoye = appels[-1]
    assert nom == "digisha_suite_savoir_enregistrer" and envoye["p_photos"] == []
    assert envoye["p_videos"] == [
        {"video_id": V1, "debut_s": 30, "fin_s": 163, "vibration": "manque", "libelle": "le passage"},   # 163 = ⌈162,9⌉
        {"video_id": V2, "debut_s": None, "fin_s": None, "vibration": "exces", "libelle": None}]
    assert su.SUITES_ID in sv.VIVANTS


def test_une_video_refusee_ne_touche_ni_la_base_ni_le_seau(monkeypatch):
    appels = []
    monkeypatch.setattr(dg, "_rpc_personne", _faux_rpc(appels))
    monkeypatch.setattr(dg, "_lire_service", _faux_lire([]))
    inconnue = "00000000-0000-4000-8000-000000000001"
    for videos, motif in [([{"video_id": inconnue, "vibration": "manque"}], "inconnue"),
                          ([{"video_id": V3, "vibration": "manque"}], "pas encore déposée"),
                          ([{"video_id": V2, "debut_s": 10, "fin_s": 51, "vibration": "manque"}], "hors de la vidéo"),
                          ([{"video_id": V2, "vibration": "manque"}, {"video_id": V2, "vibration": "exces"}], "deux fois")]:
        with pytest.raises(HTTPException) as e:
            asyncio.run(dg.suite_enregistrer(_corps(videos), "Bearer patrick"))
        assert e.value.status_code == 422 and motif in e.value.detail, (videos, e.value.detail)
    assert {n for n, _ in appels} == {"is_owner_st6"}


@pytest.mark.parametrize("video", [
    {"video_id": V1, "debut_s": 10, "vibration": "manque"},                         # début seul
    {"video_id": V1, "fin_s": 10, "vibration": "manque"},                           # fin seule
    {"video_id": V1, "debut_s": 30, "fin_s": 20, "vibration": "manque"},            # fin avant le début
    {"video_id": V1, "debut_s": -1, "fin_s": 20, "vibration": "manque"},
    {"video_id": V1, "vibration": "colère"},                                        # ni excès ni manque
    {"video_id": V1},                                                               # sans vibration
    {"video_id": "pas-un-uuid", "vibration": "manque"},
    {"video_id": V1, "vibration": "manque", "libelle": "x" * 301},
])
def test_une_video_illisible_est_refusee_a_l_entree(video):
    with pytest.raises(ValidationError):
        _corps([video])


def test_cinq_videos_au_plus():
    _corps([{"video_id": V1, "debut_s": i, "fin_s": i + 1, "vibration": "manque"} for i in range(5)])
    with pytest.raises(ValidationError):
        _corps([{"video_id": V1, "debut_s": i, "fin_s": i + 1, "vibration": "manque"} for i in range(6)])


def test_sans_video_l_appel_reste_celui_d_avant_la_pose(monkeypatch):
    appels = []
    monkeypatch.setattr(dg, "_rpc_personne", _faux_rpc(appels))

    async def service(nom, corps, timeout=10):
        return []
    monkeypatch.setattr(dg, "_rpc_service", service)
    asyncio.run(dg.suite_enregistrer(_corps([]), "Bearer patrick"))
    assert "p_videos" not in appels[-1][1] and "p_photos" not in appels[-1][1]


def test_la_feuille_cherche_dans_la_videotheque_les_videos_deposees(monkeypatch):
    lus = []
    monkeypatch.setattr(dg, "_rpc_personne", _faux_rpc([]))
    monkeypatch.setattr(dg, "_lire_service", _faux_lire(lus))
    monkeypatch.setattr(dg, "signer_service", _faux_signer)
    r = asyncio.run(dg.suite_videos(dg.SuiteVideosRequest(q="le poids des ancêtres"), "Bearer patrick"))
    assert [v["video_id"] for v in r["videos"]] == [V1, V2]                          # la plus proche des mots d'abord
    v = r["videos"][0]
    assert v["code"] == "e190086d" and v["titre"] == "Le sac à dos" and v["duree_s"] == 162.9
    assert v["passages"] == [{"d": 30, "f": 41, "t": "le poids des ancêtres sur le dos"}]
    assert v["url"].endswith(f"/videotheque/{V1}.mp4?t=3600")
    assert r["non_deposees"] == 1
    recherche = [c for c in lus if "chemin_video=not.is.null" in c][0]
    assert "recherche=fts(french)." in recherche and "anc%C3%AAtres" in recherche        # accents gardés (13.12)
    with pytest.raises(HTTPException) as e:
        asyncio.run(dg.suite_videos(dg.SuiteVideosRequest(q="le poids"), "Bearer anne"))
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:
        asyncio.run(dg.suite_videos(dg.SuiteVideosRequest(q="le la de"), "Bearer patrick"))
    assert e.value.status_code == 422
