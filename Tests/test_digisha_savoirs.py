"""Les savoirs des apps (06.11.2026) : DiGiSha les cherche par l'outil chercher_savoir, à son stade ; et la marque
⟦Corrigé : …⟧ range une correction de Patrick dans le lexique."""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from routers import digisha_savoirs as sv
from routers.digisha_apprendre import corriger_en_seance, extraire_corrige, texte_de_correction


def _premier(savoir, requete, stade):
    r = json.loads(sv.chercher(savoir, requete, stade))
    return r, (r["resultats"][0]["entree"] if r.get("resultats") else None)


def test_tous_les_savoirs_sont_charges():
    # 23 le 13.12.2026 : 22 tirés des apps, des pages et de la base (data/savoirs_apps.json), 1 d'enseignement posé à côté
    assert set(sv.SAVOIRS) == {"rose_des_vents", "types_de_lmasc", "sephiroth_chromatique", "wu_shen_dynapathomu",
                               "hdom_phantom", "dodecaedre_branches", "meridiens_vifa", "srotas", "programmes_negatifs",
                               "cent_dix_hz", "energies_parasitaires", "heritages_transgenerationnels",
                               "apres_liberation_bipolarite",
                               "montagnes_chateaux_d_eau", "cle_electro_phases_1_2", "cle_electro_phase_4",
                               "benshen_chrono_acupuncture", "palette_de_lumiere", "soin_vifa_entites_familiales",
                               "gematrie_cartes_audit", "teinte_couleur_ame", "semaine_acceleration",
                               "tecar_post_partum", "enepar", "liberation_pn", "sp4_gongsun", "livre_t5"}
    for s in sv.SAVOIRS.values():
        assert s["versions"] and all(v["entrees"] and v["source"] and v["stade"] in (1, 2, 3, 4, 5, 6) for v in s["versions"])
    # Les savoirs en ST6 sont ceux des pages qui ne vivent que dans le cockpit : Benshen (09.12) et le Soin VIFA des entités
    # familiales (12.12), l'article SP4 Gongsun et les huit points confluents (14.12). La Palette de Lumière y était aussi
    # depuis le 10.12 ; 12.12.2026, Patrick : « dès ST2 et on pousse ».
    assert {k for k, s in sv.SAVOIRS.items() if any(v["stade"] == 6 for v in s["versions"])} == {
        "benshen_chrono_acupuncture", "soin_vifa_entites_familiales", "sp4_gongsun"}


def test_la_table_des_meridiens_porte_chong_mai():
    """07.11.2026 — Patrick : « ouvrir la table des méridiens dans svlbh-priv-4 pour extraire les informations Chong Mai »."""
    chong = _premier("meridiens_vifa", "Chong Mai", 2)[1]
    assert chong["abbr"] == "Chg" and chong["genre"] == "vaisseau extraordinaire" and chong["yuanPoint"] == "SP4 Gongsun"
    assert "Mer du Sang" in chong["protectionNote"] and "color" not in chong
    # lue au cœur (svlbh-core SVLBHMeridiens20, v0.198.0) : le Triple Réchauffeur est TE, jamais TH (DEC Patrick 04.08)
    abbrs = {e["abbr"] for e in sv.SAVOIRS["meridiens_vifa"]["versions"][0]["entrees"]}
    assert "TE" in abbrs and "TH" not in abbrs and len(abbrs) == 20
    assert sv.SAVOIRS["meridiens_vifa"]["versions"][0]["source"].startswith("svlbh-core/")


def test_le_dodecaedre_par_niveau():
    """07.11.2026 — Patrick : « la face 5 fenêtre 7h-9h Na Zi Fa Chén 5ème des 12 branches terrestres ». Niveau 1 = ST2,
    Niveau 2 = ST3, Niveau 3 = ST5 (DEC Patrick 04.08.2026)."""
    face5 = lambda st: _premier("dodecaedre_branches", "face 5 Chén", st)[1]
    assert face5(2)["fenetre"] == "7 h – 9 h (Na Zi Fa)" and face5(2)["meridien"] == "ST — Estomac" and "harmonie_六合" not in face5(2)
    assert face5(3)["harmonie_六合"] == "酉 Yǒu" and "linggui_bafa" not in face5(3)
    assert face5(5)["linggui_bafa"]["valeur_de_la_branche"] == 10 and face5(6)["opposition_六沖"] == "戌 Xū"
    assert [v["stade"] for v in sv.SAVOIRS["dodecaedre_branches"]["versions"]] == [2, 3, 5]


def test_une_cle_se_trouve_en_premier():
    assert _premier("rose_des_vents", "NNO", 2)[1]["cle"] == "NNO"
    assert _premier("types_de_lmasc", "KI-DE-03", 2)[1]["cle"] == "KI-DE-03"
    assert _premier("hdom_phantom", "GV4", 2)[1]["nom"] == "Porte du Sacrum"
    assert _premier("wu_shen_dynapathomu", "hun→shen", 2)[1]["cle"] == "hun→shen"


def test_le_stade_ferme_ce_qui_est_au_dessus():
    # D22 vit dans Ancrage (z3) : une ST2 ne la lit pas, une ST3 oui.
    assert json.loads(sv.chercher("hdom_phantom", "D22", 2))["trouves"] == 0
    assert json.loads(sv.chercher("hdom_phantom", "D22", 3))["trouves"] > 0
    # La DynaPathoMu de Pro Core (z4) n'apparaît qu'en ST4.
    sources = lambda st: {r["source"] for r in json.loads(sv.chercher("wu_shen_dynapathomu", "cascade", st))["resultats"]}
    assert not any("Pro Core" in s for s in sources(3))
    assert sv.versions_lisibles(sv.SAVOIRS["wu_shen_dynapathomu"], 4)[-1]["app"] == "SVLBH Pro Core"


def test_sans_stade_pas_d_outil_et_en_st1_les_pages_publiques_seules():
    # 04.12.2026 : les pages 110 Hz de svlbh.com sont publiques → ST1. 08.12.2026 : la Semaine d'accélération aussi (une seule
    # version, stade 1 : Patrick, 21.11 « elle peut aller sur tous les modules », puis 08.12 « les 36 Modules sont ok pour
    # DiGiSha 300% »). 14.12.2026 : le chapitre 3 du T5 (« le sang ou la monade »), que priv publie dès ST1 (garde du site) ;
    # rien d'autre n'y descend.
    assert sv.outil(0) is None and sv.outil(1)["input_schema"]["properties"]["savoir"]["enum"] == [
        "cent_dix_hz", "livre_t5", "semaine_acceleration"]
    assert sv.stade_de("ST4") == 4 and sv.stade_de(None) == 0 and sv.stade_de("ST6") == 6


def test_lmasc_une_seule_entree_par_type():
    cles = [e["cle"] for _, e in sv._entrees(sv.SAVOIRS["types_de_lmasc"], 9)]
    assert len(cles) == len(set(cles))


def test_requete_vide_rend_la_liste_des_cles():
    # 11.12.2026 : la résultante vectorielle de VIFA (ST2) se range entre les 16 directions de VIFA et les 12 de « Et après »
    r = json.loads(sv.chercher("rose_des_vents", "", 3))
    assert [v["stade"] for v in r["versions"]] == ["ST2", "ST2", "ST3"] and "NNE" in r["versions"][0]["cles"]


def test_le_resultat_est_borne_et_nomme_ce_qu_il_coupe():
    assert len(sv.chercher("hdom_phantom", "chakra symptomes signes", 9)) <= sv.MAX_CAR_RESULTAT
    r = json.loads(sv.chercher("types_de_lmasc", "LR foie", 4))
    assert r["trouves"] > len(r["resultats"])
    assert any(x.startswith("LR-DE-") for x in r["autres_a_redemander_par_cle"])


def test_la_boucle_execute_l_outil_puis_rend_la_reponse():
    appels = []

    async def poster(p):
        appels.append(json.loads(json.dumps(p)))
        if len(appels) == 1:
            return {"stop_reason": "tool_use", "usage": {"input_tokens": 10, "output_tokens": 5},
                    "content": [{"type": "tool_use", "id": "t1", "name": "chercher_savoir",
                                 "input": {"savoir": "rose_des_vents", "requete": "NNO"}}]}
        return {"stop_reason": "end_turn", "usage": {"input_tokens": 20, "output_tokens": 7},
                "content": [{"type": "text", "text": "NNO : Endométriose…"}]}

    data, faites = asyncio.run(sv.appeler_avec_savoirs(poster, {"messages": [{"role": "user", "content": "NNO ?"}]}, 2))
    assert faites == ["rose_des_vents:NNO"]
    assert data["usage"] == {"input_tokens": 30, "output_tokens": 12}
    assert appels[0]["tools"][0]["name"] == "chercher_savoir"
    resultat = appels[1]["messages"][-1]["content"][0]
    assert resultat["type"] == "tool_result" and "NNO" in resultat["content"]


def test_la_boucle_s_arrete_apres_deux_recherches():
    appels = []

    async def poster(p):
        appels.append(p.get("tool_choice"))
        if p.get("tool_choice") == {"type": "none"}:
            return {"stop_reason": "end_turn", "usage": {}, "content": [{"type": "text", "text": "ok"}]}
        return {"stop_reason": "tool_use", "usage": {},
                "content": [{"type": "tool_use", "id": f"t{len(appels)}", "name": "chercher_savoir",
                             "input": {"savoir": "hdom_phantom", "requete": "GV4"}}]}

    payload = {"messages": []}
    data, faites = asyncio.run(sv.appeler_avec_savoirs(poster, payload, 3))
    assert len(faites) == sv.MAX_TOURS_OUTIL and appels[-1] == {"type": "none"} and data["stop_reason"] == "end_turn"
    assert payload["messages"][-1]["content"][-1] == {"type": "text", "text": sv.DERNIERE_PASSE}


def test_sans_stade_aucun_outil_n_est_envoye():
    vus = []

    async def poster(p):
        vus.append(p)
        return {"stop_reason": "end_turn", "usage": {}, "content": []}

    asyncio.run(sv.appeler_avec_savoirs(poster, {"messages": []}, 0))
    assert "tools" not in vus[0]


# ── La marque ⟦Corrigé : …⟧ ──────────────────────────────────────────────────────────────────────────────────────

def test_la_marque_corrige_est_retiree_et_lue():
    t, c = extraire_corrige("Tu as raison.\n⟦Corrigé : absinthe — la table des Dark entities de HVLBH Priv-6 la libère⟧")
    assert t == "Tu as raison."
    assert c == [("absinthe", "la table des Dark entities de HVLBH Priv-6 la libère")]


def test_deux_corrections_au_plus_sans_doublon():
    _, c = extraire_corrige("x\n⟦Corrigé : A — 1⟧\n⟦Corrigé : a — 2⟧\n⟦Corrigé : B⟧\n⟦Corrigé : C — 3⟧")
    assert c == [("A", "1"), ("B", "")]


def test_ses_mots_d_abord():
    assert texte_de_correction("Correction : c'est GV20", "porte du Sommet", "06.11.2026") == \
        "Correction de Patrick du 06.11.2026 : « Correction : c'est GV20 » — retenu : porte du Sommet"


def test_la_correction_part_en_base_par_la_porte_de_patrick():
    vus = []

    async def rpc(nom, args):
        vus.append((nom, args))
        return "nouveau"

    r = asyncio.run(corriger_en_seance(rpc, [("absinthe", "Dark entities")], "306c2408", "Correction : …", "06.11.2026"))
    assert r == ["nouveau"]
    assert vus == [("digisha_a_apprendre_appris_en_seance",
                    {"p_terme": "absinthe", "p_svlbh": "306c2408",
                     "p_texte": "Correction de Patrick du 06.11.2026 : « Correction : … » — retenu : Dark entities"})]
    assert asyncio.run(corriger_en_seance(rpc, [("x", "")], None, "m", "j")) == []


def test_un_chiffre_seul_departage_les_faces():
    """14.11.2026 — servi le 13.11 : « face 8 » rendait les faces 1 et 2 (le chiffre était jeté, « face » est dans toutes
    les clés), et DiGiSha cherchait une seconde fois par le nom entier."""
    for n, nom in ((8, "Face 8"), (5, "Face 5"), (7, "Face 7"), (10, "Face 10")):
        d = json.loads(sv.chercher("dodecaedre_branches", f"face {n}", 9))
        assert str(d["resultats"][0]["entree"]["cle"]).startswith(nom + " "), (n, d["resultats"][0]["entree"]["cle"])


def test_une_entree_deja_rendue_dans_la_reponse_est_nommee_pas_renvoyee():
    deja: set = set()
    un = json.loads(sv.chercher("dodecaedre_branches", "face 8", 9, deja))
    cles = [str(r["entree"]["cle"]) for r in un["resultats"]]
    assert cles and deja
    deux_texte = sv.chercher("dodecaedre_branches", "Face 8 — 未 Wèi", 9, deja)
    deux = json.loads(deux_texte)
    assert cles[0] in deux["deja_rendues_plus_haut_dans_cette_reponse"]
    assert cles[0] not in [str(r["entree"]["cle"]) for r in deux["resultats"]]
    # Sans mémoire (un autre message), la même recherche rend l'entrée entière.
    assert cles[0] in [str(r["entree"]["cle"]) for r in json.loads(sv.chercher("dodecaedre_branches", "Face 8 — 未 Wèi", 9))["resultats"]]


def test_les_srotas_par_numero_et_par_stade():
    """02.12.2026 — Patrick : « si j'écris 01 Prana bloqué dans la relation par 31 immunity et 18 mucous membrane, il s'agit
    du contenu du tableau » ; les srotas se lisent dès ST3, le type Biblical Dark Entity dès ST5 (seuil du décodeur)."""
    assert _premier("srotas", "01 Prāna", 3)[1]["cle"] == "01 Prāna"
    n31 = _premier("srotas", "31", 3)[1]
    assert (n31["code"], n31["srotas"], n31["couche"], n31["texte_source"]) == ("04.1.3", "04 Rasa", "1 Fonctions", "Immunity")
    n18 = _premier("srotas", "18 mucous membrane", 3)[1]
    assert (n18["code"], n18["srotas"], n18["ponts"]) == ("02.3.1", "02 Ambu", ["P07 tube digestif"])
    assert _premier("srotas", "P07", 3)[1]["numeros"] == [6, 18, 27]
    # 04.12 — les PN du décodeur sur 5 (Left chamber of the heart) et 141 (Heart, Mano)
    for n in ("5", "141"):
        pn = _premier("srotas", n, 3)[1]
        assert pn["numero"] == int(n) and [x[:4] for x in pn["programmes_negatifs"]] == ["10.1", "10.9"], n
    # 04.12 — Patrick : « la table des bee srotas a été validée par patrick hier » : plus aucun pont « à valider »
    ponts = [e for e in sv.SAVOIRS["srotas"]["versions"][0]["entrees"] if e["genre"] == "pont entre srotas"]
    assert len(ponts) == 23 and all("statut" not in p and "03.12.2026" in p["validation"] for p in ponts)
    numeros = [e["numero"] for e in sv.SAVOIRS["srotas"]["versions"][0]["entrees"] if e["genre"] == "donnée du tableau"]
    assert numeros == list(range(1, 150))
    assert "erreur" in json.loads(sv.chercher("srotas", "31", 2))
    assert _premier("srotas", "Biblical Dark Entity", 4)[1]["cle"] != "Biblical Dark Entity"
    assert _premier("srotas", "Biblical Dark Entity", 5)[1]["types"] == ["Angel", "Antichrist", "Great Adversary"]


def test_les_programmes_negatifs_par_numero():
    """04.12.2026 — Patrick : « ajouter au savoir les 120 programmes négatifs de défunts dans les app disposant de l'onglet
    Libération PN ». Un numéro pointé se cherche entier : « 3.4 » n'est pas « 4.3 », « 12.10 » n'est pas « 12.1 »."""
    entrees = sv.SAVOIRS["programmes_negatifs"]["versions"][0]["entrees"]
    pn = [e for e in entrees if e["genre"] == "programme négatif"]
    assert len(pn) == 120 and len({e["numero"] for e in pn}) == 120
    assert len([e for e in entrees if e["genre"] == "catégorie de programmes négatifs"]) == 12
    for requete, numero in [("3.4", "3.4"), ("PN 4.3", "4.3"), ("12.10", "12.10"), ("programme 12.1", "12.1"), ("1.1", "1.1")]:
        assert _premier("programmes_negatifs", requete, 2)[1]["numero"] == numero, requete
    assert _premier("programmes_negatifs", "1.1", 2)[1]["fcb"] == "FCB Tronc : « Ma valeur égale ma productivité »"
    assert _premier("programmes_negatifs", "STAGNATION QI FOIE", 2)[1]["cle"].startswith("3. STAGNATION QI FOIE")
    assert "erreur" in json.loads(sv.chercher("programmes_negatifs", "3.4", 1))


def test_l_onglet_meridiens_mtc_de_vifa_entier():
    """04.12.2026 — Patrick : « je veux que DiGiSha connaisse les deux » : les trois joyaux de Chong Mai (dès ST2, comme la
    table) et le Protocole Thyroïde Abo 79 (dès ST3, son seuil dans l'app)."""
    chong = _premier("meridiens_vifa", "joyaux de Chong Mai", 2)[1]
    assert chong["abbr"] == "Chg" and chong["joyaux_de_l_onglet"] == ["Joyau Protéger", "Joyau Assécher", "Joyau Gui"]
    gui = _premier("meridiens_vifa", "joyau Gui", 2)[1]
    assert gui["cle"] == "Joyau Gui" and "logo de l'app VIFA" in gui["ce_que_c_est"] and "statut" in gui
    assert _premier("meridiens_vifa", "joyau Protéger", 2)[1]["couleur"].startswith("#E07B39")
    abo = _premier("meridiens_vifa", "Abo 79 Protocole Thyroïde", 3)[1]
    assert abo["sections"] == ["Le geste", "L'axe intestinal — pourquoi le Gros Intestin", "Repères du protocole"]
    assert abo["conclusion"].startswith("Un seul protocole, une seule entrée")
    assert len(_premier("meridiens_vifa", "Le geste", 3)[1]["etapes"]) == 4
    assert _premier("meridiens_vifa", "11ᵉ côte", 3)[1]["cle"] == "11 incarnations → la 11ᵉ côte"
    assert not any("Thyro" in json.dumps(r["entree"], ensure_ascii=False)
                   for r in json.loads(sv.chercher("meridiens_vifa", "Abo 79 Protocole Thyroïde", 2))["resultats"])


def test_les_pages_110_hz_de_svlbh_com():
    """04.12.2026 — Patrick : « je veux que DiGiSha possède le savoir de svlbh.com/110hz et svlbh.com/110hz/duo ». Pages
    publiques : dès ST1 — avec la Semaine d'accélération (08.12) et le chapitre 3 du T5 (14.12), et rien d'autre."""
    assert sorted(k for k, s in sv.SAVOIRS.items() if sv.versions_lisibles(s, 1)) == [
        "cent_dix_hz", "livre_t5", "semaine_acceleration"]
    assert sv.outil(0) is None and sv.outil(1)["input_schema"]["properties"]["savoir"]["enum"] == [
        "cent_dix_hz", "livre_t5", "semaine_acceleration"]
    cook = _premier("cent_dix_hz", "bascule des hémisphères Cook", 1)[1]
    assert "Effet spécifique : 110 Hz uniquement" in cook["faits"]
    assert _premier("cent_dix_hz", "Newgrange", 1)[1]["chambres"][0] == "Newgrange 110 Hz"
    theta = _premier("cent_dix_hz", "thêta", 1)[1]
    assert theta["cle"] == "Thêta 4 – 8 Hz" and "▶ Schumann · Δ 7,83 Hz" in theta["ecouter"]
    duo = _premier("cent_dix_hz", "duo Féminin Masculin", 1)[1]
    assert duo["generateurs"][0].startswith("Féminin : 110.00 Hz") and "|fF − fM|" in duo["battement"]
    assert "sommeil profond sans rêve : le corps" in _premier("cent_dix_hz", "Delta", 1)[1]["texte"]


def test_un_numero_pointe_reste_un_mot():
    assert sv._mots("PN 3.4, 12.10 et 04.1.3 fin.") == ["pn", "3.4", "12.10", "04.1.3", "fin"]


def test_la_route_des_savoirs_est_au_proprietaire_seul(monkeypatch):
    """04.12.2026 — la page cockpit /admin/digisha/savoirs lit les savoirs tels que DiGiSha les a ; personne d'autre."""
    from fastapi import HTTPException
    from routers import digisha as dg
    reponses = {"Bearer patrick": True, "Bearer anne": False}

    async def faux_rpc(authorization, nom, corps, timeout=10):
        assert nom == "is_owner_st6"
        return reponses.get(authorization)
    monkeypatch.setattr(dg, "_rpc_personne", faux_rpc)
    r = asyncio.run(dg.savoirs_de_digisha("Bearer patrick"))
    assert set(r["savoirs"]) == set(sv.SAVOIRS) and "srotas" in r["savoirs"]
    for qui in ("Bearer anne", None):
        try:
            asyncio.run(dg.savoirs_de_digisha(qui))
            raise AssertionError("une autre personne a lu les savoirs")
        except HTTPException as e:
            assert e.status_code == 403



def test_le_decodeur_des_srotas_porte_ses_ajouts_du_05_12():
    # Patrick, 05.12.2026 : « les méridiens impliqués et les ajouts sur les srotas » + « une explication brève de ce que
    # sont les srotas ».
    j = json.loads(sv.chercher("srotas", "qu'est-ce que les srotas", 3))
    definition = j["resultats"][0]["entree"]
    assert definition["genre"] == "définition"
    assert "ni à la génération" in definition["mots_de_patrick"]
    j = json.loads(sv.chercher("srotas", "LR Foie", 3))
    assert "LR (Foie)" in j["resultats"][0]["entree"]["cle"]
    assert json.loads(sv.chercher("srotas", "83", 3))["resultats"][0]["entree"]["reactivations"]
    assert json.loads(sv.chercher("srotas", "Tourmaline noire", 3))["resultats"][0]["entree"]["cle"] == "Pierre — Tourmaline noire"


def test_les_lectures_du_18_et_du_27_entieres():
    """11.12.2026 — les textes que Patrick a donnés au décodeur pour le 18 et le 27 : une section sans titre est le texte de
    la lecture elle-même, et la liste numérotée du 18 (trois couches de la muqueuse) ne tombe plus."""
    muqueuse = _premier("srotas", "muqueuse gastro-intestinale", 3)[1]
    assert muqueuse["cle"] == "La muqueuse gastro-intestinale" and muqueuse["sur"] == "18 GI mucous membrane"
    assert muqueuse["texte"][-4:-1] == ["1. un **épithélium**,", "2. une **lamina propria** (tissu conjonctif),",
                                        "3. une **muscularis mucosae** (fine couche musculaire)."]
    assert "sections" not in muqueuse and muqueuse["source"].startswith("Texte donné par Patrick le 11.12.2026")
    jonction = _premier("srotas", "jonction iléocæcale", 3)[1]
    assert jonction["sur"] == "27 GI tract, lips through to ileocecal" and "**fosse iliaque droite**" in jonction["texte"][2]
    donnee = _premier("srotas", "18", 3)[1]
    assert donnee["lectures"] == ["La muqueuse gastro-intestinale"]
    assert not [e["cle"] for s in sv.SAVOIRS.values() for v in s["versions"] for e in v["entrees"] if str(e.get("cle")).endswith("— ")]


def test_les_energies_parasitaires_du_socle():
    # Patrick, 06.12.2026 : « je veux ajouter le savoir de énergies parasitaires à DiGiSha ».
    v = sv.SAVOIRS["energies_parasitaires"]["versions"][0]
    assert v["stade"] == 2
    # 15.12.2026 (carte 3113f4bd) : 49e permanente « DNA Consciousness », temporaires insérées en 14, 15 et 18.
    # 17.12.2026 (carte 8aea3747, socle v0.2.60) : 50e permanente « Prion », insérée à la place 14 ; Evil Eye passe en 15.
    assert sum(e.get("famille") == "permanente" for e in v["entrees"]) == 50
    assert sum(e.get("famille") == "temporaire" for e in v["entrees"]) == 22
    evil = json.loads(sv.chercher("energies_parasitaires", "Evil Eye", 2))["resultats"][0]["entree"]
    assert evil["numero"] == 15 and evil["niveau"] == "D6-D4" and "VB37" in evil["liberation"]
    assert "erreur" in json.loads(sv.chercher("energies_parasitaires", "Evil Eye", 1))


def test_une_energie_inseree_decale_le_rang_mais_garde_la_cle_des_soins_enregistres():
    # Patrick, 15.12.2026 : « Quand je dis ajouter sur la place 15 ça veut dire que 15 devient 16 et tous se décalent ».
    # Les soins enregistrés portent la clé (« temporary-14 » = Sarcasm) : elle ne bouge pas, seul le rang suit sa liste.
    v = sv.SAVOIRS["energies_parasitaires"]["versions"][0]["entrees"]
    for famille, type_ in (("permanente", "permanent"), ("temporaire", "temporary")):
        liste = [e for e in v if e.get("famille") == famille]
        assert [e["numero"] for e in liste] == list(range(1, len(liste) + 1))
        ids = [e["id_enregistre"] for e in liste]
        assert len(set(ids)) == len(ids)
        assert all(e["id_enregistre"] == f"{type_}-{e.get('cle_enregistree', e['numero'])}" for e in liste)
    temp = [e["nom"] for e in v if e.get("famille") == "temporaire"]
    assert temp[12:22] == ["Psychic Attack", "Other Consciousness", "Narcissist Consciousness", "Sarcasm Energy", "Self-Doubt",
                           "Relationship Consciousness", "Suppression Energy", "Vampire Energy", "Vex Energy", "Verbal Curse"]
    sarcasm = _premier("energies_parasitaires", "Sarcasm", 2)[1]
    assert (sarcasm["numero"], sarcasm["cle_enregistree"], sarcasm["id_enregistre"]) == (16, 14, "temporary-14")
    assert _premier("energies_parasitaires", "temporaire 14", 2)[1]["nom"] == "Other Consciousness"
    assert _premier("energies_parasitaires", "temporaire 18", 2)[1]["nom"] == "Relationship Consciousness"
    dna = _premier("energies_parasitaires", "permanente 50", 2)[1]
    assert (dna["nom"], dna["id_enregistre"], dna.get("cle_enregistree")) == ("DNA Consciousness", "permanent-49", 49)
    # socle v0.2.60 (carte 8aea3747) : la Prion, dans les mots de Patrick (nom tel que tapé), rang 14, clé neuve 50
    prion = _premier("energies_parasitaires", "permanente 14", 2)[1]
    assert (prion["nom"], prion["numero"], prion["id_enregistre"], prion["niveau"]) == (
        "Prion - particules infectieueses protéiques", 14, "permanent-50", "D10")
    assert prion["description"] == ("Même si un organisme physique n'est pas présent sa forme énergétique très "
                                    "déséquilibrante peut potentiellement créer les mêmes symptômes")
    assert prion["liberation"] == ("Libération de l'énergie avec un aimant ou ta main sur n'importe quelle longueur du "
                                   "méridien gouverneur")
    # socle v0.2.56 : les libérations des trois nouvelles, dans les mots de Patrick
    assert dna["liberation"] == "Réalignement du Hara et de la Monade pour transmuter le plomb"
    par_nom = {e.get("nom"): e for e in v if e.get("famille") == "temporaire"}
    assert par_nom["Narcissist Consciousness"]["liberation"] == ("Protocole 3600% - définir la Valeur sur 10 et le nombre "
                                                                 "d'apprenantes à aider")
    assert par_nom["Relationship Consciousness"]["liberation"] == "Recentrer le positionnement de l'Âme en X"
    # un soin enregistré se lit par son identifiant : la table des clés déplacées le nomme
    usage = _premier("energies_parasitaires", "comment lire", 2)[1]
    assert "temporary-14 = Sarcasm Energy (temporaire 16)" in usage["cles_qui_different_du_rang"]
    assert "temporary-20 = Other Consciousness (temporaire 14)" in usage["cles_qui_different_du_rang"]
    assert "permanent-50 = Prion - particules infectieueses protéiques (permanente 14)" in usage["cles_qui_different_du_rang"]
    assert "permanent-14 = Evil Eye (permanente 15)" in usage["cles_qui_different_du_rang"]
    # la ligne ⟦EnePar⟧ de la Clé électro porte le rang ; les codes d'un soin enregistré, la clé
    enepar = {e["cle"]: e for e in sv.SAVOIRS["enepar"]["versions"][0]["entrees"]}
    assert "n° <rang dans sa famille" in enepar["EnePar — la ligne ⟦EnePar : …⟧"]["forme"][0]
    codes = enepar["EnePar — les codes du soin enregistré"]["energies"]
    assert "jamais le rang" in codes and "temporary-14 = Sarcasm Energy (temporaire 16)" in codes
    assert "(50 permanentes, 22 temporaires)" in sv.SAVOIRS_CADRE


def test_la_fiche_de_generation_epuisement_en_st3():
    # Patrick, 06.12.2026 : Gu, Phases, ouvertures temporaires ou permanentes — « ce sera lu au stade ST3 parce que DiGiSha
    # n'est pas dispo avant ST3 » ; « et oui ajoute le stp ».
    phases = json.loads(sv.chercher("energies_parasitaires", "Phases", 3))["resultats"][0]["entree"]
    assert [p.split(" (")[0] for p in phases["phases"]] == ["Survie", "Pouvoir", "Expression", "Déconnexion"]
    gu = json.loads(sv.chercher("energies_parasitaires", "Gu de la génération", 3))["resultats"][0]["entree"]
    assert len(gu["registre"]) == 17 and gu["seuil"].startswith("15 types dès ST2")
    ouv = json.loads(sv.chercher("energies_parasitaires", "ouvertures temporaires", 3))["resultats"][0]["entree"]
    assert len(ouv["ouvertures"]) == 6
    assert json.loads(sv.chercher("energies_parasitaires", "Phases", 2))["trouves"] == 0
    # l'iPhone et la Clé électro Mac posent plusieurs statuts par génération (corrigé le 14.12 : le savoir disait « un »)
    statut = _premier("energies_parasitaires", "Statut de la génération", 3)[1]
    assert statut["choix"] == "plusieurs" and statut["statuts"][0] == "O = Origine"


def test_la_fenetre_epuisement_de_la_cle_electro_mac_et_ses_pierres():
    """14.12.2026, Patrick (fenêtre digisha) : « je veux que le savoir de la fenêtre épuisement / énergies parasitaire y
    compris les Generations soit ajouté à DiGiSha ». Les 8 pierres et leurs fiches (onglet Épuisement de Priv-1 aussi) dès
    ST3 ; la fenêtre de la Clé électro Mac — parties, générations, Fork, dosage, soins — dès ST4, comme l'app."""
    S = "energies_parasitaires"
    _, _, pierres, fenetre = sv.SAVOIRS[S]["versions"]
    assert pierres["stade"] == 3 and pierres["source"] == "svlbh-socle/Sources/SVLBHSocle/Models/SVLBHAuditEntites.swift"
    assert fenetre["stade"] == 4
    assert fenetre["source"] == "svlbh-cleelectro-ios/CleElectroApp/Epuisement/EpuisementVueMac.swift"
    usage = _premier(S, "Pierres de la séance Épuisement comment lire", 3)[1]
    assert usage["charge"] == ["moins de 6 phrases auditées non libérées : « Charge modérée »",
                               "6 et plus : « ⚡️ Charge sévère — sélectionner 3+ pierres »",
                               "10 et plus : « ⚠️ Charge critique — protection maximale »"]
    assert usage["pierres_qui_protegent_les_phrases_auditees"] == ["Shungite élite I", "Aegyrine"]
    assert usage["duree_par_defaut"] == "7 jours ; Obsidienne noire : 5 jours"
    fiches = [e for e in pierres["entrees"] if e["genre"] == "pierre de la séance Épuisement"]
    assert len(fiches) == 8 and all(e["signature"] and e["contexte_svlbh"] and e["usage_en_accompagnement"] for e in fiches)
    tourm = _premier(S, "Tourmaline noire", 3)[1]
    assert tourm["placement"] == "Périmètre cabinet + sous la table" and tourm["purification"] == "Eau salée 12 h · Soleil 4 h"
    assert tourm["absorbe"] == ["Champs denses", "Empreintes vibratoires", "Liens ancestraux"] and tourm["jours_par_defaut"] == 7
    kyanite = _premier(S, "Kyanite noire", 3)[1]
    assert kyanite["usage_en_accompagnement"].endswith("Seule pierre de la collection ne nécessitant aucune purification.")
    assert "erreur" not in json.loads(sv.chercher(S, "Tourmaline noire", 3))
    assert json.loads(sv.chercher(S, "Tourmaline noire", 2))["trouves"] == 0
    # la fenêtre : ST4 seulement (en ST3, « Fork galactique » ne trouve que la Nuummite, « Fork guerres galactiques C12 »)
    en_st3 = json.loads(sv.chercher(S, "Fork galactique", 3)).get("resultats", [])
    assert [r["entree"]["cle"] for r in en_st3] == ["Pierre de protection — Nuummite (3.5 Ga) · Amphibolite"]
    lire = _premier(S, "fenêtre Énergies parasites qui m'épuisent comment lire", 4)[1]
    assert lire["parties"][:3] == ["« Pierres »", "« 110 Hz · Duo »", "« Mes soins enregistrés »"]
    assert lire["parties"][-1] == "« Enregistrer la séance » / « Mettre à jour le soin »"
    gens = _premier(S, "générations G1, G2", 4)[1]
    assert gens["texte"].startswith("La séance commence avec G1 ; « + Génération » ajoute la suivante")
    assert gens["fiche_depliee"] == ["Abuseur", "Victime", "Ouvertures Temporaires", "Ouvertures Permanentes", "Phases",
                                     "Gui 鬼", "Méridiens", "Statut", "Validée ✓"]
    assert gens["generation_remplie"].endswith("ouverture temporaire, ouverture permanente, Validée ✓")
    fork = _premier(S, "Fork galactique", 4)[1]
    assert "« TIF-3-KET »" in fork["texte"] and "5 codes secondaires" in fork["champs"]
    dosage = _premier(S, "dosage et pierres posées", 4)[1]["dosage"]
    assert dosage["Minutes"] == "5 à 120 min, par pas de 5 (par défaut 30 min)" and dosage["Jours"].startswith("+1 à +30 j")
    soins = _premier(S, "Mes soins enregistrés", 4)[1]
    assert soins["liste_vide"] == "Aucun soin enregistré pour l'instant." and soins["bouton_du_bandeau"] == "En faire un nouveau soin"
    assert "« Rappeler ce soin ? »" in soins["texte"] and "« Auto-soin »" in soins["texte"]


def test_les_fcd_a_cote_des_programmes_negatifs():
    # Patrick, 06.12.2026 : « je veux que le savoir FCD - le menu adjacent des programmes négatifs soit ajouté à DiGiSha ».
    fcd = json.loads(sv.chercher("programmes_negatifs", "FCD 3", 2))["resultats"][0]["entree"]
    assert fcd["numero"] == 3 and fcd["croyance"] == "« L'amour mène toujours à la douleur »"
    liste = json.loads(sv.chercher("programmes_negatifs", "fausses croyances directrices", 2))["resultats"][0]["entree"]
    assert len(liste["items"]) == 7


def test_comment_savoir_si_vous_avez_une_entite_en_vous():
    # Patrick, 06.12.2026 : « le savoir intégration des héritages transgénérationnels - symptômes localisé dans DiGiSha -
    # Comment savoir si vous avez une entité en vous ». Lu dans la base (auto_soin_template), ST3.
    d = json.loads(sv.chercher("heritages_transgenerationnels", "symptômes localisés", 3))["resultats"][0]["entree"]
    assert d["cle"] == "D — Symptômes localisés" and "Sur l'utérus → règles douloureuses" in d["verbatim"]
    assert "erreur" in json.loads(sv.chercher("heritages_transgenerationnels", "entité", 2))



def test_apres_liberation_bipolarite_le_programme_priv_entier_en_st2():
    # Patrick, 12.12.2026 : « je veux que le savoir de priv.svlbh.com/programmes/apres-liberation-bipolarité lignée soit
    # ajouté à DiGiSha ». Le programme de la base, mot pour mot : une entrée pour lui, une par bloc, ST2.
    s = sv.SAVOIRS["apres_liberation_bipolarite"]
    assert [v["stade"] for v in s["versions"]] == [2]
    entrees = s["versions"][0]["entrees"]
    assert entrees[0]["genre"] == "programme d'auto-soin" and entrees[0]["page"].endswith("apres-liberation-bipolarite-lignees")
    blocs = [e for e in entrees[1:] if e["genre"] in ("bloc guide", "exercice")]   # puis les vidéos transcrites
    assert len(blocs) == len(entrees[0]["blocs"]) >= 29 and all(b["texte"] for b in blocs)
    assert blocs[0]["cle"] == "Jour 1 · Bloc 1 — Le vide qui n'est pas le tien" and blocs[0]["jour"] == 1
    d = json.loads(sv.chercher("apres_liberation_bipolarite", "culpabilité résignation", 2))["resultats"][0]["entree"]
    assert d["cle"] == "Jour 1 · Bloc 2 — L'ancêtre qui revit la même chose" and "**culpabilité**" in d["texte"]
    assert "erreur" in json.loads(sv.chercher("apres_liberation_bipolarite", "culpabilité", 1))


def test_apres_liberation_bipolarite_ses_images_et_ses_videos():
    # Patrick, 12.12.2026 : « il va falloir modifier DiGiSha pour que les médias y entrent aussi », puis « oui tu pousses et
    # tu fais comme tu proposes ». Les images copiées dans digisha-pieces (lexique/), désignées par ⟦Montrer : bloc⟧ ;
    # les vidéos, transcrites, en entrées à part.
    entrees = sv.SAVOIRS["apres_liberation_bipolarite"]["versions"][0]["entrees"]
    bois = next(e for e in entrees if e["cle"].startswith("Jour 4 · Bloc 7"))
    assert bois["montrer"] == f"⟦Montrer : {bois['cle']}⟧"
    assert [i["chemin"].split("/")[-1] for i in bois["illustrations"]] == [
        "00-planche-chromatique-svlbh.png", "01-planche-annotee-patrick.jpg"]
    assert all(i["chemin"].startswith("lexique/savoir-apres-liberation-bipolarite/") for i in bois["illustrations"])
    images = [i["chemin"] for e in entrees for i in e.get("illustrations", [])]
    assert not any(c.endswith("01-12h18.jpg") for c in images), "la capture avec une adresse électronique reste écartée"
    # Montrer : les images du bloc, à son stade seulement, sans celles déjà rendues par le lexique
    vues = sv.illustrations([bois["cle"]], "06h00", 2)
    assert [v["genre"] for v in vues] == ["photo", "photo"] and vues[0]["titre"].startswith("Jour 4 · Bloc 7")
    assert sv.illustrations([bois["cle"]], "06h00", 1) == []
    assert len(sv.illustrations([bois["cle"]], "06h00", 2, {vues[0]["chemin"]})) == 1
    # Les vidéos : trois, transcrites, chacune rattachée à ses blocs et nommée par eux
    videos = [e for e in entrees if e["genre"] == "transcription de la vidéo"]
    assert len(videos) == 3 and all(v["texte"].startswith("[0:00]") and v["blocs"] for v in videos)
    assert all(any(v["cle"] in e.get("videos", []) for e in entrees) for v in videos)

def test_les_montagnes_chateau_d_eau():
    # Patrick, 07.12.2026 : « Le kailash est une montagne sacrée dont les 4 fleuve irriguent un 50% de l'humanité », puis
    # « oui je le veux sous forme de savoir ». Ses mots tels quels, chaque valeur avec sa source ; ST3.
    r = json.loads(sv.chercher("montagnes_chateaux_d_eau", "Kailash 50 %", 3))["resultats"]
    cles = [x["entree"]["cle"] for x in r]
    assert "Le chiffre de 50 % — les mots de Patrick et les valeurs publiées" in cles
    chiffre = next(x["entree"] for x in r if x["entree"]["cle"].startswith("Le chiffre"))
    assert "« Le kailash est une montagne sacrée dont les 4 fleuve irriguent un 50% de l'humanité » (Patrick, 07.12.2026)" in chiffre["mots_de_patrick"]
    assert any("icimod.org" in v for v in chiffre["valeurs_publiees"])
    g = json.loads(sv.chercher("montagnes_chateaux_d_eau", "Gothard", 3))["resultats"][0]["entree"]
    assert g["continent"] == "Europe" and all("(" in v for v in g["valeurs"])
    assert "erreur" in json.loads(sv.chercher("montagnes_chateaux_d_eau", "Kailash", 2))


def test_la_cle_electro_phases_1_et_2():
    """08.12.2026, Patrick : « je veux ajouter à DigoSha le Savoir priv.svlbh.com/cle-electro Phase I et phase II - Scores de
    lumière du Corps Astral »."""
    r = json.loads(sv.chercher("cle_electro_phases_1_2", "SLCorA Score de Lumière du Corps Astral", 3))["resultats"]
    assert "2.1 SLCorA" in r[0]["entree"]["cle"]
    assert any("1455 AD" in t for t in r[0]["entree"]["contenu"])
    mars = json.loads(sv.chercher("cle_electro_phases_1_2", "Mars éclipse", 3))["resultats"][0]["entree"]
    assert mars["partie"] == "§3 — Ratio de Traumatisme Cosmique" and any("496,28%" in t for t in mars["contenu"])
    op = json.loads(sv.chercher("cle_electro_phases_1_2", "2.3 opérateurs", 3))["resultats"][0]["entree"]
    assert "partie" not in op  # 2.3 suit le §3 dans la page, il n'y appartient pas
    pn = json.loads(sv.chercher("cle_electro_phases_1_2", "Principe fondateur", 3))["resultats"][0]["entree"]
    assert "programmes_negatifs" in pn["renvoi"]
    s2 = json.loads(sv.chercher("cle_electro_phases_1_2", "Épuisement maternel", 3))["resultats"]
    assert any(len(x["entree"].get("etapes", [])) == 13 for x in s2)
    assert "erreur" in json.loads(sv.chercher("cle_electro_phases_1_2", "SLCorA", 1))


def test_la_cle_electro_phase_4():
    """08.12.2026, Patrick : « je veux ajouter le savoir de la Phase IV LIbération es Musculus Deltoidus transgénérationnels
    hérités à DiGiSha »."""
    r = json.loads(sv.chercher("cle_electro_phase_4", "CBS transgénérationnel hérité lignée", 3))["resultats"]
    e = next(x["entree"] for x in r if x["entree"]["genre"] == "section de la page")
    assert e["titre_de_la_page"] == "Libération du CBS Transgénérationnel Hérité"
    assert any("Lignée Maternelle" in t and "Les deux lignées" in t for t in e["contenu"])
    assert any("25+ générations" in t for t in e["contenu"])
    assert any("energies_parasitaires" in t for t in e["contenu"])
    c = json.loads(sv.chercher("cle_electro_phase_4", "Cercle d'Achat", 3))["resultats"][0]["entree"]
    assert any("Phase 5 : Fidélisation" in t for t in c["contenu"])
    assert "erreur" in json.loads(sv.chercher("cle_electro_phase_4", "Deltoidus", 1))


def test_la_semaine_d_acceleration_rend_ses_modules():
    """08.12.2026 — Patrick : « les 36 Modules sont ok pour DiGiSha 300% ». Une seule version, ouverte dès ST1."""
    s = sv.SAVOIRS["semaine_acceleration"]
    assert [v["stade"] for v in s["versions"]] == [1] and len(s["versions"][0]["entrees"]) == 36
    assert "Semaine" in sv.SAVOIRS_CADRE and "36 modules" in sv.SAVOIRS_CADRE
    r = json.loads(sv.chercher("semaine_acceleration", "phrase énergétique", 1))
    assert r["resultats"] and "19" in json.dumps(r["resultats"][0], ensure_ascii=False)


def test_benshen_chrono_acupuncture():
    """09.12.2026, Patrick : « je veux que le savoir Benshen Chrono acupuncture entre au savoir DiGiSha sur
    cockpit.svlbh.com/benshen ». La page ne vit que dans le cockpit : ST6, tant que Patrick n'en dit pas un autre."""
    S = "benshen_chrono_acupuncture"
    # fermé sous ST6 : ni dans l'outil, ni à la recherche
    assert S in sv.outil(6)["input_schema"]["properties"]["savoir"]["enum"]
    assert S not in sv.outil(5)["input_schema"]["properties"]["savoir"]["enum"]
    assert "erreur" in json.loads(sv.chercher(S, "GB13", 5))
    # la carte du point
    _, carte = _premier(S, "GB13", 6)
    assert carte["cle"] == "GB13 Benshen 本神 — Racine de l'Esprit" and carte["pinyin"] == "Běn Shén"
    assert "3 cun latéral à la ligne médiane" in carte["localisation"] and len(carte["fonctions"]) == 4
    # un méridien et sa double-heure ; une branche et son méridien ; un vaisseau et son point de confluence
    _, gb = _premier(S, "GB", 6)
    assert gb["ouverture"] == "23h–01h" and gb["double_heure"] == "Zi 子 · Rat"
    assert any(p.startswith("GB13 Benshen") for p in gb["points_cles"])
    _, wei = _premier(S, "Wei chèvre", 6)
    assert wei["double_heure"] == "13h–15h" and wei["meridien_ouvert"].startswith("SI — Intestin grêle")
    _, du = _premier(S, "Du Mai", 6)
    assert du["point_de_confluence"] == "SI3 Houxi (後谿)" and du["couple_avec"] == "Yang Qiao Mai"
    # les Quatre Piliers : les règles lues dans le code de la page, et l'exemple rendu par son module
    _, piliers = _premier(S, "quatre piliers", 6)
    assert "1984 = 甲子" in piliers["annee"] and len(piliers["mois"]["termes_solaires"]) == 12
    assert piliers["mois"]["cinq_tigres"][0] == "année Jia 甲 ou Ji 己 → mois Yin 寅 : Bing 丙"
    assert piliers["heure"]["cinq_rats"][0] == "jour Jia 甲 ou Ji 己 → heure Zi 子 : Jia 甲"
    ex = piliers["exemple_rendu_par_le_module"]
    assert ex["vrai_temps_solaire"][-1] == "= vrai temps solaire à Suisse (Avenches) : 11:28:10"
    assert ex["piliers"] == ["Heure 丙午 bǐng-wǔ · Horse · Feu · Feu", "Jour 丁巳 dīng-sì · Snake · Feu · Feu",
                             "Mois 庚子 gēng-zǐ · Rat · Métal · Eau", "Année 丙午 bǐng-wǔ · Horse · Feu · Feu"]
    # Linggui Bafa : la table entière (un jour par tronc, douze créneaux) ; l'exemple s'y retrouve
    ding = json.loads(sv.chercher(S, "Linggui Bafa jour Ding", 6))["resultats"][0]["entree"]
    assert ding["cle"] == "Linggui Bafa — jour Ding 丁" and len(ding["creneaux"]) == 12
    assert ding["creneaux"][6] == ("11h–13h · Wu (Cheval) : point principal R6 / KI6 zhaohai (Yin Qiao Mai) ; "
                                   "point combiné P7 / LU7 lieque (Ren Mai)")
    assert ex["linggui_bafa"][1] == "Point principal : R6 / KI6 zhaohai · shining sea · Yin Qiao Mai"
    jours = [e for v in sv.SAVOIRS[S]["versions"] for e in v["entrees"] if e["cle"].startswith("Linggui Bafa — jour ")]
    assert len(jours) == 10 and all(len(j["creneaux"]) == 12 for j in jours)
    # le vrai temps solaire local : la correction d'Avenches
    _, tlt = _premier(S, "vrai temps solaire Avenches", 6)
    assert tlt["lieux"][0] == "Suisse (Avenches) · Europe/Zurich · lon 7.04° → +0h 28m 10s"
    # ce que la page dit elle-même « à valider » porte un statut : cockpit /admin/digisha/savoirs le montre à Patrick
    statuts = {e["cle"]: e["statut"] for v in sv.SAVOIRS[S]["versions"] for e in v["entrees"] if e.get("statut")}
    assert set(statuts) == {"GB13 Benshen 本神 — Racine de l'Esprit", "Najia 纳甲 — esquisse"}
    assert "à valider" in carte["note_svlbh"] and "pas encore validée par Patrick" in statuts[carte["cle"]]


def test_un_terme_qui_porte_la_cle_d_une_entree_est_deja_dans_un_savoir():
    """10.12.2026 — DiGiSha demandait à Patrick des termes qui étaient des entrées de ses savoirs (01 Prāna, Chong Mai…).
    La règle est étroite : tous les mots du terme dans la clé d'une entrée, et le terme couvre la moitié de cette clé."""
    assert sv.deja_dans_un_savoir("Multiples portes") == "hdom_phantom · Multiples portes"
    assert sv.deja_dans_un_savoir("Chong Mai") == "meridiens_vifa · Chg — Chong Mai 衝脈"
    assert sv.deja_dans_un_savoir("01 Prana").startswith("srotas · 01 Pr")
    assert sv.deja_dans_un_savoir("KI-DE-02") == "types_de_lmasc · KI-DE-02"
    for terme in ("structure karmique", "Malachim Nun (נ)", "z99", "COEX", "porte", "Hun", "", "sceller GV16 (Porte de la Nuque)"):
        assert sv.deja_dans_un_savoir(terme) is None, terme


def test_la_palette_de_lumiere():
    """10.12.2026, Patrick : « ajoute le savoir cockpit.svlbh.com/palette-de-lumiere.presentation.html à DiGiSha ». Posé
    d'abord en ST6 (l'article ne vit que dans le cockpit) ; 12.12.2026, Patrick : « dès ST2 et on pousse »."""
    S = "palette_de_lumiere"
    assert S in sv.outil(2)["input_schema"]["properties"]["savoir"]["enum"]
    assert S not in sv.outil(1)["input_schema"]["properties"]["savoir"]["enum"]
    assert "erreur" in json.loads(sv.chercher(S, "gradient ancestral", 1))
    v = sv.SAVOIRS[S]["versions"][0]
    assert v["stade"] == 2 and len(v["entrees"]) == 11 and v["source"].endswith("palette-de-lumiere-presentation.html")
    _, origine = _premier(S, "origine bleu marine", 2)
    assert origine["cle"] == "La Palette de Lumière · 1 Origine" and any("bleu marine #000099" in t for t in origine["contenu"])
    _, grouper = _premier(S, "Mode Grouper", 2)
    assert grouper["etiquette"] == "multi-select" and "liserets jaunes" in grouper["contenu"][0]
    _, dettes = _premier(S, "dettes akakarmiques", 2)
    assert "• Les verts codent les dettes liées au Bois (foie, vésicule biliaire — colères figées)" in dettes["contenu"]
    assert dettes["contenu"][-1].startswith("« Lire une dette akakarmique avec la palette")
    _, liens = _premier(S, "où l'ouvrir", 2)
    assert liens["pas_encore_inscrite"][0] == "Pas encore inscrite ?" and liens["ouvrir_la_palette"][-1].endswith("https://priv.svlbh.com/palette")


def test_le_soin_vifa_des_entites_familiales():
    """12.12.2026, Patrick : « sur cockpit.svlbh.com/soin-cabinet/vifa-entite-familiales je veux ajouter ce savoir à DiGiSha ».
    La page (/soins-cabinet/vifa-entites-familiales) ne vit que dans le cockpit : ST6, tant que Patrick n'en dit pas un autre.
    Ses textes viennent de son module, tels quels ; la page donne les titres et les étiquettes."""
    S = "soin_vifa_entites_familiales"
    assert S in sv.outil(6)["input_schema"]["properties"]["savoir"]["enum"]
    assert S not in sv.outil(5)["input_schema"]["properties"]["savoir"]["enum"]
    assert "erreur" in json.loads(sv.chercher(S, "José Chouraqui", 5))
    v = sv.SAVOIRS[S]["versions"][0]
    assert v["stade"] == 6 and len(v["entrees"]) == 7 and v["source"].endswith("src/lib/cercle/soin-vifa-entites-familiales.ts")
    page = _premier(S, "Soin VIFA", 6)[1]
    assert page["cle"] == "Soin VIFA — Répercussions spirituelles et médicales de la présence d’entités familiales (la page)"
    assert page["statut"].startswith("PRÉPARATION — kickoff 2026-08-06") and page["plan"][-1] == "Points à MESURER en séance"
    jose = _premier(S, "José Chouraqui", 6)[1]
    assert jose["cle"].startswith("Source A — José Chouraqui : « Chacun influence et révèle l'autre »")
    assert jose["verbatim"]["texte"].startswith("Ce relationnel, il est horizontal, mais il dépend du vertical.")
    assert jose["verbatim"]["ce_que_c_est"] == "Verbatim intégral (FR, AssemblyAI, non retouché)"
    assert "TikTok @josechouraqui — https://www.tiktok.com/@josechouraqui" in jose["createur"]
    tableau = _premier(S, "tableau blanc", 6)[1]
    assert tableau["vertical"][0] == "1. Ancêtres" and tableau["vertical"][-1] == "13. Autre" and len(tableau["vertical"]) == 13
    apache = _premier(S, "Apache", 6)[1]
    assert apache["cle"].startswith("Source B — @knowledge.for.you50 : One Breath Change Apache Runners")
    assert apache["verbatim"]["texte"].endswith("Your brainstem watches CO2—") and "Part 2" in apache["note"]
    assert apache["attribution_de_la_serie_en"]["etiquette"] == "⚡ DEC débloquée — attribution de la série vidéo EN"
    assert "DEC FERMÉE (Patrick 06.08)" in apache["attribution_de_la_serie_en"]["texte"]
    lecture = _premier(S, "canal des VIFA", 6)[1]
    assert len(lecture["correspondances"]) == 5 and lecture["correspondances"][0]["VLBH"].startswith("Canaux Lmasc")
    assert lecture["correspondances"][0]["José (neuro-training)"] == "Le vertical (ancêtres → transfert)"
    assert lecture["presences_dans_le_vertical"].startswith("Dans le vertical ne circulent pas seulement")
    coeurs = _premier(S, "porte et verrou", 6)[1]
    assert coeurs["cle"] == "Les deux cœurs apaches — la porte et le verrou" and len(coeurs["echos"]) == 2
    assert coeurs["garde_fou"].startswith("La bouche ne fait PAS partie des 5 portes canoniques.")
    points = _premier(S, "points à mesurer", 6)[1]
    assert len(points["points"]) == 6 and points["points"][0].startswith("1. La respiration bouche ouverte")
    assert points["avertissement"] == "Rien de ce qui suit n’est affirmé — chaque point attend sa mesure radiesthésique."


def test_la_gematrie_des_cartes_d_audit():
    """10.12.2026 — DiGiSha demandait « la règle qui fait passer d'un total (52, 91, 143) à son nombre de combinaisons
    possibles » ; Patrick : « la réponse est dans les cartes audit des app qui permettent d'afficher le nombre cible et qui
    calculent le nombre de combinaisons possible pour créer ce nombre ». La fonction de l'app est compilée telle quelle."""
    S = "gematrie_cartes_audit"
    assert S in sv.outil(2)["input_schema"]["properties"]["savoir"]["enum"] and S not in sv.outil(1)["input_schema"]["properties"]["savoir"]["enum"]
    _, regle = _premier(S, "règle combinaisons nombre visé", 2)
    assert "lettres DISTINCTES" in regle["regle"] and "au plus 6 lettres" in regle["regle"] and "400" in regle["regle"]
    assert regle["les_mots_de_patrick_08_08"].startswith("« taper le nombre à atteindre")
    assert "radiesthésiquement" in regle["nombre_necessaire"]
    # les nombres de Patrick (30.11 : z95 phénicien 53 → 65, z97 araméen 65 → 86) et celui du code (342 → 139)
    def total(requete, n):
        # la table du total parmi les résultats (l'entrée « Exemples » de l'alphabet peut passer devant : elle dit aussi le compte)
        rendus = json.loads(sv.chercher(S, requete, 2))["resultats"]
        return next(x for r in rendus if "comptes" in r["entree"]
                    for x in r["entree"]["comptes"].split(" · ") if x.startswith(f"total {n} :"))
    assert total("53 phénicien", 53) == "total 53 : 65 combinaisons"
    assert total("65 araméen combinaisons", 65) == "total 65 : 86 combinaisons"
    assert total("342 hébreu", 342) == "total 342 : 139 combinaisons"
    assert total("714 grec", 714) == "total 714 : 144 combinaisons"
    grec = _premier(S, "valeur des lettres grec", 2)[1]
    assert grec["libere_au_niveau"] == "Famille d'Âmes · 25" and len(grec["lettres"]) == 24


def test_la_teinte_de_couleur_de_l_ame_donne_l_azimut():
    """11.12.2026, Patrick : « savoir DiGisha, dans audit - les teintes de Couleur de l'Âme - le HSV d'une teinte de couleur
    de l'Âme donne le Hue donc l'Azimute. » Les fonctions du socle (azimut, quadrant, lectures, grille, lecture d'un HEX) sont
    compilées telles quelles ; les textes de la feuille sont ceux qu'elle affiche."""
    S = "teinte_couleur_ame"
    assert S in sv.outil(2)["input_schema"]["properties"]["savoir"]["enum"] and S not in sv.outil(1)["input_schema"]["properties"]["savoir"]["enum"]
    _, regle = _premier(S, "Hue azimut", 2)
    assert regle["les_mots_de_patrick_11_12"] == ("« savoir DiGisha, dans audit - les teintes de Couleur de l'Âme - le HSV d'une "
                                                  "teinte de couleur de l'Âme donne le Hue donc l'Azimute. »")
    assert "La Hue se lit comme un azimut" in regle["regle"] and "0° au Nord" in regle["regle"] and "270° en IV" in regle["regle"]
    # la clé par défaut d'une carte d'audit est la clé que Patrick écrit le 13.08
    assert "« Azimut 265° · Quadrant III » · « 45 % · parasitée » · « 94 % · claire »" in regle["exemple"]
    assert "« la clé s'écrit Hue Azimut 265° Quadrant III Saturation 45% V 94% »" in regle["exemple"]
    assert "#660033 → HSV 330, 100 %, 40 % → « Azimut 330° · Quadrant IV »" in regle["depuis_un_hex"]
    # 12.12.2026 (socle 659e685, v0.2.33) : la fiche d'une tuile prend son HSV exact ; le HEX relu n'est plus qu'un repli
    assert regle["depuis_une_tuile"].startswith("« Prendre cette teinte comme clé », sur la fiche d'une tuile de la grille, prend "
                                                "le HSV exact de la tuile")
    assert "(socle v0.2.33, 12.12.2026)" in regle["depuis_une_tuile"] and "« Azimut 0° · Quadrant I »" in regle["depuis_une_tuile"]
    exemples = _premier(S, "exemples tuile grise", 2)[1]
    assert exemples["exemples"][-1] == ("Tuile grise #808080 de la Monade de la Hue 265 (HSV 265, 0 %, 50 %) : prise comme clé avec "
                                        "son HSV exact → « Azimut 265° · Quadrant III » ; relue depuis son seul HEX → HSV 0, 0 %, "
                                        "50 % → « Azimut 0° · Quadrant I »")
    lectures = _premier(S, "pureté taux de lumière", 2)[1]
    assert lectures["lignes"] == ["Teinte — l'azimut, qui donne le quadrant", "Saturation — la pureté de la couleur",
                                  "Valeur — le taux de lumière"]
    assert lectures["les_mots_de_patrick_14_08"].startswith("« oui saturation = pureté de la couleur et valeur = taux de lumière")
    assert "Saturation à 85 % ou plus : « pure »" in lectures["seuils"]
    # chaque Hue d'une direction de la Rose est son azimut ; une borne appartient au quadrant qui commence
    q4 = _premier(S, "quadrant IV", 2)[1]
    assert q4["cle"] == "Quadrant IV — Hue de 270 à 360 : azimut de 270° à 360° (O→N)"
    assert q4["directions_de_la_rose"][0].startswith("Hue 270 → azimut 270° → O ") and "→ NNO " in q4["directions_de_la_rose"][-1]
    assert "azimut 0°, le Nord, quadrant I" in q4["borne"]
    grille = _premier(S, "Monade 625", 2)[1]
    assert "les 25 tuiles de la Sur-Âme et les 625 de la Monade portent toutes la Hue 265" in grille["calcul"]
    assert "chacune donne « Azimut 265° · Quadrant III » (625 sur 625)" in grille["calcul"]
    assert grille["les_mots_de_patrick_07_11"].startswith("« devrait en fait s'appeler Teinte de Couleur de l'Âme 1")
    # 13.12.2026 (socle 1954a41, QC Patrick sur iPhone) : plus de titre « Teinte de la Sur-Âme · 25 » ; les trois plans dans ses mots
    assert grille["cle"].startswith("Les trois plans — L'Âme (5) : 1 Teinte · La Sur-Âme (5 puissance 2 = 25) : 25 dégradés · ")
    assert "La Monade (5 puissance 4 = 625) : 625 dégradés" in grille["ecran"]
    assert grille["ecran"][-1].startswith("Presser longuement sur une teinte de couleur ajoute cette couleur à la couleur de l'Âme")
    assert grille["les_mots_de_patrick_13_12"].startswith("« l'Âme (5) : 1 Teinte , La Sur-Âme (5 puissance 2 = 25) 25 dégradés")
    assert not any("Teinte de la Sur-Âme · 25" in e for e in grille["ecran"])
    azimut = _premier(S, "qu'est-ce qu'un azimut", 2)[1]
    assert azimut["genre"] == "texte de l'app" and azimut["ou"] == "à côté du curseur Hue"
    assert azimut["texte"][0] == "Une DIRECTION sur la Rose des Vents, mesurée sur le plan transverse (Hara) — de 0° à 360°."


def test_la_rose_porte_la_resultante_calculee_par_vifa():
    """11.12.2026, Patrick : « si je choisis deux azimute (disons 45°et 315°) , j'attribue deux intensité, (disons 25 à 45°  et
    40 à 315°) - je peux alors calculer la résultante […] », puis « c'est l'application VIFA qui calcule cette résultante ».
    Le code de l'écran de la Rose de VIFA tourne tel quel ; ce qu'il afficherait est relu."""
    S = "rose_des_vents"
    v = sv.SAVOIRS[S]["versions"][1]
    assert v["stade"] == 2 and v["source"].endswith("Data/rose-des-vents-v0.5.2.html") and v["app"].startswith("SVLBH Priv 4 VIFA")
    _, regle = _premier(S, "résultante vectorielle", 2)
    assert regle["cle"].startswith("Résultante vectorielle de la Rose des Vents — des azimuts")
    assert "EX-B28 Oejeongcheon , sur la résultante cectorielle calculée" in regle["les_mots_de_patrick_11_12"][0]
    assert regle["les_mots_de_patrick_11_12"][1] == "« c'est l'application VIFA qui calcule cette résultante »"
    assert any("« ↯ Élimination » quand l'écart dépasse 100°" in c for c in regle["calcul"])
    assert any("x = Σ intensité × sin(azimut), y = Σ intensité × cos(azimut)" in c for c in regle["calcul"])
    # l'exemple de Patrick, tel que VIFA l'affiche
    _, ex = _premier(S, "45° 315° 25 40", 2)
    assert ex["cle"] == "Résultante — l'exemple de Patrick : 45° à 25 et 315° à 40"
    assert ex["etapes"] == ["Étape 1 · 90° · ⊕ Composition — A1 25 ⊕ A2 40 → 47 @ 347.0°"]
    assert ex["ecran"] == ["« 347.0° »", "intensité « 47 »", "« ≈ NNO 337.5° · Transverse »"]
    assert ex["points_porteurs_de_cette_direction"] == ["EX-B6 Youi", "EX-B7 Yoan", "EX-B28 Oejeongcheon"]
    assert ex["direction_la_plus_proche"].startswith("NNO 337.5° · Transverse — Endométriose")
    assert ex["les_points_dans_les_mots_de_patrick"].endswith("porteurs coréens dans ces cas EX-B28 Oejeongcheon »")
    # trois monades : une élimination, puis R1 ; deux égales et opposées s'annulent
    et = _premier(S, "élimination successive étape", 2)[1]
    assert et["exemple_a_trois_monades"]["etapes"][1] == "Étape 2 · 142° · ↯ Élimination — A2 40 ⊕ R1 18 → 28 @ 337.8°"
    assert et["deux_monades_egales_et_opposees"]["ecran"] == "aucun panneau de résultante : elles s'annulent"
    nuit = _premier(S, "vaisseaux extraordinaires", 2)[1]
    assert len(nuit["vaisseaux"]) == 8 and "Chg — Chong Mai 衝脈" in nuit["vaisseaux"] and "YaQ — Yang Qiao Mai 陽蹻脈" in nuit["vaisseaux"]
    assert nuit["les_mots_de_patrick_11_12"] == ("« je peux ajouter les méridiens de nuit - vaisseaux axtraordinaires par "
                                                 "radiesthésie »")
    pts = _premier(S, "points porteurs Oejeongcheon", 2)[1]
    assert pts["par_point"]["EX-B28 Oejeongcheon"].startswith("NNE 22.5°, NE 45°") and "NO 315°" in pts["par_point"]["EX-B28 Oejeongcheon"]
    prend = _premier(S, "monade sans intensité", 2)[1]
    assert "« Rien à calculer : trace au moins une monade active. »" in prend["avis_de_l_ecran"]
    assert prend["les_mots_de_patrick_04_11"] == "« calculer la résultante ne fonctionne pas pourquoi ? »"
    # une direction reste la première pour sa clé, et la Rose reste fermée en ST1
    assert _premier(S, "NNO", 2)[1]["cle"] == "NNO" and S not in sv.outil(1)["input_schema"]["properties"]["savoir"]["enum"]


def test_un_resultat_borne_reste_un_json_lisible():
    """10.12.2026 — avec des clés longues, trente clés « à redemander » dépassaient la borne et le texte était coupé au milieu
    d'une chaîne. La liste se raccourcit jusqu'à tenir."""
    for savoir, requete in (("gematrie_cartes_audit", "combinaisons 91 hébreu"), ("gematrie_cartes_audit", "combinaisons"),
                            ("srotas", "srotas"), ("hdom_phantom", "chakra symptomes signes")):
        t = sv.chercher(savoir, requete, 9)
        assert len(t) <= sv.MAX_CAR_RESULTAT and json.loads(t)["resultats"]


def test_la_cle_entiere_demandee_passe_devant():
    """12.12.2026 (carte b20c087a) : le lexique se cherche par le nom de ses termes ; « a i a » n'a aucun mot de deux lettres,
    « Malachim Kaph (כ) » perdait contre l'entrée de la série entière."""
    sv.VIVANTS["essai"] = {"titre": "Essai", "description": "", "versions": [{"nom": "v", "stade": 1, "app": "t", "entrees": [
        {"cle": "a i a", "explication": "les voyelles"},
        {"cle": "lettres Malachim", "explication": "Malachim Kaph (כ), Malachim Kaph, Malachim Kaph : la série entière"},
        {"cle": "Malachim Kaph (כ)", "explication": "la lettre"}]}]}
    assert json.loads(sv.chercher("essai", "a i a", 1))["resultats"][0]["entree"]["cle"] == "a i a"
    assert json.loads(sv.chercher("essai", "Malachim Kaph (כ)", 1))["resultats"][0]["entree"]["cle"] == "Malachim Kaph (כ)"


def test_le_savoir_tecar_de_la_cle_electro_mac():
    """13.12.2026, Patrick (fenêtre digisha) : « j'aimerais ajouter le savoir Tecar à DiGiSha ». La fenêtre TECAR de la Clé
    électro Mac (Outils), lue dans son code : ses quatre zones, ses bornes, ses ligaments, ses vertèbres, ses muscles. La Clé
    électro s'ouvre à partir de ST4 : le savoir aussi."""
    S = "tecar_post_partum"
    assert S in sv.outil(4)["input_schema"]["properties"]["savoir"]["enum"]
    assert S not in sv.outil(3)["input_schema"]["properties"]["savoir"]["enum"]
    assert "erreur" in json.loads(sv.chercher(S, "Hi-EMS", 3))
    fenetre, abdomen = sv.SAVOIRS[S]["versions"]
    assert fenetre["stade"] == abdomen["stade"] == 4
    assert fenetre["source"] == "svlbh-cleelectro-ios/CleElectroApp/Tecar/TecarVue.swift"
    assert abdomen["source"] == "svlbh-cleelectro-ios/CleElectroApp/Tecar/AbdomenBobines.swift"
    usage = _premier(S, "comment lire", 4)[1]
    assert "« Douleurs pelviennes chroniques et endomètre », « Induction du champ conducteur », « Abdomen 3D · bobines », « Cible »" \
        in usage["texte"]
    assert usage["ce_que_l_ecran_ne_fait_pas"].startswith("L'écran ne pilote aucun appareil et n'écrit rien en base")
    rf = _premier(S, "Douleurs pelviennes chroniques et endomètre", 4)[1]
    assert rf["radiofrequences"]["plage"] == "de 450 kHz à 1,5 MHz, par pas de 10 kHz"
    assert rf["moyennes_frequences"]["texte"] == "Permettent de générer une haute fréquence qui se transforme en chaleur (diathermie)."
    ind = _premier(S, "Induction du champ conducteur", 4)[1]
    assert ind["courant"]["plage"] == "de 2,5 kHz à 7,5 kHz, par pas de 0,1 kHz" and len(ind["paragraphes"]) == 4
    assert "loi de Faraday" in ind["paragraphes"][1]
    assert ind["paragraphes"][3].startswith("Conséquences structurelles : cette activation intense et répétée")
    cible = _premier(S, "lésions profondes", 4)[1]
    assert cible["couches_de_la_surface_vers_la_profondeur"] == ["Zone épithéliale", "Ligaments", "Tendons", "Os"]
    assert cible["planche"]["source"].startswith("Articulation sacro-iliaque. Vleeming A, Stoeckart R.")
    ovaire = _premier(S, "suspenseur de l'ovaire", 4)[1]
    assert ovaire["genre"] == "texte d'un ligament" and len(ovaire["paragraphes"]) == 3
    assert ovaire["paragraphes"][2].startswith("Suspension vasculaire : en gainant les vaisseaux ovariens")
    ligaments = next(e for e in fenetre["entrees"] if e["genre"] == "couche « Ligaments » de la cible")
    assert ligaments["ligaments"][0] == "Sacro-iliaque gauche · court" and len(ligaments["ligaments"]) == 6
    os_ = next(e for e in fenetre["entrees"] if e["genre"] == "couche « Os » de la cible")
    assert os_["Sacrum"] == ["S2 · 2e vertèbre sacrée", "S3 · 3e vertèbre sacrée", "S4 · 4e vertèbre sacrée"]
    assert os_["Coccyx · vertèbres soudées"][-1] == "Co5 · 5e vertèbre coccygienne sacrée"
    muscles = _premier(S, "bobine", 4)[1]
    assert muscles["zone"] == "Abdomen 3D · bobines" and "25 muscles" in muscles["cle"]
    plancher = next(c for c in muscles["muscles_par_couche"] if c["couche"] == "Plancher pelvien")
    assert "Pubo-coccygien (releveur de l'anus) (gauche et droit)" in plancher["muscles"]
    assert plancher["muscles"][-1] == "Sphincter externe de l'anus"
    assert muscles["le_modele"].startswith("Le modèle est un corps masculin (BodyParts3D)")
    assert "CC BY-SA 4.0" in muscles["credits"]


def test_le_savoir_enepar_de_digisha():
    """14.12.2026, Patrick (fenêtre digisha) : « ajouter le savoir Enepar à DiGiSha que nous allons affiner ». Le bouton
    « EnePar » sous la saisie de DiGiSha (Clé électro, dès ST4 comme l'app) : la feuille, la ligne ⟦EnePar : …⟧, son
    exemple, et les codes du soin enregistré que DiGiSha poursuit."""
    S = "enepar"
    assert S in sv.outil(4)["input_schema"]["properties"]["savoir"]["enum"]
    assert S not in sv.outil(3)["input_schema"]["properties"]["savoir"]["enum"]
    assert "erreur" in json.loads(sv.chercher(S, "EnePar", 3))
    (v,) = sv.SAVOIRS[S]["versions"]
    assert v["stade"] == 4 and v["source"] == "svlbh-socle/Sources/SVLBHSocle/UI/DiGiSha/SVLBHDiGiShaEnePar.swift"
    assert "⟦EnePar : …⟧" in sv.SAVOIRS[S]["description"]
    usage = _premier(S, "EnePar ce que c'est", 4)[1]
    assert usage["genre"] == "usage" and len(usage["mots_de_patrick"]) == 2
    assert "un bouton EnePar qui me donne la liste des énergies parasitaires" in usage["mots_de_patrick"][0]
    assert "le niveau de grabularité est largement inférieur à ce que j'ai coché" in usage["mots_de_patrick"][1]
    feuille = next(e for e in v["entrees"] if e["genre"] == "la liste")
    assert feuille["cle"] == "EnePar — la feuille « EnePar — énergies parasitaires »"
    assert feuille["lit"] == "mes soins « Épuisement » enregistrés, venus de cle_electro et priv1_de_ch, de tous mes comptes, les 100 plus récents"
    assert feuille["un_soin"][0] == "le jour et l'heure de Zurich : « lundi 14 décembre à 01h14 » (« soin sans date » sinon)"
    geste = next(e for e in v["entrees"] if e["genre"] == "geste")
    assert "« Tu poursuis : « Épuisement — Sarcasm Energy » du 14.12 »" in geste["texte"]
    marque = next(e for e in v["entrees"] if e["genre"] == "la marque")
    assert marque["forme"][2].endswith("Gu, Phases, Victime, Abuseur, Méridiens, Porte temporaire, Porte permanente, "
                                       "Statut (Statuts quand il y en a plusieurs)")
    assert "« G7 validée — Victime : Calme · Porte temporaire : n° 99 »" in marque["nommes_par"]
    ex = next(e for e in v["entrees"] if e["genre"] == "exemple")["ligne"]
    # 15.12.2026 (carte 3113f4bd, socle 0.2.55) : la ligne porte le RANG de Sarcasm (16), plus sa clé enregistrée (14)
    assert ex.startswith("⟦EnePar : Sarcasm Energy — temporaire n° 16 (Énergie de sarcasme reçue, D1-D6) · soin « Épuisement » "
                         "du lundi 14 décembre à 01h14, 3 générations validées sur 5\nG1 validée — Gu : Black Magick")
    assert ex.endswith("\n110 Hz · Duo : féminin 114.45 Hz, masculin 130 Hz, battement 15.55 Hz⟧") and len(ex.split("\n")) == 9
    codes = next(e for e in v["entrees"] if e["genre"] == "lecture du soin poursuivi")
    assert codes["phases"] == ["0 = Survie", "1 = Pouvoir", "2 = Expression", "3 = Déconnexion"]
    assert codes["statuts"] == ["O = Origine", "A = Accumulation", "R = Réduction", "T = Transmission"]
    assert codes["roue_des_besoins"][:2] == ["s = Sécurité / Paix", "a = Autonomie"]
    assert "3. Porte de la Nuque (GV16)" in codes["portes_temporaires"]
    assert codes["portes_permanentes"][:2] == ["1. Porte du Sacrum (GV4)", "2. Porte du Sommet (GV20)"]
    assert "obsid = Obsidienne noire" in codes["ids_des_pierres"] and len(codes["ids_des_pierres"]) == 8
    # une recherche sur la marque elle-même trouve le savoir
    assert json.loads(sv.chercher(S, "⟦EnePar", 4)).get("resultats")


def test_le_savoir_de_l_ecran_liberation_pn():
    """Carte 9f3f3fc5. Patrick, 14.12.2026 : « pour le programme négatif niveau 2 - je peux avoir soit un programme
    négatifs 02 avec liste déroulante comme ici soi un dodécaèdre soit un icosaèdre ». L'écran de l'onglet Libération PN,
    lu dans le code de svlbh-demandes : trois niveaux, la forme du niveau 2, la phrase du fond — dès ST2, comme les 120 PN."""
    S = "liberation_pn"
    assert S in sv.outil(2)["input_schema"]["properties"]["savoir"]["enum"]
    assert S not in sv.outil(1)["input_schema"]["properties"]["savoir"]["enum"]
    (v,) = sv.SAVOIRS[S]["versions"]
    assert v["stade"] == 2 and v["source"] == "svlbh-demandes/Sources/SVLBHPriv1/Views/LiberationNPDeChView.swift"
    n2 = json.loads(sv.chercher(S, "niveau 2 dodécaèdre icosaèdre", 2))["resultats"][0]["entree"]
    assert n2["formes"] == ["0 = Programme négatif", "1 = Dodécaèdre", "2 = Icosaèdre"]
    assert "soi un dodécaèdre soit un icosaèdre" in n2["demande_de_patrick"]
    assert "reste gardé quand la forme change" in n2["texte"] and "sel_programme_negatif_n2_forme" in n2["texte"]
    niveaux = next(e for e in v["entrees"] if e["cle"] == "Libération PN — les trois niveaux")["niveaux"]
    assert [x.split(" :")[0] for x in niveaux] == ["Niveau 1", "Niveau 2", "Niveau 3"]
    fond = next(e for e in v["entrees"] if e["cle"] == "Libération PN — la phrase du fond")
    assert fond["remarque"] == "La libération s'opère toujours d'abord par le fond"
    retire = next(e for e in v["entrees"] if e["cle"].startswith("Libération PN — ce qui a été retiré"))
    assert retire["retire"][0] == "le menu « FCD » (« ce menu qui n'apporte rien »)"
    # le savoir des 120 PN ne dit plus que le menu FCD est à côté dans l'onglet : il renvoie à l'écran
    usage = json.loads(sv.chercher("programmes_negatifs", "Libération PN comment lire", 2))["resultats"][0]["entree"]
    assert "« liberation_pn »" in usage["texte"] and "se choisit avec le menu « FCD »" not in usage["texte"]


def test_le_savoir_sp4_gongsun_et_les_huit_points_confluents():
    """Patrick, 14.12.2026 : « Est ce que SP4 Gosum est dans DiGiSha comme savoir? », puis « sur
    cockpit.svlbh.com/dettes-akakarm-articles SP4 Gongsun et les 8 confluents ». L'article du cockpit, ST6 comme Benshen."""
    S = "sp4_gongsun"
    assert S in sv.outil(6)["input_schema"]["properties"]["savoir"]["enum"]
    assert S not in sv.outil(5)["input_schema"]["properties"]["savoir"]["enum"]
    (v,) = sv.SAVOIRS[S]["versions"]
    assert v["stade"] == 6 and v["source"].endswith("contenus/dettes-akakarm-docs/sp4-gongsun-et-les-huit-points-confluents.html")
    huit = [e for e in v["entrees"] if e["genre"] == "point confluent (les huit)"]
    assert [e["cle"].split(" ")[0] for e in huit] == ["SP4", "PC6", "SI3", "BL62", "TE5", "GB41", "LU7", "KI6"]
    assert huit[0]["ouvre"] == "Chong Mai 衝脈" and huit[0]["couple"] == "SP4 ↔ PC6"
    ki6 = json.loads(sv.chercher(S, "KI6", 6))["resultats"][0]["entree"]
    assert ki6["ouvre"] == "Yin Qiao Mai 陰蹻脈" and ki6["couple"] == "LU7 ↔ KI6"
    # l'orthographe tapée par Patrick trouve quand même l'article, par le numéro du point
    assert json.loads(sv.chercher(S, "SP4 Gosum", 6))["resultats"][0]["entree"]["genre"] == "article du cockpit"
    syndromes = _premier(S, "Ben Tun Qi rébellion du Qi", 6)[1]
    assert any("« mer des sangs »" in x for x in syndromes["contenu"])


def test_la_palette_suit_le_rangement_des_articles_du_cockpit():
    # 14.12.2026 : le cockpit a rangé ses articles AkaKarm dans contenus/ (13042f3) ; le savoir suit, à ST2 comme avant
    (v,) = sv.SAVOIRS["palette_de_lumiere"]["versions"]
    assert v["stade"] == 2 and v["source"].endswith("contenus/dettes-akakarm-docs/palette-de-lumiere-presentation.html")


def test_le_livre_t5_le_sang_ou_la_monade():
    """Patrick, 14.12.2026 : « je veux ajouter à diGiSha  Partie I chapitre 3 du tome 5 : le sang et / ou la Monade sur
    priv.svlbh.com/livres/t5/le-sang-ou-la-monade ». Le chapitre tel que priv le publie, au stade de la garde du site (ST1)."""
    S = "livre_t5"
    assert S in sv.outil(1)["input_schema"]["properties"]["savoir"]["enum"]
    (v,) = sv.SAVOIRS[S]["versions"]
    assert v["stade"] == 1 and v["source"] == "svlbh-priv-web/src/lib/livres/tomes.ts"
    chapitre = v["entrees"][0]
    assert chapitre["cle"] == "T5 · Partie I · Chapitre 3 — Le sang ou la monade : le test de chapitre"
    assert chapitre["ou"] == "priv.svlbh.com/livres/t5/le-sang-ou-la-monade" and len(chapitre["sections"]) == 5
    test = _premier(S, "le test explicable par le sang", 1)[1]
    assert "« Ce cas serait-il explicable par le sang ? »" in test["contenu"]
    signes = _premier(S, "trois signes cohorte incarnations", 1)[1]
    assert [x[:2] for x in signes["contenu"] if x[:1].isdigit()] == ["1.", "2.", "3."]
    cordes = _premier(S, "corde horizontale", 1)[1]
    assert any("Corde verticale (ma lignée), diagonale (oncles et tantes)" in x for x in cordes["contenu"])
