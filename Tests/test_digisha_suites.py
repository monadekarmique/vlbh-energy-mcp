"""Des bulles du chat, choisies par Patrick, deviennent un savoir de DiGiSha (digisha, 14.12.2026, carte f8629bdf).

Patrick, 14.12.2026 : « j'aimerais qu'il soit possible de définir sur Clé électro une suite de chat comme le savoir à ajouter
à DiGiSha » ; « je touche les bulles qui doivent être ajoutées ? », « Les deux », « Choisi à l'enregistrement »."""
import asyncio
import json

import pytest
from fastapi import HTTPException

from routers import digisha as dg
from routers import digisha_savoirs as sv
from routers import digisha_suites as su

# Deux suites comme digisha_suites_savoir les rend (pose 2026-12-14e, jouée à blanc le 14.12 à 10h38), plus une illisible.
SUITES = [
    {"suite_id": "11111111-1111-1111-1111-111111111111", "titre": "Sarcasme en trois générations", "stade": 4,
     "resume": "- G1 à G3 validées : Black Magick, Spell.\n- « la libération passe d'abord par le fond » (Patrick).",
     "bulles": [{"role": "user", "texte": "Je viens de valider G1 à G3", "heure": "10h31"},
                {"role": "assistant", "texte": "Les trois générations portent Spell.", "heure": "10h32"},
                {"role": "inconnu", "texte": "écartée"}],
     "app": "cle_electro", "cree_le": "2026-12-14T09:40:00+00:00"},
    {"suite_id": "22222222-2222-2222-2222-222222222222", "titre": "Phases de l'onglet Épuisement", "stade": 2,
     "resume": "Survie, Pouvoir, Expression, Déconnexion.", "bulles": [{"role": "user", "texte": "Les phases ?"}],
     "app": "cle_electro", "cree_le": "2026-12-14T09:45:00+00:00"},
    {"suite_id": "33333333-3333-3333-3333-333333333333", "titre": "Sarcasme en trois générations", "stade": 4,
     "resume": "Le même titre, un autre jour.", "bulles": [{"role": "user", "texte": "encore"}],
     "app": None, "cree_le": "2026-12-15T08:00:00+00:00"},
    {"suite_id": "44444444-4444-4444-4444-444444444444", "titre": "Stade impossible", "stade": 9, "resume": "x",
     "bulles": [{"role": "user", "texte": "x"}], "cree_le": "2026-12-14T09:00:00+00:00"},
]


@pytest.fixture(autouse=True)
def _sans_vivant():
    sv.VIVANTS.pop(su.SUITES_ID, None)
    su._cache["t"] = 0.0
    yield
    sv.VIVANTS.pop(su.SUITES_ID, None)
    su._cache["t"] = 0.0


def test_les_bulles_illisibles_sont_ecartees():
    b = su.bulles_lisibles([{"role": "user", "texte": "  oui  ", "heure": " 10h31 "}, {"role": "assistant", "texte": ""},
                            {"role": "system", "texte": "non"}, "pas une bulle", {"role": "assistant", "texte": "bien"}])
    assert b == [{"role": "user", "texte": "oui", "heure": "10h31"}, {"role": "assistant", "texte": "bien"}]
    assert su.ligne_de_bulle(b[0]) == "[10h31] Patrick : oui" and su.ligne_de_bulle(b[1]) == "DiGiSha : bien"
    assert su.bulles_lisibles(None) == []


def test_chaque_suite_est_lue_a_partir_de_son_stade_resume_puis_bulles():
    savoir = su.savoir_des_suites(SUITES)
    assert [v["stade"] for v in savoir["versions"]] == [2, 4]
    st4 = {e["cle"]: e for e in savoir["versions"][1]["entrees"]}
    assert set(st4) == {"Sarcasme en trois générations", "Sarcasme en trois générations › bulles",
                        "Sarcasme en trois générations (15.12.2026)", "Sarcasme en trois générations (15.12.2026) › bulles"}
    r = st4["Sarcasme en trois générations"]
    assert r["genre"] == "suite de chat — résumé validé par Patrick" and r["enregistree_le"] == "14.12.2026"
    assert r["bulles"] == 2 and r["mot_pour_mot"] == "cherche « Sarcasme en trois générations › bulles »"
    assert st4["Sarcasme en trois générations › bulles"]["bulles"] == [
        "[10h31] Patrick : Je viens de valider G1 à G3", "[10h32] DiGiSha : Les trois générations portent Spell."]
    assert su.savoir_des_suites([]) is None and su.savoir_des_suites(None) is None


def test_le_savoir_vivant_se_cherche_au_stade_choisi():
    async def rpc(nom, corps, timeout=10):
        assert nom == "digisha_suites_savoir"
        return SUITES
    asyncio.run(su.suites(rpc))
    assert su.SUITES_ID in sv.VIVANTS
    assert su.SUITES_ID in sv.outil(2)["input_schema"]["properties"]["savoir"]["enum"]
    en_st2 = json.loads(sv.chercher(su.SUITES_ID, "phases Épuisement", 2))
    assert [r["entree"]["cle"] for r in en_st2["resultats"]][0] == "Phases de l'onglet Épuisement"
    assert json.loads(sv.chercher(su.SUITES_ID, "Sarcasme", 3)).get("trouves", 0) == 0
    en_st4 = json.loads(sv.chercher(su.SUITES_ID, "Sarcasme en trois générations", 4))
    assert en_st4["resultats"][0]["entree"]["genre"] == "suite de chat — résumé validé par Patrick"


def test_une_panne_garde_le_dernier_savoir_et_une_base_vide_le_retire():
    async def rpc_suites(nom, corps, timeout=10):
        return SUITES

    async def rpc_panne(nom, corps, timeout=10):
        return None

    async def rpc_vide(nom, corps, timeout=10):
        return []
    asyncio.run(su.suites(rpc_suites))
    asyncio.run(su.suites(rpc_vide))               # dans les 5 minutes : pas relu
    assert su.SUITES_ID in sv.VIVANTS
    asyncio.run(su.suites(rpc_panne, force=True))  # panne : on garde
    assert su.SUITES_ID in sv.VIVANTS
    asyncio.run(su.suites(rpc_vide, force=True))   # plus aucune suite : le savoir s'en va
    assert su.SUITES_ID not in sv.VIVANTS


def test_la_proposition_de_digisha_se_lit_titre_puis_resume():
    p = su.lire_proposition("TITRE : « Sarcasme en trois générations »\nRÉSUMÉ :\n- G1 validée\n- G2 validée")
    assert p == {"titre": "Sarcasme en trois générations", "resume": "- G1 validée\n- G2 validée"}
    p = su.lire_proposition("TITRE : Court\nRÉSUMÉ : tout sur une ligne")
    assert p == {"titre": "Court", "resume": "tout sur une ligne"}
    assert su.lire_proposition("un texte hors forme") == {"titre": "", "resume": "un texte hors forme"}


def test_le_texte_donne_au_modele_est_borne():
    bulles = [{"role": "user", "texte": "x" * 50_000}, {"role": "assistant", "texte": "y" * 50_000},
              {"role": "user", "texte": "z" * 50_000}]
    t = su.texte_pour_resume(bulles)
    assert t.startswith("Patrick : xxx") and t.endswith("(… 1 bulle(s) de plus, non lues ici)")


def _faux_rpc(appels, owner=True, retour="55555555-5555-5555-5555-555555555555"):
    async def rpc(authorization, nom, corps, timeout=10):
        appels.append((nom, corps))
        if nom == "is_owner_st6":
            return owner if authorization == "Bearer patrick" else False
        return retour
    return rpc


def test_enregistrer_est_reserve_a_patrick_et_relit_le_savoir(monkeypatch):
    appels, relus = [], []
    monkeypatch.setattr(dg, "_rpc_personne", _faux_rpc(appels))

    async def service(nom, corps, timeout=10):
        relus.append(nom)
        return SUITES[:1]
    monkeypatch.setattr(dg, "_rpc_service", service)
    corps = dg.SuiteEnregistrerRequest(titre=" Sarcasme ", stade=4, resume=" Le résumé. ", app="cle_electro",
                                       bulles=[{"role": "user", "texte": "oui", "heure": "10h31"}])
    r = asyncio.run(dg.suite_enregistrer(corps, "Bearer patrick"))
    assert r == {"suite_id": "55555555-5555-5555-5555-555555555555", "stade": 4, "bulles": 1}
    nom, envoye = appels[-1]
    assert nom == "digisha_suite_savoir_enregistrer"
    assert envoye == {"p_titre": "Sarcasme", "p_stade": 4, "p_resume": "Le résumé.", "p_app": "cle_electro",
                      "p_bulles": [{"role": "user", "texte": "oui", "heure": "10h31"}]}
    assert relus == ["digisha_suites_savoir"] and su.SUITES_ID in sv.VIVANTS
    with pytest.raises(HTTPException) as e:
        asyncio.run(dg.suite_enregistrer(corps, "Bearer anne"))
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:
        asyncio.run(dg.suite_resumer(dg.SuiteResumerRequest(bulles=[{"role": "user", "texte": "x"}]), None))
    assert e.value.status_code == 403


def test_une_base_qui_refuse_ne_se_dit_pas_gardee(monkeypatch):
    monkeypatch.setattr(dg, "_rpc_personne", _faux_rpc([], retour=None))
    corps = dg.SuiteEnregistrerRequest(titre="t", stade=1, resume="r", bulles=[{"role": "assistant", "texte": "b"}])
    with pytest.raises(HTTPException) as e:
        asyncio.run(dg.suite_enregistrer(corps, "Bearer patrick"))
    assert e.value.status_code == 502


def test_le_stade_va_de_1_a_6():
    for stade in (0, 7):
        with pytest.raises(Exception):
            dg.SuiteEnregistrerRequest(titre="t", stade=stade, resume="r", bulles=[{"role": "user", "texte": "b"}])
