"""Le canal choisi dans l'app (sélecteur z1 → z12 de l'accueil Chroma 5 porté sur DiGiSha, DEC Patrick 17.10.2026) :
honoré dès ST3, jamais pour une ST2 (son canal est z1, elle travaille sur son Âme), jamais hors de la forme « zN »."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from routers.digisha import canal_choisi  # noqa: E402


def test_st6_choisit_son_canal():
    assert canal_choisi("z8", "ST6") == "z8"
    assert canal_choisi(" Z12 ", "ST4") == "z12"
    assert canal_choisi("z3", "ST3") == "z3"


def test_st2_et_st1_gardent_la_regle_de_la_base():
    assert canal_choisi("z4", "ST2") is None
    assert canal_choisi("z1", "ST1") is None
    assert canal_choisi("z2", None) is None
    assert canal_choisi("z2", "") is None


def test_forme_invalide_ignoree():
    assert canal_choisi(None, "ST6") is None
    assert canal_choisi("", "ST6") is None
    assert canal_choisi("z0", "ST6") is None
    assert canal_choisi("z123", "ST6") is None
    assert canal_choisi("canal z3", "ST6") is None
    assert canal_choisi("z3; drop", "ST6") is None


# ── Le serveur ferme ce que le menu cache : une porte de list_portes(), B2C seul pour une proxy ───────────────────
import asyncio  # noqa: E402

import pytest  # noqa: E402

from routers import digisha as d  # noqa: E402

PORTES = [{"id": "z1", "libelle": "L'Âme", "segment": "B2C", "zone": None},
          {"id": "z2", "libelle": "Ma famille d'Âmes", "segment": "B2C", "zone": None},
          {"id": "z3", "libelle": "Ma Monade", "segment": "B2B", "zone": None},
          {"id": "z12", "libelle": "z12", "segment": None, "zone": "z12"}]


def test_porte_permise_regle_du_selecteur():
    assert d.porte_permise(PORTES, "z2", proxy=True)                  # B2C : ouverte à la proxy
    assert not d.porte_permise(PORTES, "z3", proxy=True)              # « Anne ne devrait voir ni z3, ni z4, ni z5 »
    assert not d.porte_permise(PORTES, "z12", proxy=True)
    assert d.porte_permise(PORTES, "z3", proxy=False) and d.porte_permise(PORTES, "z12", proxy=False)
    assert not d.porte_permise(PORTES, "z3", proxy=None)              # rôle illisible : seul le B2C passe
    assert not d.porte_permise(PORTES, "z13", proxy=False)            # hors du sélecteur
    assert not d.porte_permise(PORTES, "z99", proxy=False)
    assert not d.porte_permise(None, "z1", proxy=False)               # catalogue illisible : rien


def _base(monkeypatch, portes, role, appels):
    async def rpc(auth, nom, corps, timeout=10):
        appels.append(nom)
        return {"digisha_canaux": portes, "effective_svlbh_id": "e4f77c12-aeda-4dac-b653-3d6514a6e0c0",
                "digisha_canal": "z4"}.get(nom)

    async def proxy(auth):
        appels.append("fiche_role")
        return role

    monkeypatch.setattr(d, "_rpc_personne", rpc)
    monkeypatch.setattr(d, "est_proxy", proxy)


def _canal(choisi, stx="ST4"):
    return asyncio.run(d.canal_digisha("Bearer t", "e4f77c12-aeda-4dac-b653-3d6514a6e0c0", False, choisi=choisi, stx=stx))


def test_canal_digisha_honore_une_porte_permise(monkeypatch):
    appels = []
    _base(monkeypatch, PORTES, False, appels)
    assert _canal("z3") == "z3" and appels == ["digisha_canaux", "fiche_role"]
    appels.clear()
    assert _canal("z1") == "z1" and appels == ["digisha_canaux"]       # B2C : le rôle n'est pas lu


def test_canal_digisha_refuse_retombe_sur_la_base(monkeypatch):
    appels = []
    _base(monkeypatch, PORTES, True, appels)
    assert _canal("z12") == "z4"                                       # proxy : z12 refusé, digisha_canal décide
    _base(monkeypatch, PORTES, False, appels)
    assert _canal("z42") == "z4"                                       # pas une porte du sélecteur
    _base(monkeypatch, None, False, appels)
    assert _canal("z3") == "z4"                                        # digisha_canaux en panne : la base décide
    _base(monkeypatch, PORTES, None, appels)
    assert _canal("z3") == "z4"                                        # rôle illisible : hors B2C refusé
    assert _canal("z2") == "z2"                                        # … le B2C reste permis


def test_est_proxy_lit_le_role_de_l_identite_effective(monkeypatch):
    vus = []

    class _Client:
        def __init__(self, code, lignes):
            self.code, self.lignes = code, lignes

        async def get(self, url, params=None, headers=None, timeout=None):
            vus.append((url.rsplit("/", 1)[-1], params["svlbh_id"], headers["Authorization"]))
            code, lignes = self.code, self.lignes

            class R:
                status_code = code

                def json(self_inner):
                    return lignes
            return R()

    async def rpc(auth, nom, corps, timeout=10):
        return "57BD2F8E-53C5-49F8-A778-ED8C2CD75BCC" if nom == "effective_svlbh_id" else None

    monkeypatch.setenv("DIGISHA_SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setenv("DIGISHA_SUPABASE_SERVICE_KEY", "k")
    monkeypatch.setattr(d, "_rpc_personne", rpc)
    for code, lignes, attendu in ((200, [{"role": "proxy"}], True), (200, [{"role": "praticienne"}], False),
                                  (200, [], False), (500, None, None)):
        monkeypatch.setattr(d, "_http", lambda c=code, l=lignes: _Client(c, l))
        assert asyncio.run(d.est_proxy("Bearer jeton-perso")) is attendu
    assert vus[0] == ("fiche_role", "eq.57bd2f8e-53c5-49f8-a778-ed8c2cd75bcc", "Bearer jeton-perso")

    async def sans_identite(auth, nom, corps, timeout=10):
        return None
    monkeypatch.setattr(d, "_rpc_personne", sans_identite)
    assert asyncio.run(d.est_proxy("Bearer jeton-perso")) is None


# ── Canaux a) (DEC Patrick 21.10.2026) : z6 à z12 au propriétaire seul ; z1 à z5 inchangés ─────────────────────────
# La base d'avant la migration 2026-10-21zz rend z6–z12 dans list_portes() à toute ST3+ : le serveur ferme quand même.
PORTES_TOUTES = PORTES[:3] + [{"id": "z5", "libelle": "z5", "segment": "Hotline", "zone": "cornelia-yoga"}] + [
    {"id": f"z{n}", "libelle": f"z{n}", "segment": None, "zone": f"z{n}"} for n in range(6, 13)]


def test_canal_reserve_z6_a_z12():
    assert all(d.canal_reserve(f"z{n}") for n in range(6, 13))
    assert not any(d.canal_reserve(f"z{n}") for n in range(1, 6))
    # Étendu à z100 le 30.11.2026 (pose 2026-11-30g) : z13 et z60 sont réservés, z101 n'est pas un canal.
    assert d.canal_reserve("z13") and d.canal_reserve("z60") and not d.canal_reserve("z101") and not d.canal_reserve(None)


def _base_proprio(monkeypatch, proprio, appels):
    async def rpc(auth, nom, corps, timeout=10):
        appels.append(nom)
        return {"digisha_canaux": PORTES_TOUTES, "digisha_canal": "z4", "is_owner_st6": proprio}.get(nom)

    async def proxy(auth):
        appels.append("fiche_role")
        return False

    monkeypatch.setattr(d, "_rpc_personne", rpc)
    monkeypatch.setattr(d, "est_proxy", proxy)


@pytest.mark.parametrize("choisi", [f"z{n}" for n in range(6, 13)])
def test_z6_a_z12_ignore_pour_une_autre_personne(monkeypatch, choisi):
    appels = []
    _base_proprio(monkeypatch, False, appels)
    assert _canal(choisi) == "z4"                                      # ignoré : la base décide
    assert appels == ["is_owner_st6", "digisha_canal"]                 # le catalogue n'est même pas lu


def test_z6_a_z12_proprietaire_illisible_ignore(monkeypatch):
    appels = []
    _base_proprio(monkeypatch, None, appels)                           # is_owner_st6 en panne : pas le propriétaire
    assert _canal("z12", stx="ST6") == "z4"


def test_z6_a_z12_honore_pour_le_proprietaire(monkeypatch):
    appels = []
    _base_proprio(monkeypatch, True, appels)
    assert _canal("z12", stx="ST6") == "z12"
    assert appels == ["is_owner_st6", "digisha_canaux", "fiche_role"]
    appels.clear()
    assert _canal("z8", stx="ST6") == "z8"


@pytest.mark.parametrize("choisi", ["z1", "z2", "z3", "z4", "z5"])
def test_z1_a_z5_inchanges_sans_lire_la_propriete(monkeypatch, choisi):
    appels = []
    _base_proprio(monkeypatch, False, appels)
    assert _canal(choisi) == choisi
    assert "is_owner_st6" not in appels


# ── z1 à z100 (Patrick, 30.11.2026 : « nous allons définir z1 à z100 pour le DiGiSha sur Clé Electro ») ─────────────────

def test_canal_choisi_va_jusqu_a_z100():
    assert canal_choisi("z94", "ST6") == "z94"
    assert canal_choisi("z100", "ST6") == "z100"
    assert canal_choisi("z101", "ST6") is None
    assert canal_choisi("z0", "ST6") is None


def test_reserve_du_proprietaire_de_z6_a_z100():
    assert not d.canal_reserve("z1") and not d.canal_reserve("z5")
    assert d.canal_reserve("z6") and d.canal_reserve("z12") and d.canal_reserve("z13")
    assert d.canal_reserve("z60") and d.canal_reserve("z94") and d.canal_reserve("z100")
    assert not d.canal_reserve("z101")


def test_porte_permise_sur_la_liste_digisha_canaux():
    canaux = PORTES + [{"id": f"z{n}", "libelle": None, "segment": None, "zone": None, "au_nom_de": None} for n in range(13, 101)]
    assert d.porte_permise(canaux, "z94", proxy=False)
    assert not d.porte_permise(canaux, "z94", proxy=True)      # sans segment : jamais pour une proxy
    assert d.porte_permise(canaux, "z2", proxy=True)            # les portes d'avant ne changent pas
    assert not d.porte_permise(PORTES, "z94", proxy=False)      # l'ancienne liste ne le connaît pas
