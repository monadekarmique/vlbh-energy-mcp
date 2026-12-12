"""Les séances réelles du décodeur des srotas, savoir vivant de DiGiSha (digisha, 12.12.2026, carte 68375d8e)."""
import asyncio
import json

from routers import digisha_savoirs as sv
from routers import digisha_srotas as s

# Deux séances comme digisha_srotas_seances les rend (pose 2026-12-12c, jouée à blanc le 12.12 à 17h11).
SEANCES = [
    {"seance_id": "a", "jour": "2026-12-12", "terminee": True, "ordre": [31, 18, 32], "gus": {"31": ["Spell"], "18": []},
     "solution": [18], "verts": ["31|Spell"]},
    {"seance_id": "b", "jour": "2026-12-11", "terminee": False, "ordre": [32, 5], "gus": {"32": ["Spell", "Stain"]},
     "solution": [], "verts": []},
    {"seance_id": "c", "jour": "2026-12-10", "terminee": False, "ordre": [], "gus": {}, "solution": [], "verts": []},
]


def test_la_nomenclature_du_02_12_groupe_les_numeros_par_srotas_dans_l_ordre():
    t = s._table_des_numeros()
    assert len(t) == 149 and t[31]["srotas"] == "04 Rasa" and t[18]["srotas"] == "02 Ambu"
    assert s.nomenclature([31, 18, 32], t) == ["04 Rasa ⟵ 31 · 32", "02 Ambu ⟵ 18"]


def test_le_savoir_des_seances_dit_ce_qui_revient_ensemble():
    savoir = s.savoir_des_seances(SEANCES)
    v = savoir["versions"][0]
    assert v["stade"] == 3 and savoir["titre"] == "Séances réelles du décodeur des srotas"
    e = {x["cle"]: x for x in v["entrees"]}
    rasa = e["04 Rasa"]
    assert rasa["seances"] == 2 and rasa["numeros_qui_bloquent"] == {"32 Faith": 2, "31 Immunity": 1}
    assert rasa["gu_poses"] == {"Spell": 2, "Stain": 1} and rasa["touche_avec"] == {"02 Ambu": 1, "01 Prāna": 1}
    seance = e["séance du 2026-12-12 · 1"]
    assert seance["ce_qui_bloque"] == ["04 Rasa ⟵ 31 · 32", "02 Ambu ⟵ 18"]
    assert seance["gu"] == {"31 Immunity": ["Spell"]} and seance["solution"] == ["18 GI mucous membrane"]
    assert not any(k.startswith("séance du 2026-12-10") for k in e)          # une séance sans rien qui bloque ne compte pas
    assert "autrice" not in json.dumps(savoir, ensure_ascii=False)


def test_seances_srotas_publie_le_savoir_vivant_au_stade_du_decodeur():
    s._cache["t"] = 0.0

    async def rpc(nom, corps):
        return SEANCES if nom == "digisha_srotas_seances" else None
    asyncio.run(s.seances_srotas(rpc, ttl=0))
    assert "Spell" in sv.chercher("srotas_cas", "Rasa", 3)
    assert "fermé" in sv.chercher("srotas_cas", "Rasa", 2)

    async def panne(nom, corps):
        return None
    asyncio.run(s.seances_srotas(panne, ttl=0))
    assert "srotas_cas" in sv.VIVANTS                                        # panne : le dernier savoir reste

    async def aucune(nom, corps):
        return []
    asyncio.run(s.seances_srotas(aucune, ttl=0))
    assert "srotas_cas" not in sv.VIVANTS                                    # plus aucune séance : plus de savoir
