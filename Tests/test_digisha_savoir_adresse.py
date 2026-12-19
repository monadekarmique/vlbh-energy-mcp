"""Le savoir adressé (digisha, 19.12.2026, cartes 39a78383, 040fd4ec, ed1b707d ; pose 2026-12-19c).

Patrick (fenêtre de fable, citée sur 39a78383) : le point de situation rédigé par DiGiSha, relu dans la conversation,
« Garder » arrête la version ; un texte court + le lien part sur WhatsApp en son nom, le symptôme derrière le lien.
Fenêtre digisha : « Plus court ». Le banc joue les routes devant une base de théâtre qui répond comme la pose jouée à
blanc le 19.12 à 09h04 (mêmes refus, mêmes codes). Les prénoms du banc sont inventés."""
import asyncio
import json as json_

import httpx
import pytest
from fastapi import HTTPException

from routers import digisha as d
from routers import digisha_savoir_adresse as sa

MOI = "11111111-1111-4111-8111-111111111111"          # Patrick
FICHE = "aaaaaaaa-1111-4111-8111-111111111111"        # la fiche (prénom inventé : Iris)
LEA = "bbbbbbbb-2222-4222-8222-222222222222"          # sa référente (prénom inventé : Léa)
AUTRE = "cccccccc-3333-4333-8333-333333333333"        # une praticienne hors de la fiche
SAVOIR = "dddddddd-4444-4444-8444-444444444444"
DEMANDE = "eeeeeeee-5555-4555-8555-555555555555"
DESTINATAIRES = [{"svlbh_id": LEA, "prenom": "Léa", "nom": "Martin", "role": "référente", "stade": "ST5", "canal": "z3",
                  "joignable": True, "appareil": "ios"}]


def _refus(code, message, http=400):
    return (http, {"code": code, "message": message})


class _Base:
    """La base de théâtre : chaque RPC rend (statut, corps) ; le jeton dit qui appelle."""

    def __init__(self):
        self.appels, self.seau, self.lus, self.modele = [], [], [], []
        self.reponse = "Le point de situation."

    def rpc(self, nom, corps, qui):
        patrick = qui == "patrick"
        if nom == "is_owner_st6":
            return 200, patrick
        if nom in ("digisha_savoir_adresse_destinataires", "digisha_savoir_adresse_garder", "digisha_savoir_adresse_envoyer",
                   "digisha_savoir_adresse_journal_lire", "pont_annuler") and not patrick:
            return _refus("42501", "réservé au propriétaire", 403)
        if nom == "digisha_savoir_adresse_destinataires":
            if corps["p_fiche"] != FICHE:
                return _refus("P0002", "fiche inconnue", 404)
            return 200, DESTINATAIRES
        if nom == "digisha_savoir_adresse_garder":
            return 200, SAVOIR
        if nom == "digisha_savoir_adresse_envoyer":
            if corps["p_savoir"] != SAVOIR:
                return _refus("P0002", "savoir inconnu", 404)
            if self.attend:
                return _refus("23505", "un envoi de ce savoir attend déjà", 409)
            self.attend = True
            return 200, DEMANDE
        if nom == "pont_annuler":
            return 200, True
        if nom == "digisha_savoir_adresse_journal_lire":
            return 200, [{"quoi": "ouvert", "le": "2026-12-19T09:10:00+01:00", "par": "Léa", "pont": None, "etat": None,
                          "resultat": None, "demande_id": None},
                         {"quoi": "envoi", "le": "2026-12-19T09:05:00+01:00", "par": "Patrick", "pont": "z3",
                          "etat": "parti", "resultat": "3EB0", "demande_id": DEMANDE}]
        if nom == "digisha_savoir_adresse_lire":
            if qui == "st3":
                return _refus("42501", "ce savoir ne t'est pas adressé", 403)
            return 200, {"savoir_id": SAVOIR, "titre": "Point de situation du 19.12.2026", "texte": "Le point.",
                         "de": "Patrick", "sujet": {"prenom": "Iris"}, "cree_le": "2026-12-19T08:05:00+00:00",
                         "photos": [{"chemin": "lexique/suites/s1.png", "media_type": "image/png",
                                     "legende": "Schéma synoptique — chaînes"}]}
        return 200, None

    attend = False

    async def post(self, url, json=None, headers=None, timeout=None, content=None, **kw):
        if url == d.ANTHROPIC_URL:
            self.modele.append(json)
            return httpx.Response(200, json={"content": [{"type": "text", "text": self.reponse}], "stop_reason": "end_turn",
                                             "usage": {"input_tokens": 1, "output_tokens": 1}})
        if "/storage/v1/object/sign/" in url:
            return httpx.Response(200, json={"signedURL": "/object/sign/digisha-pieces/x?token=t"})
        if "/storage/v1/object/" in url:
            self.seau.append(url)
            return httpx.Response(200, json={})
        nom = url.rsplit("/", 1)[1]
        qui = (headers or {}).get("Authorization", "").split(" ", 1)[-1]
        self.appels.append((nom, json, qui))
        code, corps = self.rpc(nom, json, qui)
        return httpx.Response(code, content=json_.dumps(corps).encode(), headers={"content-type": "application/json"})

    def appel(self, nom):
        return [c for n, c, _ in self.appels if n == nom]


@pytest.fixture
def base(monkeypatch):
    b = _Base()

    async def lire(chemin, timeout=10):
        b.lus.append(chemin)
        if chemin.startswith("digisha_suite_savoir?"):
            return [{"suite_id": SAVOIR, "sujet_consultante_id": FICHE, "destinataire_svlbh_id": LEA}] if SAVOIR in chemin else []
        if chemin.startswith("consultante_record?"):
            return [{"first_name": "Iris"}]
        if chemin.startswith("praticienne_profile?"):
            return [{"first_name": "Léa", "last_name": "Martin"}]
        return []

    async def service(nom, corps, timeout=10):
        return []
    monkeypatch.setenv("DIGISHA_SUPABASE_URL", "https://base.test")
    monkeypatch.setenv("DIGISHA_SUPABASE_SERVICE_KEY", "cle-serveur")
    monkeypatch.delenv("SAVOIR_ADRESSE_LIEN_BASE", raising=False)
    monkeypatch.setattr(d, "_http", lambda: b)
    monkeypatch.setattr(d, "_lire_service", lire)
    monkeypatch.setattr(d, "_rpc_service", service)
    return b


def _run(coro):
    return asyncio.run(coro)


def _statut(coro) -> tuple[int, str]:
    with pytest.raises(HTTPException) as e:
        _run(coro)
    return e.value.status_code, e.value.detail


# ── (c) Les destinataires ────────────────────────────────────────────────────────────────────────────────────────────

def test_les_destinataires_de_la_fiche_sans_jamais_le_numero(base):
    r = _run(sa.destinataires(FICHE, "Bearer patrick"))
    assert r == [{"svlbh_id": LEA, "prenom": "Léa", "role": "référente", "stade": "ST5", "canal": "z1", "joignable": True,
                  "appareil": "ios"}]                     # z1 dès ST3 (Patrick, 19.12), même si sa fiche dit z3
    assert "numero" not in json_.dumps(r) and "whatsapp" not in json_.dumps(r)


@pytest.mark.parametrize("qui, fiche, attendu", [
    ("anne", FICHE, (403, "réservé au propriétaire")),
    ("patrick", "00000000-0000-4000-8000-000000000009", (404, "fiche inconnue")),
    ("patrick", "pas-un-id", (422, "fiche : un identifiant")),
])
def test_les_destinataires_se_refusent_avec_le_motif_de_la_base(base, qui, fiche, attendu):
    assert _statut(sa.destinataires(fiche, f"Bearer {qui}")) == attendu


def test_sans_jeton_la_connexion_est_requise(base):
    assert _statut(sa.destinataires(FICHE, None)) == (401, "connexion requise")


# ── (b) Garder ───────────────────────────────────────────────────────────────────────────────────────────────────────

def _garder(**k):
    corps = {"fil_consultante_id": FICHE, "destinataire_svlbh_id": LEA, "texte": "  Le point de situation, mot pour mot.  ",
             "bulles": [{"role": "user", "texte": "Le symptôme"}, {"role": "assistant", "texte": "Le point de situation."}],
             "app": "cle_electro_mac"} | k
    return sa.garder(sa.GarderRequest(**corps), "Bearer patrick")


def test_garder_rend_le_lien_et_donne_a_la_base_le_texte_mot_pour_mot(base):
    r = _run(_garder(titre="Point pour Léa"))
    assert r == {"savoir_id": SAVOIR, "lien": f"https://priv.svlbh.com/savoir/{SAVOIR}", "titre": "Point pour Léa",
                 "destinataire": {"svlbh_id": LEA, "prenom": "Léa"}, "schemas": 0}
    (corps,) = base.appel("digisha_savoir_adresse_garder")
    assert corps["p_fiche"] == FICHE and corps["p_destinataire"] == LEA and corps["p_app"] == "cle_electro_mac"
    assert corps["p_texte"] == "Le point de situation, mot pour mot." and corps["p_photos"] == []
    assert [b["role"] for b in corps["p_bulles"]] == ["user", "assistant"]


def test_garder_sans_titre_prend_celui_du_jour(base):
    r = _run(_garder())
    assert r["titre"].startswith("Point de situation du ") and len(r["titre"]) == len("Point de situation du 19.12.2026")
    assert base.appel("digisha_savoir_adresse_garder")[0]["p_titre"] == r["titre"]


def test_garder_range_les_schemas_synoptiques_comme_tout_savoir(base):
    texte = "Le point : Foie → Vésicule biliaire → Cœur. LR3 Taichong apaise le Foie, GB20 Fengchi la nuque."
    r = _run(_garder(texte=texte, bulles=[{"role": "user", "texte": "LR3 Taichong et GB20 Fengchi"}]))
    assert r["schemas"] == 2 and len(base.seau) == 2
    photos = base.appel("digisha_savoir_adresse_garder")[0]["p_photos"]
    assert [p["legende"] for p in photos] == ["Schéma synoptique — points et méridiens", "Schéma synoptique — chaînes"]
    assert all(p["chemin"].startswith("lexique/suites/") for p in photos)


@pytest.mark.parametrize("k, attendu", [
    ({"destinataire_svlbh_id": AUTRE}, (422, "cette personne n'est pas une destinataire de la fiche")),
    ({"texte": "   "}, (422, "le texte est vide")),
    ({"fil_consultante_id": "00000000-0000-4000-8000-000000000009"}, (404, "fiche inconnue")),
])
def test_un_refus_de_garder_vient_avant_le_seau(base, k, attendu):
    texte = k.pop("texte", "Foie → Vésicule biliaire → Cœur. LR3 Taichong.")
    assert _statut(_garder(texte=texte, **k)) == attendu
    assert base.seau == [] and base.appel("digisha_savoir_adresse_garder") == []


def test_seul_patrick_garde_et_rien_n_est_dessine_avant(base):
    corps = sa.GarderRequest(fil_consultante_id=FICHE, destinataire_svlbh_id=LEA, texte="Foie → Cœur → Rate. LR3 Taichong.")
    assert _statut(sa.garder(corps, "Bearer anne")) == (403, "réservé au propriétaire")
    assert base.seau == []


def test_une_base_muette_ne_se_dit_pas_gardee(base, monkeypatch):
    rpc = base.rpc
    monkeypatch.setattr(base, "rpc", lambda nom, corps, qui: (503, None) if nom == "digisha_savoir_adresse_garder"
                        else rpc(nom, corps, qui))
    assert _statut(_garder()) == (502, "la base n'a pas gardé le savoir")


# ── (d) L'aperçu ─────────────────────────────────────────────────────────────────────────────────────────────────────

def test_l_apercu_est_le_texte_court_en_nom_de_patrick_sans_symptome(base):
    r = _run(sa.apercu(sa.ApercuRequest(savoir_id=SAVOIR), "Bearer patrick"))
    lien = f"https://priv.svlbh.com/savoir/{SAVOIR}"
    assert r == {"texte": f"Léa, mon point de situation pour Iris : {lien}", "pont": "z1", "cible_nom": "Léa Martin",
                 "lien": lien, "joignable": True}
    assert "Claude" not in r["texte"]


def test_l_apercu_prend_le_pont_choisi_et_refuse_z5(base):
    assert _run(sa.apercu(sa.ApercuRequest(savoir_id=SAVOIR, pont="z2"), "Bearer patrick"))["pont"] == "z2"
    assert _statut(sa.apercu(sa.ApercuRequest(savoir_id=SAVOIR, pont="z5"), "Bearer patrick")) == (422, "pont : z1 à z4")


def test_l_apercu_est_a_patrick_seul_et_lit_la_ligne_apres_seulement(base):
    assert _statut(sa.apercu(sa.ApercuRequest(savoir_id=SAVOIR), "Bearer anne")) == (403, "réservé au propriétaire")
    assert base.lus == []
    inconnu = "00000000-0000-4000-8000-000000000009"
    assert _statut(sa.apercu(sa.ApercuRequest(savoir_id=inconnu), "Bearer patrick")) == (404, "savoir inconnu")


@pytest.mark.parametrize("stade, canal, attendu", [
    ("ST3", "z3", "z1"), ("ST5", "z4", "z1"), ("ST6", None, "z1"),       # « le z1 de la Thérapeute St3+ » (Patrick, 19.12)
    ("ST2", "z2", "z2"), (None, "z3", "z3"), ("ST2", "z5", None), ("ST1", None, None),
])
def test_le_pont_propose(stade, canal, attendu):
    assert sa.pont_propose(stade, canal) == attendu


@pytest.mark.parametrize("dest, sujet, attendu", [
    ("Léa", "Iris", "Léa, mon point de situation pour Iris : L"),
    ("Léa", None, "Léa, mon point de situation : L"),
    (None, None, "Mon point de situation : L"),
])
def test_le_texte_du_message(dest, sujet, attendu):
    assert sa.texte_du_message(dest, sujet, "L") == attendu


def test_le_lien_suit_la_base_configuree(monkeypatch):
    monkeypatch.setenv("SAVOIR_ADRESSE_LIEN_BASE", "https://autre.test/")
    assert sa.lien_de(SAVOIR) == f"https://autre.test/savoir/{SAVOIR}"


# ── (e) L'envoi, l'annulation, le journal ────────────────────────────────────────────────────────────────────────────

TEXTE = f"Léa, mon point de situation pour Iris : https://priv.svlbh.com/savoir/{SAVOIR}\n"


def test_l_envoi_depose_le_texte_affiche_tel_quel(base):
    r = _run(sa.envoyer(sa.EnvoyerRequest(savoir_id=SAVOIR, pont="Z3", texte=TEXTE), "Bearer patrick"))
    assert r == {"demande_id": DEMANDE, "etat": "attente", "grace_s": 5}
    assert base.appel("digisha_savoir_adresse_envoyer") == [{"p_savoir": SAVOIR, "p_pont": "z3", "p_texte": TEXTE}]


@pytest.mark.parametrize("pont, texte, attendu", [
    ("z5", TEXTE, (422, "pont : z1 à z4")),
    ("z3", "Léa, mon point de situation pour Iris", (422, "le texte ne porte pas le lien du savoir")),
    ("z3", "  ", (422, "le texte est vide")),
])
def test_l_envoi_refuse_avant_la_base(base, pont, texte, attendu):
    assert _statut(sa.envoyer(sa.EnvoyerRequest(savoir_id=SAVOIR, pont=pont, texte=texte), "Bearer patrick")) == attendu
    assert base.appel("digisha_savoir_adresse_envoyer") == []


def test_un_second_envoi_attend_le_premier_puis_passe_apres_annulation(base):
    corps = sa.EnvoyerRequest(savoir_id=SAVOIR, pont="z3", texte=TEXTE)
    _run(sa.envoyer(corps, "Bearer patrick"))
    assert _statut(sa.envoyer(corps, "Bearer patrick")) == (409, "un envoi de ce savoir attend déjà")
    assert _run(sa.annuler(sa.AnnulerRequest(demande_id=DEMANDE), "Bearer patrick")) == {"annule": True}
    assert base.appel("pont_annuler") == [{"p_demande": DEMANDE}]


def test_seul_patrick_envoie_annule_et_lit_le_journal(base):
    assert _statut(sa.envoyer(sa.EnvoyerRequest(savoir_id=SAVOIR, pont="z3", texte=TEXTE), "Bearer lea")) == \
        (403, "réservé au propriétaire")
    assert _statut(sa.annuler(sa.AnnulerRequest(demande_id=DEMANDE), "Bearer lea")) == (403, "réservé au propriétaire")
    assert _statut(sa.journal(SAVOIR, "Bearer lea")) == (403, "réservé au propriétaire")


def test_le_journal_dit_l_envoi_son_etat_et_l_ouverture(base):
    r = _run(sa.journal(SAVOIR, "Bearer patrick"))
    assert [(l["quoi"], l["par"], l["etat"]) for l in r] == [("ouvert", "Léa", None), ("envoi", "Patrick", "parti")]


# ── (f) La lecture ───────────────────────────────────────────────────────────────────────────────────────────────────

def test_la_destinataire_lit_le_savoir_et_ses_photos_en_liens_signes(base):
    r = _run(sa.lire(SAVOIR, "Bearer lea"))
    assert r["texte"] == "Le point." and r["de"] == "Patrick" and r["sujet"] == {"prenom": "Iris"}
    assert r["photos"] == [{"url": "https://base.test/storage/v1/object/sign/digisha-pieces/x?token=t",
                            "legende": "Schéma synoptique — chaînes"}]
    assert base.appel("digisha_savoir_adresse_lire") == [{"p_savoir": SAVOIR}]
    assert [q for n, _, q in base.appels if n == "digisha_savoir_adresse_lire"] == ["lea"]       # avec SON jeton


def test_une_lectrice_hors_droit_recoit_le_motif_de_la_base(base):
    assert _statut(sa.lire(SAVOIR, "Bearer st3")) == (403, "ce savoir ne t'est pas adressé")
    assert _statut(sa.lire("pas-un-id", "Bearer lea")) == (422, "savoir : un identifiant")


# ── (a) Le point de situation dans l'accompagnement ──────────────────────────────────────────────────────────────────

@pytest.fixture
def acc(base, monkeypatch):
    async def rien(*a, **k):
        return None

    async def ident(*a, **k):
        return {"svlbh_id": MOI, "uid": "u", "stx": "ST6"}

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
        return "les séances d'Iris"

    async def rpc_personne(authorization, nom, corps, timeout=10):
        base.appels.append((nom, corps, authorization))
        if nom == "is_owner_st6":
            return authorization == "Bearer patrick"
        return "33333333-3333-4333-8333-333333333333"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    for nom, f in {"authorize_caller": rien, "gate_subscription": ident, "fetch_prompt": prompt,
                   "_compter_accompagnement": zero, "preparer_historique": historique, "canal_digisha": canal,
                   "contexte_personne": contexte, "relecture_pour": vide, "savoir_pour": vide, "fetch_banque_qr": liste,
                   "lexique_patrick": vide, "journaliser_cout": rien, "log_exchange": rien,
                   "_rpc_personne": rpc_personne}.items():
        monkeypatch.setattr(d, nom, f)
    monkeypatch.setattr(d, "journaliser_usage", lambda *a, **k: None)
    monkeypatch.setattr(d, "passer_en_5_5", lambda payload, svlbh: payload["model"])
    return base


def _point(authorization="Bearer patrick", **k):
    k.setdefault("a_propos", "point_de_situation")
    k.setdefault("fil_consultante_id", FICHE)
    body = d.AccompagnementRequest(messages=[d.ChatTurn(role="user", content="Iris a des acouphènes depuis lundi")], **k)
    return asyncio.run(d.digisha_accompagnement(request=None, body=body, x_digisha_token=None, authorization=authorization))


def _systeme(base) -> str:
    p = base.modele[-1]
    textes = [b.get("text", "") for b in p["system"]]
    for m in p["messages"]:
        c = m["content"]
        textes += [c] if isinstance(c, str) else [b.get("text", "") for b in c if isinstance(b, dict)]
    return "\n".join(textes)


def test_le_point_de_situation_lit_ses_seances_et_son_cadre(acc):
    r = _point()
    s = _systeme(acc)
    assert r.reply == "Le point de situation."
    assert "## Un point de situation pour le cercle" in s and "les séances d'Iris" in s
    assert "réécris le point de situation EN ENTIER" in s
    assert "## « À propos de » — Patrick te donne un retour" not in s and "un décodage POUR elle" not in s
    # ses séances comme pour un décodage pour elle, sans le chemin de la relecture (consignes de Patrick pour la fiche)
    assert "Tes consignes actives" not in s and [n for n, _, _ in acc.appels if n == "digisha_consignes_contexte"] == []


def test_le_point_de_situation_reste_reserve_hors_des_pages_de_la_personne(acc):
    _point()
    deposes = [n for n, _, _ in acc.appels if n in ("digisha_relecture_deposer", "digisha_fil_deposer")]
    assert deposes == ["digisha_relecture_deposer"]
    assert [n for n, _, _ in acc.appels if n == "digisha_consignes_poser"] == []


@pytest.mark.parametrize("k, attendu", [
    ({"authorization": "Bearer anne"}, (403, "le point de situation est réservé à Patrick")),
    ({"fil_consultante_id": None}, (422, "point de situation : il faut une fiche (fil_consultante_id)")),
])
def test_le_point_de_situation_se_refuse_avant_le_modele(acc, k, attendu):
    with pytest.raises(HTTPException) as e:
        _point(**k)
    assert (e.value.status_code, e.value.detail) == attendu and acc.modele == []


def test_sans_point_de_situation_la_relecture_reste_telle_quelle(acc):
    _point(a_propos=None)
    s = _systeme(acc)
    assert "## Un point de situation pour le cercle" not in s
    assert "## « À propos de » — Patrick te donne un retour" in s
