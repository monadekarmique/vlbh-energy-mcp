"""Les schémas synoptiques d'un savoir (digisha, 19.12.2026).

Patrick, 19.12.2026 : « j'aimerais des schémas synoptiques qui accompagnent le savoir de médecine traditionnelle chinoise que
je viens de sauvegarder », puis « produire et ajouter à chaque savoir »."""
import asyncio
import base64
import json

import pytest

from routers import digisha as dg
from routers import digisha_schemas as sc
from routers import digisha_savoirs as sv
from routers import digisha_suites as su

PNG = b"\x89PNG\r\n\x1a\n"

# Le texte de Patrick (19.12, 07h34), tel qu'il l'a tapé, et le résumé que DiGiSha en a tiré en nomenclature OMS (07h35).
PATRICK = """SAVOIR
En cas d’acouphène, voici les 5 principaux points de massage à stimuler.

Bai Hui (VG20)
Point d’acupression le plus efficace en cas d’acouphène, Bai Hui est le 20e point du vaisseau gouverneur.

Feng Chi (GBGB20)
Vingtième point du méridien de la vésicule biliaire.

Ting Gong (IG19)
Ting Gong est le 19e point du méridien de l'intestin grêle.

Ting Hui (VB2)
Deuxième point de pression de la vésicule biliaire, Ting Hui se situe juste au dessous du point IG19.

Shuai Gu (VB8)
Enfin, vous pouvez stimuler Shuai Gu, le 8e point du méridien de la vésicule biliaire."""
RESUME = """**Acouphène (tinnitus) : les 5 principaux points d'acupression**

- **GV20 Baihui** : 20ᵉ point du Governing Vessel (Du Mai), « Réunion des cent ». Il traite les troubles neurologiques et émotionnels.
- **GB20 Fengchi** : « Étang du vent ». Il sert pour les acouphènes, les céphalées, les oreilles bouchées.
- **SI19 Tinggong** : 19ᵉ point de l'intestin grêle (Small Intestine). Il sert pour les vertiges, les troubles de l'audition.
- **GB2 Tinghui** : juste sous SI19. Il atténue la perte auditive.
- **GB8 Shuaigu** : région temporale, à deux travers de doigt au-dessus de la verticale de l'oreille.

Schéma synoptique de l'origine embryologique commune : Mésenchyme → processus styloïde → os hyoïde → partie de l'étrier → nerf de l'arc, en 1431."""
BULLES = [{"role": "user", "texte": PATRICK, "heure": "07h34"},
          {"role": "assistant", "texte": "Le SI dans la table VIFA : Source SI4 Wangu, Shu du dos BL27 Xiaochangshu."}]


def test_les_points_s_ecrivent_en_oms_dans_l_ordre_du_texte():
    pts = sc.points(PATRICK)
    assert [(p["code"], p.get("nom")) for p in pts] == [("GV20", "Baihui"), ("SI19", "Tinggong"), ("GB2", "Tinghui"),
                                                        ("GB8", "Shuaigu")]   # « GBGB20 » n'est pas un code
    assert [p["meridien"] for p in pts] == ["Du", "SI", "GB", "GB"]
    assert [p["code"] for p in sc.points(RESUME)] == ["GV20", "GB20", "SI19", "GB2", "GB8"]


@pytest.mark.parametrize("texte, codes", [
    ("Patrick lit ST3 et ST6 ; DiGiSha s'utilise en ST3.", []),               # des stades, pas l'Estomac
    ("ST3 Juliao et ST36 Zusanli", ["ST3", "ST36"]),
    ("HT12, LU0 et GB45 n'existent pas ; HT9 oui.", ["HT9"]),
    ("Du 12 au 15 décembre, Ren 4 fois.", []),                               # « Du » et « Ren » ne sont pas des codes
    ("MC6, TR5, RP6, GI4, VC12, LV3 et SJ17", ["PC6", "TE5", "SP6", "LI4", "CV12", "LR3", "TE17"]),
    ("GV 20, GB-20 et gv20", ["GV20", "GB20"]),                              # minuscules : du texte, pas un code
])
def test_ce_qui_est_un_point_et_ce_qui_n_en_est_pas(texte, codes):
    assert [p["code"] for p in sc.points(texte)] == codes


def test_les_meridiens_nommes_en_toutes_lettres():
    assert sc.meridiens_nommes("le Foie, puis l'intestin grêle et le Maître du Cœur") == ["LR", "SI", "PC"]
    assert sc.meridiens_nommes("Le Cœur et la Rate") == ["HT", "SP"]
    assert sc.meridiens_nommes("elle rate souvent, de tout cœur") == []    # sans majuscule : des mots, pas des méridiens


def test_les_chaines_ont_deux_fleches_au_moins_et_leur_nom_a_part():
    ch = sc.chaines([RESUME, "Mésenchyme → processus styloïde → os hyoïde → partie de l'étrier → nerf de l'arc, en 1431."])
    assert ch == [{"titre": "Schéma synoptique de l'origine embryologique commune",
                   "maillons": ["Mésenchyme", "processus styloïde", "os hyoïde", "partie de l'étrier",
                                "nerf de l'arc, en 1431"]}]                  # la même chaîne une seule fois
    assert sc.chaines(["« GBGB20 » devient GB20 → VB20"]) == []              # une flèche : une correction, pas une chaîne


def test_la_description_d_un_point_vient_de_sa_ligne_dans_le_resume():
    assert sc.description("GV20", [RESUME]).startswith("20ᵉ point du Governing Vessel (Du Mai)")
    assert sc.description("GB2", [RESUME]) == "juste sous SI19. Il atténue la perte auditive."


def test_les_lignes_de_la_table_vifa_sont_reprises_mot_pour_mot():
    table, source = sc.table_vifa()
    assert "SVLBHMeridiens20.swift" in source and "commit" in source
    lignes = dict(sc._carte(table["SI"], [{"code": "SI19"}]))
    assert lignes["Fragment transgénérationnel"] == "« Incapacité transgénérationnelle à discerner le toxique du nourrissant. »"
    assert lignes["Risque Gu"] == "« Le SI trie — quand il est défaillant, les énergies parasitaires passent inaperçues. »"
    du = dict(sc._carte(table["Du"], [{"code": "GV20"}]))
    assert du["GV20 dans la table"] == "Tonification — « Cent Réunions — élève le Yang pur, clarifie l'esprit »"
    assert "Élément · yin-yang · horaire" in du and "—" not in du["Élément · yin-yang · horaire"]


def test_un_savoir_de_points_donne_deux_schemas():
    faits = sc.schemas("Acouphène : points d'acupression (OMS)", RESUME, BULLES, quand="19.12.2026")
    assert [f["legende"] for f in faits] == [sc.LEGENDE_MERIDIENS, sc.LEGENDE_CHAINES]
    assert all(f["octets"].startswith(PNG) and f["media_type"] == "image/png" for f in faits)
    assert all(len(f["octets"]) < su.MAX_OCTETS_PHOTO for f in faits)


def test_les_points_cites_par_digisha_n_ajoutent_pas_de_meridien(monkeypatch):
    vus = []
    monkeypatch.setattr(sc, "dessiner_meridiens", lambda titre, groupes, source, quand: vus.append(groupes) or PNG)
    sc.schemas("Acouphène", RESUME, BULLES, quand="19.12.2026")
    (groupes,) = vus
    assert [e["id"] for e, _ in groupes] == ["Du", "GB", "SI"]                # pas de BL : BL27 n'est que dans la table


def test_un_savoir_sans_point_ni_meridien_ni_chaine_n_a_pas_de_schema():
    assert sc.schemas("Sarcasme en trois générations", "G1 à G3 validées en ST4 : Black Magick, Spell.",
                      [{"role": "user", "texte": "Je viens de valider G1 à G3"}]) == []


def test_sans_la_table_les_points_ne_se_dessinent_pas_mais_les_chaines_oui(monkeypatch):
    monkeypatch.setitem(sv.SAVOIRS, "meridiens_vifa", {})
    assert [f["legende"] for f in sc.schemas("Acouphène", RESUME, BULLES)] == [sc.LEGENDE_CHAINES]


# ───────── à l'enregistrement du savoir ─────────

def _faux_rpc(appels, retour="55555555-5555-5555-5555-555555555555"):
    async def rpc(auth, nom, corps, timeout=10):
        appels.append((nom, corps))
        if nom == "is_owner_st6":
            return auth == "Bearer patrick"
        return retour
    return rpc


class _Rep:
    def __init__(self, code):
        self.status_code, self.text = code, ""


class _FauxSeau:
    def __init__(self):
        self.appels = []

    async def post(self, url, **kw):
        self.appels.append((url, kw))
        return _Rep(200)


def _seau(monkeypatch):
    seau = _FauxSeau()
    monkeypatch.setattr(dg, "_http", lambda: seau)
    monkeypatch.setenv("DIGISHA_SUPABASE_URL", "https://base.test")
    monkeypatch.setenv("DIGISHA_SUPABASE_SERVICE_KEY", "cle-service")
    return seau


@pytest.fixture(autouse=True)
def _base(monkeypatch):
    async def service(nom, corps, timeout=10):
        return []
    monkeypatch.setattr(dg, "_rpc_service", service)
    sv.VIVANTS.pop(su.SUITES_ID, None)
    su._cache["t"] = 0.0
    yield
    sv.VIVANTS.pop(su.SUITES_ID, None)


def _corps(photos=()):
    return dg.SuiteEnregistrerRequest(titre="Acouphène : points d'acupression (OMS)", stade=6, resume=RESUME,
                                      app="cle_electro", bulles=BULLES, photos=list(photos))


def test_enregistrer_ajoute_les_schemas_aux_photos_du_savoir(monkeypatch):
    appels = []
    monkeypatch.setattr(dg, "_rpc_personne", _faux_rpc(appels))
    seau = _seau(monkeypatch)
    r = asyncio.run(dg.suite_enregistrer(_corps([{"data": "iVBORw0KGgo=", "media_type": "image/png", "legende": "la mienne"}]),
                                         "Bearer patrick"))
    assert r["photos"] == 3 and r["schemas"] == 2
    envois = [(u, kw) for u, kw in seau.appels]
    assert all(u.startswith("https://base.test/storage/v1/object/digisha-pieces/lexique/suites/") and u.endswith(".png")
               for u, _ in envois)
    assert envois[0][1]["content"] == base64.b64decode("iVBORw0KGgo=")       # la photo de Patrick d'abord
    assert all(kw["content"].startswith(PNG) and kw["headers"]["Content-Type"] == "image/png" for _, kw in envois[1:])
    nom, envoye = appels[-1]
    assert nom == "digisha_suite_savoir_enregistrer"
    assert [p.get("legende") for p in envoye["p_photos"]] == ["la mienne", sc.LEGENDE_MERIDIENS, sc.LEGENDE_CHAINES]
    assert all(su.CHEMIN_LEXIQUE.match(p["chemin"]) and "bulle" not in p for p in envoye["p_photos"][1:])


def test_un_schema_qui_echoue_n_empeche_pas_le_savoir(monkeypatch):
    appels = []
    monkeypatch.setattr(dg, "_rpc_personne", _faux_rpc(appels))
    _seau(monkeypatch)

    def casse(*a, **k):
        raise RuntimeError("police introuvable")
    monkeypatch.setattr(dg.digisha_schemas, "schemas", casse)
    r = asyncio.run(dg.suite_enregistrer(_corps(), "Bearer patrick"))
    assert r["schemas"] == 0 and r["photos"] == 0 and r["suite_id"].startswith("5555")
    assert "p_photos" not in appels[-1][1]                                   # l'appel d'avant les photos, inchangé


def test_les_schemas_restent_sous_les_vingt_photos(monkeypatch):
    appels = []
    monkeypatch.setattr(dg, "_rpc_personne", _faux_rpc(appels))
    _seau(monkeypatch)
    photos = [{"data": "iVBORw0KGgo=", "media_type": "image/png"}] * (su.MAX_PHOTOS - 1)
    r = asyncio.run(dg.suite_enregistrer(_corps(photos), "Bearer patrick"))
    assert r["photos"] == su.MAX_PHOTOS and r["schemas"] == 1
    assert appels[-1][1]["p_photos"][-1]["legende"] == sc.LEGENDE_MERIDIENS


def test_seul_patrick_enregistre_et_rien_n_est_dessine_avant(monkeypatch):
    dessins = []
    monkeypatch.setattr(dg, "_rpc_personne", _faux_rpc([]))
    monkeypatch.setattr(dg.digisha_schemas, "schemas", lambda *a, **k: dessins.append(a) or [])
    with pytest.raises(dg.HTTPException) as e:
        asyncio.run(dg.suite_enregistrer(_corps(), "Bearer anne"))
    assert e.value.status_code == 403 and dessins == []


# ───────── DiGiSha ne promet pas de ranger un savoir ─────────

class _Client:
    def __init__(self, envois):
        self.envois = envois

    async def post(self, url, json=None, headers=None, timeout=None):
        self.envois.append(json)

        class R:
            status_code = 200
            text = ""

            def json(self_inner):
                return {"content": [{"type": "text", "text": "R"}], "stop_reason": "end_turn",
                        "usage": {"input_tokens": 1, "output_tokens": 1}}
        return R()


def test_digisha_sait_qu_elle_n_enregistre_pas_de_savoir(monkeypatch):
    """19.12 07h35 : « Une fois que tu me le donnes, je l'inscris sous ce titre » — elle n'en a aucun moyen."""
    envois = []

    async def rien(*a, **k):
        return None

    async def ident(*a, **k):
        return {"svlbh_id": "52adbc98-d2b0-4444-b89c-b1311a02a983", "uid": "u", "stx": "ST6"}

    async def prompt():
        return {"core": "CŒUR", "accompagnement_frame": "CADRE", "st3": "ST3", "version": "t"}

    async def historique(client, key, msgs, cout=None):
        return None, msgs, 0

    async def zero(*a, **k):
        return 0

    async def vide(*a, **k):
        return ""

    async def liste(*a, **k):
        return []

    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    for nom, f in {"authorize_caller": rien, "gate_subscription": ident, "fetch_prompt": prompt,
                   "_compter_accompagnement": zero, "preparer_historique": historique, "savoir_pour": vide,
                   "fetch_banque_qr": liste, "journaliser_cout": rien, "log_exchange": rien, "_rpc_service": rien}.items():
        monkeypatch.setattr(dg, nom, f)
    monkeypatch.setattr(dg, "refuser_st1", lambda ident: None)
    monkeypatch.setattr(dg, "journaliser_usage", lambda *a, **k: None)
    monkeypatch.setattr(dg, "passer_en_5_5", lambda payload, svlbh: payload["model"])
    monkeypatch.setattr(dg, "_http", lambda: _Client(envois))
    corps = dg.AccompagnementRequest(messages=[dg.ChatTurn(role="user", content="SAVOIR\nEn cas d'acouphène…")])
    asyncio.run(dg.digisha_accompagnement(request=None, body=corps, x_digisha_token=None, authorization="Bearer t"))
    (envoi,) = envois
    systeme = json.dumps(envoi["system"], ensure_ascii=False)
    assert "Tu n'enregistres pas de savoir toi-même" in systeme and "feuille Savoir" in systeme
    assert "schémas synoptiques" in dg.RANGER_SAVOIR_CADRE
