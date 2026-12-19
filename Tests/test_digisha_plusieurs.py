"""Un décodage DiGiSha pour plusieurs personnes à la fois (digisha, 17.12.2026, carte fc3f1472).

Patrick, 17.12 : « sur CléElectro j'aimerais faire le traitement pour plusieurs personnes en même temps » ; ce que chacune
lit, tranché dans la fenêtre digisha : « Tronc + sa partie ». Le banc joue /digisha/accompagnement avec le vrai dépôt devant
une base de théâtre (comme test_digisha_videotheque_jointe) : chacune reçoit le tronc et SA partie, jamais celle d'une autre.
Les prénoms du banc sont inventés."""
import asyncio
import json as json_

import httpx
import pytest
from fastapi import HTTPException

from routers import digisha as d
from routers import digisha_plusieurs as pl

MOI = "11111111-1111-4111-8111-111111111111"
A = "aaaaaaaa-1111-4111-8111-111111111111"          # Iris : j'en suis l'accompagnante
B = "bbbbbbbb-2222-4222-8222-222222222222"          # Léa : dans mes fils lisibles
C = "cccccccc-3333-4333-8333-333333333333"          # une fiche qui n'est pas à moi
X = "dddddddd-4444-4444-8444-444444444444"          # une fiche qui n'existe pas
FICHES = {
    A: {"consultante_id": A, "first_name": "Iris", "self_praticienne_svlbh_id": None, "accompagnante_svlbh_id": MOI},
    B: {"consultante_id": B, "first_name": "Léa", "self_praticienne_svlbh_id": None, "accompagnante_svlbh_id": None},
    C: {"consultante_id": C, "first_name": "Zoé", "self_praticienne_svlbh_id": None, "accompagnante_svlbh_id": None},
}
# Deux ST0 que Patrick (MOI, en ST6) est seul à lire, et une ST0 qui a une accompagnante (19.12.2026).
E1 = "eeeeeeee-1111-4111-8111-111111111111"
E2 = "eeeeeeee-2222-4222-8222-222222222222"
E3 = "eeeeeeee-3333-4333-8333-333333333333"
AUTRE = "99999999-9999-4999-8999-999999999999"
FICHES.update({
    E1: {"consultante_id": E1, "first_name": "L'étrier de Nora", "parcours": "ST0", "self_praticienne_svlbh_id": None,
         "accompagnante_svlbh_id": MOI, "praticienne_svlbh_id": MOI, "referrer_svlbh_id": None,
         "collaborating_praticienne_ids": []},
    E2: {"consultante_id": E2, "first_name": "L'étrier de Sami", "parcours": "ST0", "self_praticienne_svlbh_id": None,
         "accompagnante_svlbh_id": MOI, "praticienne_svlbh_id": MOI, "referrer_svlbh_id": None,
         "collaborating_praticienne_ids": []},
    E3: {"consultante_id": E3, "first_name": "L'étrier de Yan", "parcours": "ST0", "self_praticienne_svlbh_id": None,
         "accompagnante_svlbh_id": AUTRE, "praticienne_svlbh_id": MOI, "referrer_svlbh_id": None,
         "collaborating_praticienne_ids": []},
})
REPONSE = ("Le tronc : libérer la forme énergétique protéique, pour toutes.\n\n"
           "⟦Partie 1 : Iris⟧\nSa lignée maternelle porte la forme depuis trois générations.\n\n"
           "⟦Partie 2 : Léa⟧\nSon foie répond en premier.")


class _Base:
    def __init__(self):
        self.rpc = {"digisha_fil_deposer": (200, "33333333-3333-4333-8333-333333333333"), "is_owner_st6": (200, False),
                    "fils_lisibles": (200, [B])}
        self.modele, self.appels, self.lus = [], [], []
        self.reponse = REPONSE

    async def post(self, url, json=None, headers=None, timeout=None, content=None, **kw):
        if url == d.ANTHROPIC_URL:
            self.modele.append(json)
            return httpx.Response(200, json={"content": [{"type": "text", "text": self.reponse}], "stop_reason": "end_turn",
                                             "usage": {"input_tokens": 1, "output_tokens": 1}})
        assert "/rest/v1/rpc/" in url, url
        nom = url.rsplit("/", 1)[1]
        self.appels.append((nom, json))
        code, corps = self.rpc.get(nom, (200, None))
        return httpx.Response(code, content=json_.dumps(corps).encode(), headers={"content-type": "application/json"})

    def appel(self, nom):
        return [c for n, c in self.appels if n == nom]


@pytest.fixture
def base(monkeypatch):
    b = _Base()
    b.ident = {"svlbh_id": MOI, "uid": "u", "stx": "ST4"}

    async def rien(*a, **k):
        return None

    async def ident(*a, **k):
        return dict(b.ident)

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

    async def contexte(authorization, cid, canal, qui=None):
        return f"séances de {FICHES.get(cid, {}).get('first_name', '?')}"

    async def lire(chemin, timeout=10):
        b.lus.append(chemin)
        if chemin.startswith("consultante_record?") and "consultante_id=eq." in chemin:
            i = chemin.split("consultante_id=eq.", 1)[1]
            return [dict(FICHES[i])] if i in FICHES else []
        if chemin.startswith("consultante_record?"):
            ids = chemin.split("consultante_id=in.(", 1)[1].rstrip(")").split(",")
            return [dict(FICHES[i]) for i in ids if i in FICHES]
        return []
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setenv("DIGISHA_SUPABASE_URL", "https://base.test")
    monkeypatch.setenv("DIGISHA_SUPABASE_SERVICE_KEY", "cle-serveur")
    for nom, f in {"authorize_caller": rien, "gate_subscription": ident, "fetch_prompt": prompt,
                   "_compter_accompagnement": zero, "preparer_historique": historique, "canal_digisha": canal,
                   "contexte_personne": contexte, "relecture_pour": vide, "savoir_pour": vide,
                   "fetch_banque_qr": liste, "lexique_patrick": vide, "journaliser_cout": rien, "log_exchange": rien,
                   "_lire_service": lire}.items():
        monkeypatch.setattr(d, nom, f)
    monkeypatch.setattr(d, "journaliser_usage", lambda *a, **k: None)
    monkeypatch.setattr(d, "passer_en_5_5", lambda payload, svlbh: payload["model"])
    monkeypatch.setattr(d, "_http", lambda: b)
    return b


def _accompagnement(**k):
    k.setdefault("a_propos", "decodage")
    body = d.AccompagnementRequest(messages=[d.ChatTurn(role="user", content="Libérer la forme du prion")], **k)
    return asyncio.run(d.digisha_accompagnement(request=None, body=body, x_digisha_token=None, authorization="Bearer t"))


def _systeme(base) -> str:
    """Tout ce que le modèle lit : le système et les messages (un bloc « du tour » rejoint le dernier message, ranger_pour_cache)."""
    p = base.modele[-1]
    textes = [b.get("text", "") for b in p["system"]]
    for m in p["messages"]:
        c = m["content"]
        textes += [c] if isinstance(c, str) else [b.get("text", "") for b in c if isinstance(b, dict)]
    return "\n".join(textes)


def _depots(base) -> dict[str, str]:
    return {c["p_consultante"]: c["p_reponse"] for c in base.appel("digisha_fil_deposer")}


# ── Ce que chacune lit ───────────────────────────────────────────────────────────────────────────────────────────────────

def test_chacune_recoit_le_tronc_et_sa_partie_jamais_celle_d_une_autre(base):
    r = _accompagnement(fil_consultante_ids=[A, B])
    depots = _depots(base)
    assert set(depots) == {A, B}
    assert depots[A] == ("Le tronc : libérer la forme énergétique protéique, pour toutes.\n\n"
                         "**Pour Iris**\nSa lignée maternelle porte la forme depuis trois générations.")
    assert depots[B] == ("Le tronc : libérer la forme énergétique protéique, pour toutes.\n\n"
                         "**Pour Léa**\nSon foie répond en premier.")
    assert "foie" not in depots[A] and "Léa" not in depots[A]
    assert "lignée" not in depots[B] and "Iris" not in depots[B]
    assert all("⟦" not in t for t in depots.values())
    assert r.gardes == [{"consultante_id": A, "garde": True, "partie": True},
                        {"consultante_id": B, "garde": True, "partie": True}]
    assert r.non_garde is False


def test_la_praticienne_voit_toute_la_reponse_chaque_partie_sous_son_prenom(base):
    r = _accompagnement(fil_consultante_ids=[A, B])
    assert r.reply == ("Le tronc : libérer la forme énergétique protéique, pour toutes.\n\n"
                       "**Pour Iris**\nSa lignée maternelle porte la forme depuis trois générations.\n\n"
                       "**Pour Léa**\nSon foie répond en premier.")


def test_le_modele_lit_les_seances_de_chacune_et_la_forme_a_rendre(base):
    _accompagnement(fil_consultante_ids=[A, B])
    s = _systeme(base)
    assert "un décodage POUR plusieurs personnes à la fois" in s and "1. Iris\n2. Léa" in s
    assert "⟦Partie n : Prénom⟧" in s and "jamais la partie d'une autre" in s
    assert "## Personne 1 — Iris" in s and "séances de Iris" in s
    assert "## Personne 2 — Léa" in s and "séances de Léa" in s
    assert "un décodage POUR elle\n" not in s                     # pas la consigne d'une seule


def test_le_tour_n_entre_pas_au_journal_des_conversations(base):
    body = d.AccompagnementRequest(messages=[d.ChatTurn(role="user", content="q")], a_propos="decodage",
                                   fil_consultante_ids=[A, B])
    assert d.journal_permis(body) is False


# ── Quand la réponse ne se découpe pas ───────────────────────────────────────────────────────────────────────────────

def test_sans_ligne_de_partie_rien_ne_part_chez_personne_et_cela_se_dit(base):
    base.reponse = "Un décodage d'un seul bloc, qui parle d'Iris et de Léa ensemble."
    r = _accompagnement(fil_consultante_ids=[A, B])
    assert base.appel("digisha_fil_deposer") == []
    assert r.gardes == [{"consultante_id": A, "garde": False, "partie": False},
                        {"consultante_id": B, "garde": False, "partie": False}]
    assert r.non_garde is True and pl.MOTIF_SANS_PARTIES in r.non_garde_motif
    assert r.reply == base.reponse                                 # la praticienne le voit quand même


def test_une_partie_manquante_ne_laisse_que_le_tronc_et_cela_se_dit(base):
    base.reponse = "Tronc commun.\n\n⟦Partie 1 : Iris⟧\nPour elle seule."
    r = _accompagnement(fil_consultante_ids=[A, B])
    depots = _depots(base)
    assert depots[A] == "Tronc commun.\n\n**Pour Iris**\nPour elle seule."
    assert depots[B] == "Tronc commun."
    assert r.gardes[1] == {"consultante_id": B, "garde": True, "partie": False}
    assert r.non_garde is True and pl.MOTIF_PARTIE_MANQUE in r.non_garde_motif


def test_un_depot_refuse_chez_l_une_se_lit_dans_gardes(base):
    async def post_sauf_b(url, json=None, **kw):
        if url.endswith("/digisha_fil_deposer") and json["p_consultante"] == B:
            return httpx.Response(400, content=b'{"message":"refus"}', headers={"content-type": "application/json"})
        return await _Base.post(base, url, json=json, **kw)
    base.post = post_sauf_b
    r = _accompagnement(fil_consultante_ids=[A, B])
    assert [g["garde"] for g in r.gardes] == [True, False]
    assert r.non_garde is True


# ── Les refus, tous avant le modèle ──────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("k, detail", [
    ({"fil_consultante_ids": [A]}, "de 2 à 10"),
    ({"fil_consultante_ids": [A, B, C, X] * 3}, "de 2 à 10"),
    ({"fil_consultante_ids": [A, A.upper()]}, "la même personne deux fois"),
    ({"fil_consultante_ids": [A, "pas-un-id"]}, "des identifiants de fiche"),
    ({"fil_consultante_ids": [A, B], "fil_consultante_id": A}, "pas les deux"),
    ({"fil_consultante_ids": [A, B], "a_propos": "relecture"}, "seulement pour un décodage"),
    ({"fil_consultante_ids": [A, B], "a_propos": None}, "seulement pour un décodage"),
])
def test_la_forme_se_refuse_en_422(base, k, detail):
    with pytest.raises(HTTPException) as e:
        _accompagnement(**k)
    assert e.value.status_code == 422 and detail in e.value.detail
    assert base.modele == [] and base.appel("digisha_fil_deposer") == []


@pytest.mark.parametrize("ids", [[A, C], [A, X], [X, B]])
def test_une_personne_qui_n_est_pas_a_elle_refuse_tout_en_403_sans_dire_laquelle(base, ids):
    with pytest.raises(HTTPException) as e:
        _accompagnement(fil_consultante_ids=ids)
    assert e.value.status_code == 403 and e.value.detail == "une de ces personnes n'est pas la tienne à accompagner"
    assert base.modele == [] and base.appel("digisha_fil_deposer") == []


def test_le_proprietaire_decode_pour_toutes(base):
    base.rpc["is_owner_st6"] = (200, True)
    base.rpc["fils_lisibles"] = (200, [])
    base.reponse = "T.\n⟦Partie 1 : Iris⟧\nI.\n⟦Partie 2 : Zoé⟧\nZ."
    r = _accompagnement(fil_consultante_ids=[A, C])
    assert [g["garde"] for g in r.gardes] == [True, True]


def test_en_voir_comme_le_decodage_pour_plusieurs_se_refuse(base):
    base.ident["voir_comme"] = {"cible": "x"}
    with pytest.raises(HTTPException) as e:
        _accompagnement(fil_consultante_ids=[A, B])
    assert e.value.status_code == 403 and base.modele == []


def test_sans_le_champ_le_decodage_pour_une_reste_tel_quel(base):
    base.reponse = "Pour elle."
    r = _accompagnement(fil_consultante_id=A)
    (depot,) = base.appel("digisha_fil_deposer")
    assert depot["p_consultante"] == A and depot["p_reponse"] == "Pour elle." and r.gardes is None
    assert "un décodage POUR elle\n" in _systeme(base)


# ── Les règles seules ────────────────────────────────────────────────────────────────────────────────────────────────

def test_une_partie_hors_de_la_liste_ou_en_double_ne_part_chez_personne():
    tronc, parties = pl.decouper("T\n⟦Partie 3 : Autre⟧\nhors liste\n⟦Partie 1⟧\nun\n⟦Partie 2⟧\ndeux\n⟦Partie 2⟧\nencore", 2)
    assert tronc == "T" and parties == {1: "un"}


def test_la_ligne_de_partie_se_reconnait_seule_sur_sa_ligne():
    assert pl.decouper("Le mot ⟦Partie 1⟧ dans une phrase ne coupe rien.", 2) is None
    assert pl.decouper("T\n  ⟦ partie 1 : Iris ⟧  \nI", 1) == ("T", {1: "I"})


def test_peut_ecrire_suit_la_porte_du_depot_en_base():
    f = {"consultante_id": A, "self_praticienne_svlbh_id": None, "accompagnante_svlbh_id": None}
    assert not pl.peut_ecrire(f, MOI, False, set())
    assert pl.peut_ecrire(f, MOI, True, set())
    assert pl.peut_ecrire(f, MOI, False, {A})
    assert pl.peut_ecrire(dict(f, accompagnante_svlbh_id=MOI.upper()), MOI, False, set())
    assert pl.peut_ecrire(dict(f, self_praticienne_svlbh_id=MOI), MOI, False, set())
    assert not pl.peut_ecrire(None, MOI, True, {A})


# ── Des ST0 que Patrick est seul à lire (19.12.2026) ─────────────────────────────────────────────────────────────────────
# Patrick : « Etrier Renata et Etrier Ranata sont des ST0 qui ne sont pas distribués et donc je suis le seul relecteur ».

def _patrick(base):
    base.ident["stx"] = "ST6"
    base.rpc["is_owner_st6"] = (200, True)
    base.rpc["fils_lisibles"] = (200, [])


def test_pour_des_st0_que_patrick_seul_lit_il_nomme_qui_il_veut_et_elle_lui_ecrit(base):
    _patrick(base)
    _accompagnement(fil_consultante_ids=[E1, E2])
    s = _systeme(base)
    assert "que Patrick seul lit" in s and "Nomme qui il nomme, partout, tronc compris" in s
    assert "n'est pas une personne : c'est un pattern de décodage" in s and "Tu n'écris donc jamais à un pattern" in s
    assert "1. L'étrier de Nora\n2. L'étrier de Sami" in s
    assert "## Pattern 1 — L'étrier de Nora" in s and "## Personne 1" not in s
    assert "Aucun prénom" not in s and "ne nomme aucune autre personne" not in s and "elles le liront" not in s
    assert len(base.appel("digisha_fil_deposer")) == 2                 # rangé chez chacune, comme avant


@pytest.mark.parametrize("ids", [[E1, E3], [E1, A]])
def test_une_seule_fiche_lue_par_une_autre_garde_la_consigne_stricte(base, ids):
    _patrick(base)
    _accompagnement(fil_consultante_ids=ids)
    s = _systeme(base)
    assert "Aucun prénom" in s and "que Patrick seul lit" not in s and "pattern de décodage" not in s
    assert "## Personne 1" in s


def test_une_praticienne_n_a_jamais_la_consigne_de_patrick_seul(base):
    base.rpc["fils_lisibles"] = (200, [E1, E2])
    _accompagnement(fil_consultante_ids=[E1, E2])
    assert "que Patrick seul lit" not in _systeme(base)


def test_pour_une_seule_st0_que_patrick_seul_lit(base):
    _patrick(base)
    base.reponse = "Pour la fiche."
    _accompagnement(fil_consultante_id=E1)
    s = _systeme(base)
    assert "un décodage sur un ST0 chaud, que Patrick seul lit" in s and "un décodage POUR elle\n" not in s
    assert "n'est pas une personne : c'est un pattern de décodage" in s
    (depot,) = base.appel("digisha_fil_deposer")
    assert depot["p_consultante"] == E1


def test_pour_une_seule_fiche_lue_par_une_autre_la_consigne_d_avant(base):
    _patrick(base)
    _accompagnement(fil_consultante_id=E3)
    s = _systeme(base)
    assert "un décodage POUR elle\n" in s and "que Patrick seul lit" not in s


def test_sous_st6_pas_de_lecture_en_plus(base):
    base.reponse = "Pour elle."
    _accompagnement(fil_consultante_id=E1)
    assert not any("consultante_id=eq." in l for l in base.lus)
    assert "un décodage POUR elle\n" in _systeme(base)


@pytest.mark.parametrize("change", [
    {"parcours": "ST1"}, {"self_praticienne_svlbh_id": AUTRE}, {"accompagnante_svlbh_id": AUTRE},
    {"praticienne_svlbh_id": AUTRE}, {"referrer_svlbh_id": AUTRE}, {"collaborating_praticienne_ids": [AUTRE]},
    {"collaborating_praticienne_ids": {"x": AUTRE}},
])
def test_lue_par_patrick_seul_tout_doute_est_non(change):
    assert pl.lue_par_patrick_seul(FICHES[E1], MOI) is True
    assert pl.lue_par_patrick_seul({**FICHES[E1], **change}, MOI) is False
    assert pl.lue_par_patrick_seul(FICHES[E1], "") is False and pl.lue_par_patrick_seul(None, MOI) is False


# ── L'en-tête « Pour Prénom » que le modèle écrit lui-même (mesuré le 19.12.2026, 17h36) ───────────────────────────────

ENTETES = ("Le tronc.\n\n**Pour Iris**\n⟦Partie 1 : Iris⟧\nI.\n\n**Pour Léa**\n\n⟦Partie 2 : Léa⟧\n**Pour Léa**\nL.")


def test_l_en_tete_du_modele_ne_passe_pas_chez_l_autre():
    tronc, parties = pl.decouper(ENTETES, 2)
    assert tronc == "Le tronc." and parties == {1: "I.", 2: "L."}


def test_la_praticienne_ne_voit_pas_d_en_tete_double():
    t = pl.texte_entier(ENTETES, [{"prenom": "Iris"}, {"prenom": "Léa"}])
    assert t.count("**Pour Iris**") == 1 and t.count("**Pour Léa**") == 1


def test_chez_chacune_ni_l_en_tete_de_l_autre_ni_un_double(base):
    base.reponse = ENTETES
    _accompagnement(fil_consultante_ids=[A, B])
    dep = _depots(base)
    assert "Léa" not in dep[A] and dep[A].count("**Pour Iris**") == 1
    assert "Iris" not in dep[B] and dep[B].count("**Pour Léa**") == 1


def test_les_deux_consignes_disent_de_ne_pas_ecrire_l_en_tete():
    p = [{"prenom": "Iris"}, {"prenom": "Léa"}]
    assert pl.SANS_ENTETE in pl.cadre(p) and pl.SANS_ENTETE in pl.cadre(p, patrick_seul=True)


# ── Le savoir du Cercle écrit sur la fiche même (19.12.2026, « SAVOIR : » de 09h14 manquant à 17h47) ────────────────────

def _exclusions(base, monkeypatch, **k):
    vus = []

    async def savoir(question, exclure_fiche=None, exclure_svlbh=None):
        vus.append(exclure_fiche)
        return ""
    monkeypatch.setattr(d, "savoir_pour", savoir)
    _accompagnement(**k)
    return vus


def test_pour_des_fiches_que_patrick_seul_lit_le_savoir_ecrit_sur_elles_revient(base, monkeypatch):
    _patrick(base)
    assert _exclusions(base, monkeypatch, fil_consultante_ids=[E1, E2]) == [None]


def test_pour_une_seule_fiche_que_patrick_seul_lit_aussi(base, monkeypatch):
    _patrick(base)
    assert _exclusions(base, monkeypatch, fil_consultante_id=E1) == [None]


def test_des_qu_une_autre_lit_la_fiche_ecrite_reste_exclue(base, monkeypatch):
    _patrick(base)
    assert _exclusions(base, monkeypatch, fil_consultante_ids=[E1, E3]) == [E1]
    assert _exclusions(base, monkeypatch, fil_consultante_id=E3) == [E3]
