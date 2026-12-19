"""« SAVOIR » en majuscules : gardé comme savoir, sans geste de plus (digisha, 19.12.2026).

Patrick, 19.12.2026 : « on va faire autrement : chaque fois que dans la base Il y a du savoir masjuscule comme ceci : c'est
conservé comme du savoir - j'ai bossé toute la matinée pour rien sinon ». Le banc joue les règles seules, l'enregistrement
devant une base de théâtre, le rattrapage des pages, et le tour de /digisha/accompagnement."""
import asyncio
import json as json_

import httpx
import pytest

from routers import digisha as d
from routers import digisha_savoir_majuscule as sm

PATRICK = "52adbc98-d2b0-4444-b89c-b1311a02a983"

PAGE = ("**Patrick · 09h14 :** SAVOIR : À propos du ciel antérieur (xian tian) – Partie 5\nla Voie de l'Homme\n\n"
        "**DiGiSha :** Je reprends ton texte tel que tu l'as posé. Titre possible : **Ciel antérieur — Partie 5**.\n\n"
        "**Patrick · 09h15 :** Une question sans savoir\n\n"
        "**DiGiSha :** Une réponse.\n\n"
        "**Patrick · 09h16 :** savoir : en minuscules, pas gardé\n\n"
        "**DiGiSha :** Réponse.\n\n"
        "**Patrick · 09h17 :** [photo]\nSAVOIR\nLe Lo Shu porte les huit trigrammes\n\n"
        "**DiGiSha :** Sans titre proposé.")


# ── Les règles seules ────────────────────────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("message, texte", [
    ("SAVOIR : le ciel antérieur", "le ciel antérieur"),
    ("SAVOIR\nEn cas d'acouphène", "En cas d'acouphène"),
    ("  SAVOIR: deux points", "deux points"),
    ("[photo]\nSAVOIR : avec sa photo", "avec sa photo"),
    ("[document : fiche.pdf]\nSAVOIR : avec son document", "avec son document"),
    ("Savoir : en minuscules", None),
    ("Le SAVOIR : au milieu", None),
    ("SAVOIRS : un autre mot", None),
    ("SAVOIR :", None),
    ("", None),
    (None, None),
])
def test_seul_le_mot_savoir_en_majuscules_en_tete_compte(message, texte):
    assert sm.texte_du_savoir(message) == texte


def test_une_page_rend_ses_savoir_avec_le_titre_que_digisha_a_propose():
    assert sm.savoirs_de_la_page(PAGE) == [
        {"heure": "09h14", "texte": "À propos du ciel antérieur (xian tian) – Partie 5\nla Voie de l'Homme",
         "titre": "Ciel antérieur — Partie 5"},
        {"heure": "09h17", "texte": "Le Lo Shu porte les huit trigrammes"},
    ]


def test_le_titre_est_le_sien_ou_sa_premiere_ligne_coupee_sur_un_mot():
    assert sm.corps_enregistrer({"texte": "Le Lo Shu, porte les trigrammes,\nsuite"})["p_titre"] == "Le Lo Shu, porte les trigrammes"
    long = "mot " * 60
    t = sm.titre_de(long)
    assert len(t) <= sm.TITRE_MAX + 1 and t.endswith("…") and not t.endswith(" …")
    assert sm.corps_enregistrer({"texte": "x", "titre": "Proposé"})["p_titre"] == "Proposé"


def test_le_savoir_est_garde_tel_quel_en_st6():
    c = sm.corps_enregistrer({"heure": "09h14", "texte": "Ses mots\ntels quels"})
    assert c == {"p_titre": "Ses mots", "p_stade": 6, "p_resume": "Ses mots\ntels quels",
                 "p_bulles": [{"role": "user", "texte": "Ses mots\ntels quels", "heure": "09h14"}], "p_app": "savoir_majuscule"}


def test_un_long_savoir_tient_dans_la_base_et_sa_bulle_garde_tout():
    long = "x" * 25_000
    c = sm.corps_enregistrer({"texte": long})
    assert len(c["p_resume"]) == 20_000 and c["p_bulles"][0]["texte"] == long


def test_un_savoir_deja_garde_se_reconnait_espaces_et_mot_savoir_mis_a_part():
    gardes = sm.deja_gardes([{"resume": "Le  ciel\nantérieur", "bulles": [{"role": "user", "texte": "SAVOIR : Lo Shu"},
                                                                          {"role": "assistant", "texte": "Sa réponse"}]},
                             "pas une suite", {"resume": None}])
    assert gardes == {"Le ciel antérieur", "Lo Shu"}
    assert sm.empreinte("SAVOIR :  Le ciel antérieur ") in gardes


def test_a_garder_ecarte_le_deja_garde_le_doublon_et_tient_le_plafond():
    pages = [{"payload": {"sections": [{"corps": PAGE}]}},
             {"payload": {"sections": [{"corps": "**Patrick · 10h00 :** SAVOIR : Le Lo Shu porte les huit trigrammes"}]}},
             {"payload": {"sections": [{"corps": "**Patrick · 11h00 :** SAVOIR : un troisième"}]}},
             {"payload": "illisible"}, "illisible"]
    gardes = {"À propos du ciel antérieur (xian tian) – Partie 5 la Voie de l'Homme"}
    assert [s["texte"] for s in sm.a_garder(pages, gardes)] == ["Le Lo Shu porte les huit trigrammes", "un troisième"]
    assert len(sm.a_garder(pages, set(), plafond=1)) == 1


def test_la_ligne_sous_la_reponse_dit_ce_qui_s_est_passe():
    assert sm.ligne_de_reponse({"titre": "T", "suite_id": "x", "schemas": 2}) == \
        "\n\n— Gardé comme savoir (ST6) : « T », avec 2 schémas synoptiques."
    assert sm.ligne_de_reponse({"titre": "T", "suite_id": "x", "schemas": 0}) == "\n\n— Gardé comme savoir (ST6) : « T »."
    assert "déjà gardé" in sm.ligne_de_reponse({"titre": "T", "deja": True})
    assert sm.ligne_de_reponse({"titre": "T", "raison": "la base ne l'a pas pris"}) == \
        "\n\n— Ce SAVOIR n'a pas été gardé : la base ne l'a pas pris."
    assert sm.ligne_de_reponse(None) == ""


# ── L'enregistrement et le rattrapage, devant une base de théâtre ───────────────────────────────────────────────────

class _Base:
    def __init__(self):
        self.suites = []
        self.seances = [{"session_id": "s1"}]
        self.pages = [{"payload": {"sections": [{"corps": PAGE}]}}]
        self.enregistrer = "11111111-aaaa-4aaa-8aaa-111111111111"
        self.lus, self.rpc = [], []

    async def lire(self, chemin, timeout=10):
        self.lus.append(chemin)
        if chemin.startswith("digisha_suite_savoir?"):
            return self.suites
        if chemin.startswith("session?"):
            return self.seances
        if chemin.startswith("session_attachment?"):
            return self.pages
        return []

    async def rpc_personne(self, authorization, nom, corps, timeout=10):
        self.rpc.append((nom, corps))
        if nom == "digisha_suite_savoir_enregistrer":
            if isinstance(self.enregistrer, str):
                self.suites = self.suites + [{"resume": corps["p_resume"], "bulles": corps["p_bulles"]}]
            return self.enregistrer
        return None


@pytest.fixture
def base(monkeypatch):
    b = _Base()

    async def rien(*a, **k):
        return None
    monkeypatch.setattr(d, "_lire_service", b.lire)
    monkeypatch.setattr(d, "_rpc_personne", b.rpc_personne)
    monkeypatch.setattr(d, "_rpc_service", rien)
    return b


def _enregistres(b):
    return [c for n, c in b.rpc if n == "digisha_suite_savoir_enregistrer"]


def test_un_savoir_se_garde_avec_le_jeton_de_patrick(base):
    r = asyncio.run(d.garder_savoir_majuscule("Bearer p", {"heure": "09h14", "texte": "Le Lo Shu"}))
    assert r == {"titre": "Le Lo Shu", "suite_id": base.enregistrer, "schemas": 0}
    (c,) = _enregistres(base)
    assert c["p_stade"] == 6 and c["p_resume"] == "Le Lo Shu" and c["p_app"] == "savoir_majuscule"


def test_ses_schemas_le_suivent(base, monkeypatch):
    async def ranger(a_ranger):
        return [{"chemin": "lexique/suites/x.png"} for _ in a_ranger]
    monkeypatch.setattr(d, "ranger_photos_de_suite", ranger)
    r = asyncio.run(d.garder_savoir_majuscule("Bearer p", {"texte": "Les points VG20 et VB20 → VB2 → IG19"}))
    assert r["schemas"] >= 1 and _enregistres(base)[0]["p_photos"] == [{"chemin": "lexique/suites/x.png"}] * r["schemas"]


def test_un_savoir_deja_garde_ne_l_est_pas_deux_fois(base):
    base.suites = [{"resume": "Le  Lo Shu", "bulles": []}]
    r = asyncio.run(d.garder_savoir_majuscule("Bearer p", {"texte": "Le Lo Shu"}))
    assert r == {"titre": "Le Lo Shu", "deja": True} and _enregistres(base) == []


@pytest.mark.parametrize("panne, raison", [("base", "la base ne l'a pas pris"), ("lecture", "la base n'a pas répondu")])
def test_une_panne_se_dit(base, panne, raison):
    if panne == "base":
        base.enregistrer = None
    else:
        base.suites = None
    r = asyncio.run(d.garder_savoir_majuscule("Bearer p", {"texte": "Le Lo Shu"}))
    assert r == {"titre": "Le Lo Shu", "raison": raison}


def test_le_rattrapage_garde_les_savoir_de_ses_pages_une_seule_fois(base):
    faits = asyncio.run(d.rattraper_savoirs_majuscules("Bearer p", PATRICK))
    assert [f["titre"] for f in faits] == ["Ciel antérieur — Partie 5", "Le Lo Shu porte les huit trigrammes"]
    assert any(l.startswith(f"session?select=session_id&praticienne_svlbh_id=eq.{PATRICK}&notes=like.digisha:*")
               for l in base.lus)
    assert asyncio.run(d.rattraper_savoirs_majuscules("Bearer p", PATRICK)) == []      # le tour d'après : rien de neuf
    assert len(_enregistres(base)) == 2


def test_le_rattrapage_tient_son_plafond(base, monkeypatch):
    monkeypatch.setattr(sm, "RATTRAPAGE_PAR_TOUR", 1)
    asyncio.run(d.rattraper_savoirs_majuscules("Bearer p", PATRICK))
    assert len(_enregistres(base)) == 1


def test_un_seul_rattrapage_a_la_fois(base):
    async def deux():
        async with d._rattrapage:
            return await d.rattraper_savoirs_majuscules("Bearer p", PATRICK)
    assert asyncio.run(deux()) == [] and _enregistres(base) == []


def test_sans_page_ou_base_muette_rien(base):
    base.seances = []
    assert asyncio.run(d.rattraper_savoirs_majuscules("Bearer p", PATRICK)) == []
    base.seances, base.pages = [{"session_id": "s1"}], None
    assert asyncio.run(d.rattraper_savoirs_majuscules("Bearer p", PATRICK)) == []
    assert _enregistres(base) == []


# ── Le tour de /digisha/accompagnement ───────────────────────────────────────────────────────────────────────────────

class _Client:
    def __init__(self, proprio, reponse):
        self.proprio, self.reponse, self.envois = proprio, reponse, []

    async def post(self, url, json=None, headers=None, timeout=None, content=None, **kw):
        if url == d.ANTHROPIC_URL:
            self.envois.append(json)
            return httpx.Response(200, json={"content": [{"type": "text", "text": self.reponse}], "stop_reason": "end_turn",
                                             "usage": {"input_tokens": 1, "output_tokens": 1}})
        nom = url.rsplit("/", 1)[1]
        corps = self.proprio if nom == "is_owner_st6" else None
        return httpx.Response(200, content=json_.dumps(corps).encode(), headers={"content-type": "application/json"})


@pytest.fixture
def tour(monkeypatch, base):
    base.lances = []

    def lancer(authorization, moi):          # le rattrapage en fond : noté au lancement, joué par ses propres tests
        base.lances.append(moi)
        return asyncio.sleep(0)
    monkeypatch.setattr(d, "_rattraper_en_fond", lancer)

    def jouer(message, proprio=True, reponse="Je reprends ton texte. Titre possible : **Le ciel antérieur**."):
        client = _Client(proprio, reponse)

        async def rien(*a, **k):
            return None

        async def ident(*a, **k):
            return {"svlbh_id": PATRICK, "uid": "u", "stx": "ST6" if proprio else "ST4"}

        async def prompt():
            return {"core": "C", "accompagnement_frame": "A", "st3": "S", "version": "t"}

        async def historique(client_, key, msgs, cout=None):
            return None, msgs, 0

        async def zero(*a, **k):
            return 0

        async def vide(*a, **k):
            return ""

        async def liste(*a, **k):
            return []

        async def canal(*a, **k):
            return "z2"
        monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
        for nom, f in {"authorize_caller": rien, "gate_subscription": ident, "fetch_prompt": prompt,
                       "_compter_accompagnement": zero, "preparer_historique": historique, "savoir_pour": vide,
                       "fetch_banque_qr": liste, "journaliser_cout": rien, "log_exchange": rien, "canal_digisha": canal,
                       "contexte_personne": vide, "lexique_patrick": vide, "fil_digisha_deposer": rien,
                       "_rpc_personne": client_rpc(client, base)}.items():
            monkeypatch.setattr(d, nom, f)
        monkeypatch.setattr(d, "refuser_st1", lambda ident: None)
        monkeypatch.setattr(d, "journaliser_usage", lambda *a, **k: None)
        monkeypatch.setattr(d, "passer_en_5_5", lambda payload, svlbh: payload["model"])
        monkeypatch.setattr(d, "_http", lambda: client)
        body = d.AccompagnementRequest(messages=[d.ChatTurn(role="user", content=message)])
        r = asyncio.run(d.digisha_accompagnement(request=None, body=body, x_digisha_token=None, authorization="Bearer p"))
        return r, client
    return jouer


def client_rpc(client, base):
    async def rpc(authorization, nom, corps, timeout=10):
        if nom == "is_owner_st6":
            return client.proprio
        return await base.rpc_personne(authorization, nom, corps, timeout)
    return rpc


def test_le_savoir_de_patrick_est_garde_et_la_reponse_le_dit(tour, base):
    r, client = tour("SAVOIR : Le ciel antérieur est l'Inné")
    (c,) = _enregistres(base)
    assert c["p_resume"] == "Le ciel antérieur est l'Inné" and c["p_titre"] == "Le ciel antérieur"
    assert r.reply.endswith("\n\n— Gardé comme savoir (ST6) : « Le ciel antérieur ».")
    systeme = json_.dumps(client.envois[0]["system"], ensure_ascii=False)
    assert "le serveur le garde lui-même comme savoir" in systeme and "Titre possible : **<le titre>**" in systeme


def test_sans_le_mot_en_majuscules_rien_n_est_garde(tour, base):
    r, _ = tour("savoir : le ciel antérieur")
    assert _enregistres(base) == [] and "Gardé comme savoir" not in r.reply


def test_une_praticienne_ne_garde_pas_de_savoir(tour, base):
    r, _ = tour("SAVOIR : le ciel antérieur", proprio=False)
    assert _enregistres(base) == [] and "Gardé comme savoir" not in r.reply


def test_un_refus_de_la_base_se_dit_sous_la_reponse(tour, base):
    base.enregistrer = None
    r, _ = tour("SAVOIR : le ciel antérieur")
    assert r.reply.endswith("— Ce SAVOIR n'a pas été gardé : la base ne l'a pas pris.")


def test_chaque_tour_de_patrick_lance_le_rattrapage_jamais_celui_d_une_praticienne(tour, base):
    tour("Une question")
    assert base.lances == [PATRICK]
    tour("Une question", proprio=False)
    assert base.lances == [PATRICK]
