"""« Voir comme » : DiGiSha répond comme à la personne observée, dans son fil (carte 5142f03a).

DÉCISION DE PATRICK, 05.12.2026 vers 23h33, à la question « DiGiSha en voir comme : a. comme à moi, dans mon fil (comme
aujourd'hui) · b. comme à elle, dans son fil · c. comme à elle, sans rien garder » : « b. ». Le 08.12 à 15h46, à la voix
digisha : « oui » pour la partie serveur.

Ce que la base sait déjà : effective_svlbh_id() = coalesce(coach_view_target(), auth_svlbh_id()), et coach_view_target()
n'ouvre que pour une ST5+ dont l'appel porte l'en-tête `x-svlbh-surface` d'une surface admise (coach_view_surface) et qui a
une session coach_view_session ouverte. Jusqu'ici ce serveur appelait la base SANS cet en-tête : en « voir comme », il
répondait comme à Patrick, dans son fil, et comptait le coût chez lui.

Ici, trois gestes :
  1. l'en-tête de surface que l'app envoie au serveur est gardé le temps de l'appel (ContextVar, comme digisha_non_garde)
     et remis sur chaque appel à la base fait avec le jeton de la personne (`entete()`) ;
  2. `resoudre` demande à la base la personne observée (coach_view_target, avec ce même en-tête) et, si c'en est une
     autre, prend SON profil : son stade, sa profondeur, son svlbh_id — donc ses règles, son fil et son coût ;
  3. la réponse dit à l'écran qui est observée (`voir_comme`), pour qu'il l'écrive.

Tant qu'aucune app n'envoie l'en-tête au serveur, rien ne change : `entete()` est vide et `resoudre` rend l'identité telle
quelle, sans appel. Le dépôt dans son fil dépend aussi de la base : digisha_fil_deposer refuse d'écrire en « voir comme »
depuis le 17.10 (« on regarde, on n'écrit pas ») ; tant que la pose qui le change n'est pas faite, le tour n'est pas gardé
et la réponse le dit (digisha_non_garde).
"""
from __future__ import annotations

import logging
import re
from contextvars import ContextVar
from typing import Awaitable, Callable

log = logging.getLogger("digisha")

ENTETE = "x-svlbh-surface"
_SURFACE = re.compile(r"[a-z0-9][a-z0-9._-]{0,47}")
_surface: ContextVar[str | None] = ContextVar("digisha_surface", default=None)
_cible: ContextVar[str | None] = ContextVar("digisha_voir_comme_cible", default=None)


def poser_surface(valeur: str | None) -> None:
    """Garde l'en-tête de surface de la requête pour le temps de l'appel. Une valeur hors forme est ignorée (la base ne
    l'aurait pas reconnue) : on ne transmet jamais un texte arbitraire dans un en-tête."""
    v = (valeur or "").strip().lower()
    _surface.set(v if _SURFACE.fullmatch(v) else None)
    _cible.set(None)


def cible() -> str | None:
    """Le svlbh_id de la personne observée pendant cet appel, None hors « voir comme »."""
    return _cible.get()


def entete() -> dict:
    """L'en-tête à ajouter aux appels faits avec le jeton de la personne ; vide quand l'app n'en a pas envoyé."""
    v = _surface.get()
    return {ENTETE: v} if v else {}


async def resoudre(ident: dict | None,
                   rpc: Callable[[str, dict], Awaitable[object]],
                   profil: Callable[[str], Awaitable[dict | None]]) -> dict | None:
    """L'identité du tour. Sans en-tête de surface, sans identité ou sans svlbh_id : `ident` tel quel, sans appel.
    Sinon, coach_view_target() lu avec le jeton et l'en-tête de la personne connectée ; une autre personne → son profil,
    et `voir_comme` = {coach, cible}. `profil(svlbh_id)` rend le profil lu (ou None si elle n'en a pas)."""
    if not ident or not ident.get("svlbh_id") or not _surface.get():
        return ident
    cible = await rpc("coach_view_target", {})
    if not isinstance(cible, str) or not cible.strip():
        return ident
    cible = cible.strip().lower()
    coach = str(ident["svlbh_id"]).lower()
    if cible == coach:
        return ident
    p = await profil(cible) or {"svlbh_id": cible, "profondeur": False, "stx": ""}
    _cible.set(cible)
    log.info("digisha — voir comme : le tour est celui de la personne observée (stade %s)", p.get("stx") or "?")
    return {**p, "uid": ident.get("uid"), "svlbh_id": cible, "voir_comme": {"coach": coach, "cible": cible}}
