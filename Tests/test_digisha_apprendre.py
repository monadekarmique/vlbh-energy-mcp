"""Ce que DiGiSha ne sait pas expliquer part à Patrick ; ce qu'il lui apprend revient en lexique (carte 6f1ef080, 19.10.2026)."""
import asyncio
import json

from routers import digisha as d
from routers import digisha_apprendre as a

REPONSE = ("Je ne sais pas encore l'expliquer ; je le demande à Patrick.\n\nMesure ton Z3.\n"
           "⟦À apprendre : COEX — ce que Patrick appelle un nœud COEX⟧")


def test_la_ligne_part_et_le_terme_reste():
    propre, termes = a.extraire(REPONSE)
    assert "⟦" not in propre and propre.endswith("Mesure ton Z3.")
    assert termes == [("COEX", "ce que Patrick appelle un nœud COEX")]


def test_trait_d_union_une_seule_ligne_par_reponse():
    # 10.12.2026 : la consigne ne demande plus qu'UNE ligne par réponse ; les lignes de trop sont retirées, pas rangées
    t = "x\n⟦À apprendre : Sthāna-saṃśraya — le temps 4⟧\n⟦À apprendre : coex : a⟧\n⟦À apprendre : COEX — b⟧\n⟦À apprendre : trois — c⟧"
    propre, termes = a.extraire(t)
    assert propre == "x" and termes == [("Sthāna-saṃśraya", "le temps 4")]


def test_la_consigne_du_10_12_cherche_d_abord_et_ne_demande_plus_tout():
    """Patrick, 10.12.2026 : « j'ai 103 termes à apprendre ou franchement les questions sont ridicules et inintéressantes » ;
    à la consigne proposée : « on le fait »."""
    c = a.APPRENDRE_CADRE
    assert "une ligne par terme (deux au plus)" not in c and "je le demande à Patrick" not in c
    for phrase in ("**D'abord, tu cherches**", "tu ne demandes jamais ce qu'elle mesure", "« je lis : blocages »",
                   "une ligne, une seule par réponse", "⟦À apprendre : lettres Malachim › Nun — …⟧",
                   "À Patrick : tu ne lui écris jamais que tu le lui demandes", "signaler_difficulte", "chercher_savoir"):
        assert phrase in c, phrase
    # les deux autres parties de la consigne ne changent pas
    assert "⟦Appris : <le terme>⟧" in c and "⟦Corrigé : <le sujet, en quelques mots>" in c


def test_une_serie_se_lit_avec_son_element():
    propre, termes = a.extraire("Je continue.\n⟦À apprendre : lettres Malachim › Nun — ce que Nun libère ; cherché dans le lexique⟧")
    assert propre == "Je continue." and termes == [("lettres Malachim › Nun", "ce que Nun libère ; cherché dans le lexique")]


def test_un_terme_deja_dans_un_savoir_n_est_pas_garde():
    appels = []

    async def rpc(nom, corps):
        appels.append(corps["p_terme"])
        return "note"
    # la clé d'une entrée de la table des méridiens : pas une question pour Patrick
    assert asyncio.run(a.noter(rpc, [("Chong Mai", "ce que c'est")], "s", None, "q", "r")) == ["dans_un_savoir:meridiens_vifa · Chg — Chong Mai 衝脈"]
    # pour une série, c'est l'élément qui est cherché
    assert asyncio.run(a.noter(rpc, [("srotas › 01 Prana", "à quelle grille renvoie ce numéro")], "s", None, "q", "r"))[0].startswith("dans_un_savoir:srotas")
    assert appels == []
    # DiGiSha a cherché et l'entrée ne suffit pas : c'est un trou de la table, la question se garde
    assert asyncio.run(a.noter(rpc, [("Multiples portes", "quelles portes elle regroupe : la table ne donne aucun point")], "s", None, "q", "r")) == ["note"]
    # un terme de méthode absent des savoirs part à la base
    assert asyncio.run(a.noter(rpc, [("structure karmique", "la définition de Patrick")], "s", None, "q", "r")) == ["note"]
    assert appels == ["Multiples portes", "structure karmique"]


def test_le_nom_des_series_precede_le_lexique():
    a._cache.update(t=0.0, bloc="", series="")

    async def rpc(nom, corps):
        if nom == "digisha_series":
            return [{"nom": "lettres Malachim", "etat": "attente", "elements": 9}, {"nom": "canaux z et x", "etat": "attente", "elements": 6}]
        if nom == "digisha_lexique":
            return [{"terme": "COEX", "explication": "système d'expériences condensées (Grof)"}]
        return []
    bloc = asyncio.run(a.lexique(rpc, ttl=0))
    assert bloc.startswith("## Séries déjà ouvertes\n") and "lettres Malachim · canaux z et x." in bloc
    assert bloc.index("Séries déjà ouvertes") < bloc.index("## Lexique de Patrick") and "**COEX**" in bloc

    async def avant_la_pose(nom, corps):        # digisha_series n'existe pas encore : le lexique sort quand même
        return None if nom == "digisha_series" else ([{"terme": "COEX", "explication": "x"}] if nom == "digisha_lexique" else [])
    a._cache.update(t=0.0, bloc="", series="")
    assert asyncio.run(a.lexique(avant_la_pose, ttl=0)).startswith("## Lexique de Patrick")
    a._cache.update(t=0.0, bloc="", series="")


def test_sans_ligne_rien_ne_change():
    assert a.extraire("Bonjour.") == ("Bonjour.", [])


def test_lexique_mis_en_forme_et_panne_garde_le_dernier():
    a._cache.update(t=0.0, bloc="")

    async def rpc(nom, corps):
        return [{"terme": "COEX", "explication": "système d'expériences condensées (Grof)"}]
    bloc = asyncio.run(a.lexique(rpc, ttl=0))
    assert "**COEX** : système d'expériences condensées (Grof)" in bloc

    async def panne(nom, corps):
        return None
    assert asyncio.run(a.lexique(panne, ttl=0)) == bloc


def test_noter_passe_le_terme_et_l_extrait():
    appels = []

    async def rpc(nom, corps):
        appels.append((nom, corps))
        return "note"
    asyncio.run(a.noter(rpc, [("COEX", "x")], "s", "c", "mon z3 et ce noed coex", "réponse"))
    nom, corps = appels[0]
    assert nom == "digisha_a_apprendre_noter" and corps["p_terme"] == "COEX" and corps["p_svlbh"] == "s"
    assert "noed coex" in corps["p_extrait"] and "— DiGiSha : réponse" in corps["p_extrait"]


def test_accompagnement_retire_la_ligne_avant_affichage_et_depot(monkeypatch):
    depots, notes, systemes = [], [], []

    async def rien(*x, **k):
        return None

    async def ident(*x, **k):
        return {"svlbh_id": "8f494efd-df0c-4f07-bbb1-8ff7a2a44892", "uid": "b4c8f74b-822a-40db-b9a3-ac73f8c4ccf7", "stx": "ST4"}

    async def prompt():
        return {"core": "CŒUR", "accompagnement_frame": "CADRE", "st3": "ST3", "version": "t"}

    async def historique(client, key, msgs, cout=None):
        return None, msgs, 0

    async def canal(*x, **k):
        return "z3"

    async def vide(*x, **k):
        return ""

    async def zero(*x, **k):
        return 0

    async def liste(*x, **k):
        return []

    async def deposer(auth, cible, canal, q, r, mode, pour_elle=False):
        depots.append(r)
        return "seance"

    async def service(nom, corps, timeout=10):
        if nom == "digisha_a_apprendre_noter":
            notes.append(corps["p_terme"])
            return "note"
        if nom == "digisha_lexique":
            return [{"terme": "logoïque", "explication": "projection mentale d'un système masculin ego sur une Âme"}]
        return None

    class Client:
        async def post(self, url, json=None, headers=None, timeout=None):
            systemes.append(json)

            class R:
                status_code = 200
                text = ""

                def json(self_inner):
                    return {"content": [{"type": "text", "text": REPONSE}], "stop_reason": "end_turn",
                            "usage": {"input_tokens": 1, "output_tokens": 1}}
            return R()

    a._cache.update(t=0.0, bloc="")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    for nom, f in {"authorize_caller": rien, "gate_subscription": ident, "fetch_prompt": prompt, "_compter_accompagnement": zero,
                   "preparer_historique": historique, "canal_digisha": canal, "contexte_personne": vide, "relecture_pour": vide,
                   "savoir_pour": vide, "fetch_banque_qr": liste, "journaliser_cout": rien, "log_exchange": rien,
                   "fil_digisha_deposer": deposer, "_rpc_service": service, "_rpc_personne": rien}.items():
        monkeypatch.setattr(d, nom, f)
    monkeypatch.setattr(d, "refuser_st1", lambda ident: None)
    monkeypatch.setattr(d, "journaliser_usage", lambda *x, **k: None)
    monkeypatch.setattr(d, "passer_en_5_5", lambda payload, svlbh: payload["model"])
    monkeypatch.setattr(d, "_http", lambda: Client())
    corps = d.AccompagnementRequest(messages=[d.ChatTurn(role="user", content="mon z3 a à faire avec ce noed coex")])
    rep = asyncio.run(d.digisha_accompagnement(request=None, body=corps, x_digisha_token=None, authorization="Bearer t"))
    assert "⟦" not in rep.reply and "⟦" not in depots[0]
    assert notes == ["COEX"]
    # 13.11.2026 : le lexique est dans la consigne stable (cache commun), plus dans le contexte du tour.
    consigne = "\n".join(b["text"] for b in systemes[0]["system"])
    # 12.12.2026 (carte b20c087a) : en ST4 elle a l'outil des savoirs — le terme est nommé, sa définition se cherche.
    assert "Ce que tu ne sais pas expliquer" in consigne and "logoïque" in consigne
    assert "projection mentale" not in consigne
    from routers import digisha_savoirs as sv
    assert "projection mentale" in sv.chercher("lexique", "logoïque", 4)
    assert "logoïque" not in systemes[0]["messages"][-1]["content"][0]["text"]


def test_appris_retire_la_ligne_et_rend_le_terme():
    propre, termes = a.extraire_appris("Rangé, Patrick.\n⟦Appris : égo errant⟧\n⟦Appris : Égo errant⟧\n⟦Appris : b⟧\n⟦Appris : c⟧")
    assert propre == "Rangé, Patrick." and termes == ["égo errant", "b"]
    assert a.extraire_appris("Bonjour.") == ("Bonjour.", [])


def test_apprendre_en_seance_passe_son_message_tel_quel():
    appels = []

    async def rpc(nom, corps):
        appels.append((nom, corps))
        return "appris"
    msg = "Un Egor en errance qui ne provient pas d’une lignée  et une projection logoïque"
    assert asyncio.run(a.apprendre_en_seance(rpc, ["égo errant"], "52adbc98", msg)) == ["appris"]
    assert appels == [("digisha_a_apprendre_appris_en_seance", {"p_terme": "égo errant", "p_texte": msg, "p_svlbh": "52adbc98"})]
    assert asyncio.run(a.apprendre_en_seance(rpc, ["x"], None, msg)) == [] and len(appels) == 1


def test_le_cadre_annonce_la_ligne_appris():
    assert "⟦Appris : <le terme>⟧" in a.APPRENDRE_CADRE


# 12.12.2026 (carte b20c087a) — Patrick : « oui - vas-y ». Mesuré ce jour-là : 185 lignes, 85 163 caractères recopiés dans la
# consigne de chaque réponse. Avec l'outil des savoirs (ST1+), la consigne ne garde que le noyau ; le reste se cherche.
_LIGNES_12_12 = [
    {"terme": "logoïque", "explication": "projection mentale d'un système masculin ego sur une Âme", "appris_le": "2026-10-19T21:59:12+00:00"},
    {"terme": "FAI (type de Gu)", "explication": "Correction de Patrick du 09.11.2026 : « FAI est un Gu de la famille »"},
    {"terme": "Abo 349", "explication": "TERME EXCLU par Patrick — ce n'est pas un terme à expliquer."},
    {"terme": "Gui", "explication": "ancêtre non honoré bloque les descendants"},
]


def test_noyau_du_lexique_corrections_entieres_termes_nommes_exclus_listes():
    illus = {a.cle("Gui"): [{"terme": "Gui", "chemin": "lexique/gui.png"}]}
    bloc = a.bloc_noyau(_LIGNES_12_12, illus)
    assert bloc.startswith(a.MONTRER_CADRE)
    assert "**FAI (type de Gu)** : Correction de Patrick du 09.11.2026 : « FAI est un Gu de la famille »" in bloc
    assert "logoïque" in bloc and "projection mentale" not in bloc            # nommé, pas défini
    assert "Gui (illustration : ⟦Montrer : Gui⟧)" in bloc and "ancêtre non honoré" not in bloc
    assert "Abo 349" in bloc and "TERME EXCLU" not in bloc
    savoir = a.savoir_du_lexique(_LIGNES_12_12, illus)
    entrees = {e["cle"]: e for e in savoir["versions"][0]["entrees"]}
    assert set(entrees) == {"logoïque", "FAI (type de Gu)", "Gui"}             # l'exclu n'a rien à expliquer
    assert entrees["Gui"]["illustration"] == "⟦Montrer : Gui⟧" and entrees["logoïque"]["appris_le"] == "2026-10-19"
    assert savoir["versions"][0]["stade"] == 1


def test_lexique_a_la_demande_devient_un_savoir_cherchable_des_st1():
    from routers import digisha_savoirs as sv
    a._cache.update(t=0.0, bloc="", noyau="")

    async def rpc(nom, corps):
        return _LIGNES_12_12 if nom == "digisha_lexique" else []
    noyau = asyncio.run(a.lexique(rpc, ttl=0, a_la_demande=True))
    entier = asyncio.run(a.lexique(rpc, ttl=0))
    assert "projection mentale" in entier and "projection mentale" not in noyau and "logoïque" in noyau
    assert "lexique" in sv.outil(1)["input_schema"]["properties"]["savoir"]["enum"]
    assert "projection mentale" in sv.chercher("lexique", "logoïque", 1)
    assert "fermé" in sv.chercher("lexique", "logoïque", 0)
    assert sv.deja_dans_un_savoir("logoïque") is None           # le lexique ne compte pas comme un savoir des apps

    async def panne(nom, corps):
        return None
    assert asyncio.run(a.lexique(panne, ttl=0, a_la_demande=True)) == noyau     # panne : le dernier noyau connu


# 12.12.2026 (carte b20c087a) — Patrick : « ST1 pour les 5 séries me va ». Forme mesurée ce jour-là dans la base : une ligne de
# titre, puis « élément — « ses mots » (jour) » par ligne.
_SERIE_12_12 = {"terme": "lettres Malachim", "appris_le": "2026-12-10T12:00:00+00:00", "explication":
                "Lettres Malachim — ce que chaque lettre libère :\n"
                "Beth (ב) — « Elle libère la table des méridiens déséquilibrée de 25 lignées » (09.12)\n"
                "Kaph (כ) — « permet de libérer définitivement sur 25 générations » (09.12)"}


def test_une_serie_apprise_devient_son_savoir_cherchable_element_par_element_des_st1():
    from routers import digisha_savoirs as sv
    a._cache.update(t=0.0, bloc="", noyau="", series="", apprises=set())

    async def rpc(nom, corps):
        if nom == "digisha_series":
            return [{"nom": "lettres Malachim", "etat": "apprise", "elements": 9},
                    {"nom": "lettres Malachim", "etat": "releve", "elements": 2},
                    {"nom": "canaux z et x", "etat": "attente", "elements": 6}]
        return _LIGNES_12_12 + [_SERIE_12_12] if nom == "digisha_lexique" else []
    try:
        noyau = asyncio.run(a.lexique(rpc, ttl=0, a_la_demande=True))
        entier = asyncio.run(a.lexique(rpc, ttl=0))
        assert "25 lignées" in entier and "25 lignées" not in noyau                 # sans l'outil : la série reste entière
        assert "### Ses séries apprises" in noyau and "lettres Malachim" in noyau.split("### Ses séries apprises")[1]
        assert "lettres Malachim" not in noyau.split("### Ses termes")[1].split("###")[0]
        assert json.loads(sv.chercher("lexique", "lettres Malachim", 1))["trouves"] == 0   # plus en double dans le lexique
        assert "series" in sv.outil(1)["input_schema"]["properties"]["savoir"]["enum"]
        trouve = json.loads(sv.chercher("series", "Kaph (כ)", 1))
        assert trouve["resultats"][0]["entree"]["cle"] == "Kaph (כ)"
        assert "25 générations" in trouve["resultats"][0]["entree"]["explication"]
        assert trouve["resultats"][0]["entree"]["serie"] == "lettres Malachim"
        assert "Beth (ב)" in sv.chercher("series", "lettres Malachim", 1)            # la série entière, par son nom
        assert "fermé" in sv.chercher("series", "Kaph", 0)
    finally:
        a._cache.update(t=0.0, apprises=set())
