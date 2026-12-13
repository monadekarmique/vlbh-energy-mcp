"""Vidéos de la Vidéothèque dans les réponses de DiGiSha (13.12.2026, DEC Patrick : au plus 5 vidéos, extraits minutés)."""
import asyncio

from routers import digisha_videos as dv

V1 = {"video_id": "f035e558-6032-4e0c-b8b4-ed19b4b202ed", "titre": None, "nom_origine": "IMG_4423.MOV",
      "resume": "Patrick explique que 85 % de l'énergie ne lui appartient pas ; un sac à dos rempli d'énergie des ancêtres.",
      "duree_s": 23.2, "langue_detectee": "fr", "chemin_video": "f035e558-6032-4e0c-b8b4-ed19b4b202ed.mp4",
      "segments": [{"d": 0.0, "f": 8.7, "t": "85% de l'énergie qui te plonge dans la vie ne t'appartient pas."},
                   {"d": 8.7, "f": 13.1, "t": "c'est comme si tu avais un sac à dos"}]}
V2 = {"video_id": "abee083c-04ad-4429-b347-96538ebe14ae", "titre": "Miroir", "nom_origine": "v12.mp4",
      "resume": "Un exercice devant un miroir.", "duree_s": 189.4, "langue_detectee": "en",
      "chemin_video": "abee083c-04ad-4429-b347-96538ebe14ae.mp4", "segments": [{"d": 9.6, "f": 14.7, "t": "In the mirror"}]}


def lire_factice(gardees=(), trouvees=(V1, V2)):
    appels = []

    async def lire(chemin):
        appels.append(chemin)
        if chemin.startswith("digisha_savoir?"):
            return [{"id": "s1", "digisha_savoir_video": list(gardees)}] if gardees else []
        if "video_id=in." in chemin:
            return [v for v in (V1, V2) if v["video_id"] in chemin]
        return list(trouvees)
    return lire, appels


def test_extraire_retire_les_lignes_et_lit_le_temps():
    texte = ("Voici.\n⟦Vidéo : f035e558 | 0:05-0:12 | manque | le sac à dos⟧\n"
             "⟦Vidéo : abee083c | | excès | miroir⟧")
    reste, choix = dv.extraire(texte)
    assert reste == "Voici."
    assert choix[0] == {"code": "f035e558", "debut_s": 5.0, "fin_s": 12.0, "vibration": "manque", "libelle": "le sac à dos"}
    assert choix[1]["debut_s"] is None and choix[1]["vibration"] == "exces"


def test_extraire_cinq_au_plus_sans_doublon():
    lignes = "\n".join(f"⟦Vidéo : {i:08x}⟧" for i in range(7)) + "\n⟦Vidéo : 00000000⟧"
    _, choix = dv.extraire(lignes)
    assert len(choix) == 5 and len({c["code"] for c in choix}) == 5


def test_temps_illisible_ou_a_l_envers_donne_la_video_entiere():
    _, choix = dv.extraire("⟦Vidéo : f035e558 | 2:00-1:00 | manque | x⟧")
    assert choix[0]["debut_s"] is None and choix[0]["fin_s"] is None


def test_chercher_rend_codes_resumes_et_passages():
    lire, appels = lire_factice()
    r = dv.Recherche(lire)
    texte = asyncio.run(r.chercher("énergie sac à dos"))
    assert "[f035e558]" in texte and "[0:08-0:13]" in texte
    assert set(r.candidates) == {"f035e558", "abee083c"}
    assert any("recherche=fts(french)." in a for a in appels)


def test_les_choix_gardes_passent_en_premier():
    gardee = {"video_id": V2["video_id"], "debut_s": 9.6, "fin_s": 14.7, "vibration": "exces", "libelle": "miroir", "rang": 1}
    lire, _ = lire_factice(gardees=[gardee])
    r = dv.Recherche(lire)
    texte = asyncio.run(r.chercher("énergie"))
    assert texte.index("[abee083c]") < texte.index("[f035e558]")
    assert "DÉJÀ CHOISIE" in texte


def test_pieces_seulement_pour_les_codes_rendus_par_la_recherche():
    lire, _ = lire_factice()
    r = dv.Recherche(lire)
    asyncio.run(r.chercher("énergie"))

    async def signer(seau, chemin, secondes):
        return f"https://x/{seau}/{chemin}?token=t"
    _, choix = dv.extraire("⟦Vidéo : f035e558 | 0:00-0:08 | manque | sac⟧\n⟦Vidéo : deadbeef⟧")
    ps = asyncio.run(dv.pieces(choix, r, signer, "13h00"))
    assert len(ps) == 1
    p = ps[0]
    assert p["genre"] == "video" and p["media_type"] == "video/mp4" and p["seau"] == "videotheque"
    assert p["url"].startswith("https://x/videotheque/") and p["debut_s"] == 0.0 and p["fin_s"] == 8.0


def test_lien_en_panne_pas_de_piece():
    lire, _ = lire_factice()
    r = dv.Recherche(lire)
    asyncio.run(r.chercher("énergie"))

    async def signer(*_):
        return None
    _, choix = dv.extraire("⟦Vidéo : f035e558⟧")
    assert asyncio.run(dv.pieces(choix, r, signer, "13h00")) == []


def test_requete_vide():
    lire, appels = lire_factice()
    assert "Requête vide" in asyncio.run(dv.Recherche(lire).chercher("le la"))
    assert appels == []


def test_la_recherche_en_base_garde_les_accents():
    lire, appels = lire_factice()
    asyncio.run(dv.Recherche(lire).chercher("énergie des ancêtres"))
    import urllib.parse
    fts = [urllib.parse.unquote(a) for a in appels if "recherche=fts" in a][0]
    assert "énergie | ancêtres" in fts
