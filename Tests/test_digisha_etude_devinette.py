"""La devinette du jour 5 de l'étude « clé personnalisée contre clé tirée au hasard » (digisha, 16.12.2026, carte eac6b984).

Protocole v3, point 6 : « Jour 5 — elle note … et répond : « la clé tapée pour toi ou une clé au hasard ? ». La mentor répond
à la même question. » Pose 2026-12-13d : aucune écriture aux comptes, le service écrit. Le jour 0 est `debut` (etude_cle.py
transmettre) : la devinette s'ouvre à debut + nb_jours, heure de Zurich."""
import asyncio
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException

from routers import digisha as d

MENTEE = "aaaaaaaa-1111-4111-8111-111111111111"
MENTOR = "bbbbbbbb-2222-4222-8222-222222222222"
AUTRE = "cccccccc-3333-4333-8333-333333333333"
PERIODE = "dddddddd-4444-4444-8444-444444444444"


def _jour(decalage: int) -> str:
    return (datetime.now(ZoneInfo("Europe/Zurich")).date() + timedelta(days=decalage)).isoformat()


@pytest.fixture
def banc(monkeypatch):
    b = type("Banc", (), {})()
    b.ident = {"svlbh_id": MENTEE, "stx": "ST2"}
    b.periode = {"id": PERIODE, "debut": _jour(-5), "nb_jours": 5, "devinette_mentee": None, "devinette_mentor": None,
                 "etude_cle_participation": {"mentor_svlbh_id": MENTOR, "mentee_svlbh_id": MENTEE}}
    b.lus, b.ecrits, b.retour = [], [], None

    async def ident(*a, **k):
        return b.ident

    async def lire(chemin, timeout=10):
        b.lus.append(chemin)
        return [dict(b.periode)] if f"id=eq.{PERIODE}" in chemin else []

    async def modifier(chemin, champs, timeout=10):
        b.ecrits.append((chemin, champs))
        return b.retour if b.retour is not None else [dict(b.periode, **champs)]
    monkeypatch.setattr(d, "gate_subscription", ident)
    monkeypatch.setattr(d, "_lire_service", lire)
    monkeypatch.setattr(d, "_modifier_service", modifier)
    return b


def _deviner(devinette, periode=PERIODE):
    return asyncio.run(d.etude_cle_devinette(d.DevinetteRequest(periode_id=periode, devinette=devinette), "Bearer t"))


def _refus(code, motif, devinette="pour_moi", periode=PERIODE):
    with pytest.raises(HTTPException) as e:
        _deviner(devinette, periode)
    assert e.value.status_code == code and motif in e.value.detail, e.value.detail


def test_la_mentee_repond_au_jour_5_une_fois(banc):
    assert _deviner("pour_moi") == {"periode_id": PERIODE, "role": "mentee", "devinette": "pour_moi"}
    (chemin, champs), = banc.ecrits
    assert chemin == f"etude_cle_periode?id=eq.{PERIODE}&devinette_mentee=is.null" and champs == {"devinette_mentee": "pour_moi"}
    assert "etude_cle_participation(mentor_svlbh_id,mentee_svlbh_id)" in banc.lus[0]


def test_la_mentor_repond_avec_ses_mots(banc):
    banc.ident = {"svlbh_id": MENTOR.upper(), "stx": "ST4"}
    assert _deviner("pour_elle")["role"] == "mentor"
    assert banc.ecrits[0][1] == {"devinette_mentor": "pour_elle"}


def test_chaque_role_a_ses_reponses(banc):
    _refus(422, "pour_moi | hasard | ne_sait_pas", devinette="pour_elle")
    banc.ident = {"svlbh_id": MENTOR}
    _refus(422, "pour_elle | hasard | ne_sait_pas", devinette="pour_moi")
    assert banc.ecrits == []


def test_trop_tot_avant_le_jour_5_et_ouvert_ce_jour_la(banc):
    banc.periode["debut"] = _jour(-4)
    demain = (datetime.now(ZoneInfo("Europe/Zurich")).date() + timedelta(days=1)).strftime("%d.%m.%Y")
    _refus(422, f"trop tôt : la devinette s'ouvre le {demain}")
    banc.periode["debut"], banc.periode["nb_jours"] = _jour(-7), 7
    assert _deviner("hasard")["devinette"] == "hasard"


def test_pas_avant_la_transmission(banc):
    banc.periode["debut"] = None
    _refus(422, "pas encore transmise")


def test_une_seule_fois(banc):
    banc.periode["devinette_mentee"] = "hasard"
    _refus(409, "déjà répondu")
    banc.periode["devinette_mentee"] = None
    banc.retour = []                                     # une autre écriture est passée entre la lecture et celle-ci
    _refus(409, "déjà répondu")


def test_ni_une_autre_personne_ni_une_periode_inconnue(banc):
    banc.ident = {"svlbh_id": AUTRE}
    _refus(404, "période inconnue")
    banc.ident = {"svlbh_id": MENTEE}
    _refus(404, "période inconnue", periode="eeeeeeee-5555-4555-8555-555555555555")
    assert banc.ecrits == []


def test_ni_en_voir_comme_ni_sans_connexion(banc):
    banc.ident = {"svlbh_id": MENTEE, "voir_comme": {"cible": MENTEE}}
    _refus(403, "voir comme")
    banc.ident = None
    _refus(401, "connexion requise")
    assert banc.ecrits == []
