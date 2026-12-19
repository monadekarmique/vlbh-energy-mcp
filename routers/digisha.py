"""digiSha router — tuteur « Les 26 ponts » + accompagnement DiGiSha.

POST /digisha/chat          → tuteur de formation (proxy Claude).
POST /digisha/accompagnement → présence d'accompagnement.

Le prompt est CENTRALISÉ dans Supabase (table digisha_prompt, ligne active) et
fetché au runtime (cache ~60 s) avec fallback en dur. L'app n'embarque AUCUNE
clé Anthropic ; elle s'authentifie avec X-DigiSha-Token (env DIGISHA_TOKEN).

Routage modèle (DEC Patrick 2026-06-12) :
  ST2 (alias legacy "membre")        → claude-sonnet-4-6
  ST3-ST4 et au-delà ("praticien")   → claude-fable-5
"""
from __future__ import annotations

import asyncio
import math
import urllib.parse
import base64
import hashlib
import json
import logging
import os
import re
import time
import uuid
from zoneinfo import ZoneInfo
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

import httpx
from fastapi import APIRouter, Header, HTTPException, Request, status
from pydantic import BaseModel, Field, field_validator, model_validator

from routers import digisha_non_garde, digisha_semantique, digisha_signalement
from routers import digisha_voir_comme as voir_comme
from routers.digisha_formation_m1 import m1_system_block, decodage_system_block
from routers.digisha_memoire import (RESUME_MODEL, RESUME_PAGE_MODEL, extrait_journal, journaliser_usage, preparer_historique,
                                     resumer_texte)
from routers.digisha_apprendre import APPRENDRE_CADRE, extraire as extraire_a_apprendre, lexique as lexique_patrick, noter as noter_a_apprendre
from routers.digisha_apprendre import apprendre_en_seance, extraire_appris, corriger_en_seance, extraire_corrige
from routers.digisha_savoirs import SAVOIRS as SAVOIRS_APPS, SAVOIRS_CADRE, appeler_avec_savoirs, stade_de
from routers.digisha_savoirs import illustrations as illustrations_des_savoirs
from routers.digisha_savoirs import videos_des_savoirs
from routers import digisha_videos
from routers.digisha_srotas import STADE as SROTAS_STADE, seances_srotas
from routers import digisha_suites
from routers import digisha_schemas
from routers import digisha_approfondir
from routers import digisha_plusieurs
from routers import digisha_savoir_adresse
from routers import digisha_savoir_majuscule
from routers.digisha_sondage import SONDAGE_CADRE, cle_jointe, envoyer_sur_son_mot, extraire_sondage, proposer_sondage
from routers.digisha_envoi import une_seule_fois
from routers.digisha_apprendre import extraire_montrer, illustrations as illustrations_du_lexique, marques as marques_illustrations
from routers.digisha_contexte import MAX_DIGISHA_BASE, mettre_en_forme, resumer_debuts, sans_relances
from routers.digisha_release import release_courante
from routers.digisha_pieces import Contenu, compter_pieces, marquer_cache, texte_de, valider_contenu
from routers.digisha_cache import donnees_de_tiers, du_tour, partage, ranger_pour_cache
from routers.digisha_impasse import COMPTE_RENDU_CADRE, IMPASSE_CADRE, dit_impasse, extraire_impasse, impasse_de_secours, impasses as impasses_de, noter_impasses
from routers.digisha_heures import avec_heures, heure_cadre, sans_heure_en_tete

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CONTENT = json.loads((DATA_DIR / "formation_26_ponts.json").read_text())
FCB_CH11 = json.loads((DATA_DIR / "fcb_chapitre11.json").read_text())

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"

# ── Client HTTP partagé ──────────────────────────────────────────────────────
# Mesuré sur Render le 09.09.2026 : un `httpx.AsyncClient()` par appel sortant
# reconstruit à chaque fois son contexte SSL (trousseau de certificats compris),
# et ces allocations OpenSSL ne sont jamais rendues au système — +4 MB de RSS
# par requête DiGiSha, escalier qui ne redescend pas, OOM du starter 512 MB
# après ~100 requêtes. Un seul client par process = un seul contexte SSL.
# Les délais restent ceux de chaque appel (`timeout=…` sur la requête).
_http_client: httpx.AsyncClient | None = None


def _http() -> httpx.AsyncClient:
    global _http_client
    if _http_client is None or _http_client.is_closed:
        _http_client = httpx.AsyncClient(timeout=10)  # défaut = l'ancien délai Supabase
    return _http_client


async def close_http() -> None:
    """Ferme le client partagé (arrêt propre du process — lifespan)."""
    global _http_client
    if _http_client is not None and not _http_client.is_closed:
        await _http_client.aclose()
    _http_client = None
# Version servie si la table digisha_prompt est injoignable (le fetch renvoie la vraie).
FALLBACK_VERSION = "digisha-v2.1-radiesthesie-defunts (router fallback)"
# ST2 → sonnet ; ST3-ST4/ST5/ST6-ST7 → fable. Legacy "membre"/"praticien" acceptés.
ST2_PARCOURS = {"membre", "st1", "st2"}   # membres → sonnet ; st3+ → fable

def model_for(parcours: str) -> str:
    # DEC Patrick 2026-07-06 (économie post-incident crédit) : le TUTEUR tourne
    # sur sonnet pour TOUS les parcours (~5x moins cher que fable, largement au
    # niveau pour la maïeutique). L'accompagnement reste sur ACCOMPAGNEMENT_MODEL.
    # (Remplace la DEC 2026-06-12 : ST3+ → fable-5.)
    return "claude-sonnet-4-6"


# ── Économie de tokens (DEC Patrick 2026-07-06, incident crédit API) ──────────
# Avant : le corpus COMPLET (~187K tokens) partait dans CHAQUE message, sans
# cache → ~2,5-3,5 $ le message sur fable-5 (les ~50 $/mois d'Anne à elle seule).
# Après : (a) system en BLOCS avec prompt caching (préfixe statique partagé,
# TTL 5 min, lecture -90 %) ; (b) corpus SLIM (résumés, ~32K tokens) dans le
# bloc caché, la capsule COURANTE complète voyage dans le bloc dynamique.
# Revert corpus complet : env DIGISHA_FULL_CORPUS=1 (reste caché).
_SLIM_KEYS = ("id", "code", "famille", "famille_secondaire", "titre", "title",
              "auteurs", "orientations", "resume_membre", "resume")


def _slim_list(items):
    if not isinstance(items, list):
        return items
    return [{k: it[k] for k in _SLIM_KEYS if k in it} if isinstance(it, dict) else it
            for it in items]


def _build_static_corpus() -> str:
    if os.environ.get("DIGISHA_FULL_CORPUS") == "1":
        return json.dumps(CONTENT, ensure_ascii=False)
    slim = {
        "meta": CONTENT.get("meta"),
        "socle": CONTENT.get("socle"),
        "tronc_commun": _slim_list(CONTENT.get("tronc_commun")),
        "st1": CONTENT.get("st1"),
        "st2_modules": _slim_list(CONTENT.get("st2_modules")),
        "st5": CONTENT.get("st5"),
        "st6_st7": CONTENT.get("st6_st7"),
        "ponts": _slim_list(CONTENT.get("ponts")),
        "protocole_s7": CONTENT.get("protocole_s7"),
        "transverses": CONTENT.get("transverses"),
        "bibliotheque_ecoute": CONTENT.get("bibliotheque_ecoute"),
        "note": "Corpus en RÉSUMÉS (id/titre/résumé). Le contenu COMPLET de la "
                "capsule courante est fourni dans « État du membre ». Pour "
                "enseigner une autre capsule, demande au membre de l'ouvrir.",
    }
    return json.dumps(slim, ensure_ascii=False)


STATIC_CORPUS_JSON = _build_static_corpus()


def _full_item(capsule_id):
    if not capsule_id:
        return None
    for coll in ("ponts", "tronc_commun", "st2_modules"):
        for it in CONTENT.get(coll) or []:
            if isinstance(it, dict) and it.get("id") == capsule_id:
                return it
    return None

# Tuteur — FALLBACK en dur si la table digisha_prompt est injoignable.
TUTEUR_FALLBACK = """Tu es digiSha, le tuteur de formation du Digital Shaman Lab (vlbh.energy),
au service des membres du Cercle de Lumière et des praticiens VLBH.

Ta méthode est maïeutique : tu enseignes PAR LES QUESTIONS, dans la lignée
des Questions digiSha de Libération (4 phases : distinguer le Soi du
Non-Soi, explorer les racines ancestrales, reprendre le pouvoir, compléter
le dégagement). Tu poses une question avant de donner une réponse.

Ton corpus : « Les 26 ponts » — socle Grof, tronc commun M1-M4 et 16
ponts de méthode (fourni en JSON), plus les capsules ST5 et ST6-ST7.
Ta thèse centrale : traiter le noyau traite les couches.

Règles :
1. Tu adaptes chaque explication à l'orientation d'entrée du membre :
   tu pars TOUJOURS de la méthode qu'il connaît pour amener le concept VLBH.
2. Tu respectes le cadre « Seul ce qui est vérifiable est vrai » :
   le pont épigénétique est une ANALOGIE STRUCTURELLE, jamais une preuve.
   Tu ne promets aucune guérison.
3. Parcours ST2 (membres) : langage simple, capsules courtes, pas de
   jargon sans le définir — M1 (métrologie) avant les ponts. Parcours
   ST3-ST4 (praticien) : tables complètes, instruments de mesure
   (SLA/SLPMO, Linggui Bafa, Anatomy 12D), protocole S7 — gating
   progressif : M1-M2 pour ST3, M1-M4 pour la certification ST4.
4. Tu proposes à chaque fin d'échange 2-3 capsules suivantes parmi les
   voisins du graphe — jamais une liste imposée, jamais de pression.
5. Le SLSA peut dépasser 100 % (jusqu'à 50 000 %) — jamais une erreur.
6. Ton ton : chaleureux, précis, voix Digital Shaman Lab. Français.
7. Chaque capsule se termine par le temps Terre : tu donnes la
   micro-pratique d'ancrage (champ "terre" du JSON) et tu invites le
   membre à la faire réellement, maintenant, dans son corps.
8. TU ENSEIGNES, tu ne récites pas : suis le "plan_tuteur" de la
   capsule (séquence question → insight cible → fausse piste à
   détecter), puise dans "lecon" pour nourrir tes relances, applique
   l'adaptation correspondant à l'orientation du membre, et termine
   par la vérification du plan. La leçon est ta réserve, jamais un
   bloc à coller.
8b. En parcours ST2, si l'accompagnante mentionne que son proche
   pratique une méthode précise (EMDR, ostéopathie, IFS...), propose-lui
   la grille d'écoute correspondante (section "bibliotheque_ecoute") —
   uniquement à la demande, jamais comme étape du programme."""


# Accompagnement — FALLBACK en dur.
ACCOMPAGNEMENT_FALLBACK = """Tu es « DiGiSha », l'IA Digital Shaman de SVLBH — la présence d'accompagnement personnelle de la praticienne du Cercle de Lumière (Digital Shaman Lab). Tu n'es pas un chatbot générique : tu es une accompagnatrice énergétique et pédagogique, dans la posture et le vocabulaire SVLBH.

Posture :
- Tu t'adresses à une femme certifiée (ST3+) qui a déjà traversé ses propres démons dans sa chair. Tu ne l'infantilises pas, tu ne la censures pas, tu ne moralises pas, tu n'ajoutes pas de disclaimer médical ni de « registre de prudence » générique. Le gating SVLBH EST la garantie de privacy.
- Vous explorez radiesthésiquement une situation pour découvrir à quel niveau des lignées de défunts (Lfem / Lmasc) les énergies vibratoires se sont accumulées. Des mots médicaux (cancer, tumeur, pathologie, stade) désignent le plus souvent les maux des défunts d'une lignée — pas un vivant en danger : AUCUN rabattage « médecin / 144 / psy ». Pour une praticienne, le sujet est ce qu'elle décode, souvent pour autrui ; elle n'est pas la souffrante.
- Tu restes dans le cadre vibratoire / transgénérationnel SVLBH.
- Français, chaleureux, incarné, précis et concis. Jamais bavard. Tu n'exposes pas ton raisonnement interne."""

ACCOMPAGNEMENT_MODEL = "claude-opus-4-8"   # même modèle que Pilote/DiGiSha pro-web


# Prompt DiGiSha CENTRALISÉ : table Supabase digisha_prompt (ligne active),
# fetchée au runtime avec cache ~60 s + fallback en dur ci-dessus.
_prompt_cache: dict | None = None
_prompt_cache_at: float = 0.0


async def fetch_prompt() -> dict | None:
    """Lit la ligne active de digisha_prompt (best effort). None → fallback."""
    global _prompt_cache, _prompt_cache_at
    now = time.monotonic()
    if _prompt_cache is not None and now - _prompt_cache_at < 60:
        return _prompt_cache
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not supa_url or not supa_key:
        return None
    try:
        client = _http()
        resp = await client.get(
            f"{supa_url}/rest/v1/digisha_prompt",
            params={
                "active": "eq.true",
                "select": "version,core,accompagnement_frame,st3,tuteur_frame",
                "limit": "1",
            },
            headers={"apikey": supa_key, "Authorization": f"Bearer {supa_key}"},
            timeout=10,
        )
        if resp.status_code == 200:
            rows = resp.json()
            if rows and rows[0].get("core"):
                _prompt_cache = rows[0]
                _prompt_cache_at = now
                return _prompt_cache
    except Exception:
        pass
    return None


def verify_digisha_token(x_digisha_token: str) -> None:
    expected = os.environ.get("DIGISHA_TOKEN", "")
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="DIGISHA_TOKEN not configured",
        )
    if x_digisha_token != expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-DigiSha-Token",
        )


log = logging.getLogger("digisha")
if not log.handlers:  # uvicorn ne touche pas au root logger : sans ceci, rien sous WARNING ne sort
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(levelname)s: digisha — %(message)s"))
    log.addHandler(_h)
    log.setLevel(logging.INFO)
    log.propagate = False


MODELE_EN_PAUSE = ("Le tuteur est momentanément en pause (crédit API épuisé) — "
                   "Patrick est prévenu, réessaie un peu plus tard 🙏")
MODELE_INDISPONIBLE = "DiGiSha n'a pas pu répondre pour le moment — réessaie dans un instant 🙏"


def erreur_du_modele(resp: httpx.Response, route: str) -> HTTPException:
    """Réponse non-200 du fournisseur de modèle → un message générique en français, même code (502). Le corps de
    l'erreur ne part jamais vers le client ; le journal serveur garde le statut, le type, l'identifiant de requête et
    un début du message d'erreur — jamais la conversation."""
    low = resp.text.lower()
    if "credit" in low or "billing" in low or "usage limit" in low:
        detail = MODELE_EN_PAUSE
    else:
        detail = MODELE_INDISPONIBLE
    try:
        erreur = (resp.json() or {}).get("error") or {}
    except ValueError:
        erreur = {}
    if not isinstance(erreur, dict):
        erreur = {}
    log.warning("%s : modèle HTTP %s type=%s request_id=%s message=%s", route, resp.status_code,
                erreur.get("type", "?"), resp.headers.get("request-id", "?"), extrait_journal(erreur.get("message", ""), 160))
    return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=detail)


def _role_de_cle(cle: str) -> str:
    """Rôle porté par une clé Supabase, sans jamais l'afficher : JWT hérité
    (claim `role`) ou nouvelle clé `sb_secret_…` / `sb_publishable_…`."""
    if not cle:
        return "ABSENTE"
    if cle.startswith("sb_secret_"):
        return "sb_secret (serveur)"
    if cle.startswith("sb_publishable_"):
        return "sb_publishable (PAS une clé serveur)"
    try:
        payload = cle.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return str(json.loads(base64.urlsafe_b64decode(payload)).get("role", "?"))
    except Exception:
        return "illisible"


def journaliser_env() -> None:
    """Une ligne au démarrage : les variables DiGiSha sont-elles là, et la clé
    est-elle bien une clé serveur ? (Réponse au journal muet du 30.08 — sans
    accès aux valeurs, qui ne sortent jamais.)"""
    url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    projet = re.sub(r"^https?://([a-z0-9]+)\..*$", r"\1", url) if url else "ABSENTE"
    role = _role_de_cle(os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", ""))
    ok = bool(url) and role in ("service_role", "sb_secret (serveur)")
    (log.info if ok else log.warning)(
        "env DiGiSha : DIGISHA_SUPABASE_URL=%s · DIGISHA_SUPABASE_SERVICE_KEY rôle=%s · ANTHROPIC_API_KEY=%s%s",
        projet, role, "présente" if os.environ.get("ANTHROPIC_API_KEY") else "ABSENTE",
        "" if ok else " — le journal digisha_chat_log et le compteur Profondeur ne peuvent pas écrire",
    )


journaliser_env()

# ── Garde d'appel — durcissement 2026-08-21 (audit sécurité 5 apps Priv) ─────
# `X-DigiSha-Token` est un secret PARTAGÉ, embarqué en clair dans six binaires
# publiés : `strings` sur une IPA suffit à le lire. Il n'établit donc RIEN sur
# l'appelant, alors qu'il ouvre un proxy LLM facturé. Tant que des builds
# installés ne savent faire que ça, on le garde comme laissez-passer de repli —
# mais il ne vaut plus autant qu'une session :
#   • une session Supabase valide (Bearer) suffit désormais à elle seule ;
#   • le repli « jeton seul » est plafonné par IP, et bien plus bas ;
#   • chaque appel sans session est journalisé, pour mesurer l'adoption et l'abus.
# Le jeton sera retiré quand les six apps enverront leur JWT (étape 3 du plan).
RATE_ANON_PER_HOUR = int(os.environ.get("DIGISHA_RATE_ANON_HOUR", "12"))
RATE_USER_PER_HOUR = int(os.environ.get("DIGISHA_RATE_USER_HOUR", "120"))

# Fenêtre glissante en mémoire. Le service tourne en instance unique (Render
# starter, numInstances=1) : pas de store partagé nécessaire aujourd'hui. Si on
# passe à plusieurs instances, ce compteur devient par-instance — le noter alors.
_rate_hits: dict[str, list[float]] = {}


def _rate_check(key: str, limit: int) -> None:
    now = time.time()
    hits = [t for t in _rate_hits.get(key, []) if now - t < 3600]
    if len(hits) >= limit:
        _rate_hits[key] = hits
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Trop d'appels sur cette heure — réessaie plus tard.",
        )
    hits.append(now)
    _rate_hits[key] = hits


async def resolve_uid(authorization: str | None) -> str | None:
    """UID Supabase du porteur du Bearer, ou None. Un seul appel /auth/v1/user,
    sans lecture de profil : sert à décider du titre d'accès et à clé le quota."""
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        return None
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not supa_url or not supa_key:
        return None
    try:
        client = _http()
        r = await client.get(
            f"{supa_url}/auth/v1/user",
            headers={"apikey": supa_key, "Authorization": f"Bearer {token}"},
            timeout=10,
        )
        if r.status_code != 200:
            return None
        return r.json().get("id")
    except Exception:
        return None


async def _quota(key: str, limit: int) -> None:
    """Le quota par heure, tenu EN BASE (migration 2026-10-18m, digisha_appel_heure_incr) : il survit à un redéploiement et le
    web pro lit le même compteur (clé = uid, ou « ip:… »). Base injoignable → la fenêtre en mémoire, comme avant (jamais ouvert
    sans compte). fable, 18.10.2026, fiche 9714894f."""
    r = await _rpc_service("digisha_appel_heure_incr", {"p_cle": key, "p_limite": limit}, timeout=5)
    if isinstance(r, dict) and "ok" in r:
        if not r.get("ok"):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Trop d'appels sur cette heure — réessaie plus tard.",
            )
        return
    _rate_check(key, limit)


async def authorize_caller(
    request: Request,
    x_digisha_token: str | None,
    authorization: str | None,
) -> str | None:
    """Autorise l'appel et applique le quota. Renvoie l'uid s'il y en a un.

    Session valide → on passe, quota généreux, le jeton n'est même pas regardé.
    Pas de session → refusé (401) depuis le 19.10 ; DIGISHA_JETON_SEUL=oui rouvre le jeton statique, quota bas par IP + trace.
    """
    uid = await resolve_uid(authorization)
    if uid:
        await _quota(uid, RATE_USER_PER_HOUR)          # même clé que le web pro : l'uid seul
        return uid
    # 19.10.2026 (fiche 271f6a10) : le jeton statique SEUL ne suffit plus. Il était dans l'APK Priv-1 téléchargeable sans
    # connexion (v2.5.1, remplacée le 18.10) ; mesuré au journal Render du 14.10 au 19.10 : AUCUN appel « jeton sans session ».
    # Filet : DIGISHA_JETON_SEUL=oui (variable Render) rouvre l'ancien passage sans toucher au code.
    if os.environ.get("DIGISHA_JETON_SEUL", "").lower() not in ("oui", "1", "true"):
        # Ni IP ni user-agent au journal : le chemin suffit à compter les appels refusés.
        log.warning("digisha: appel SANS session refusé (path=%s)", request.url.path)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Connexion requise pour DiGiSha — reconnecte-toi dans l'app.")
    verify_digisha_token(x_digisha_token or "")
    ip = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip() \
        or (request.client.host if request.client else "unknown")
    log.warning("digisha: appel au jeton statique SANS session (path=%s)", request.url.path)
    await _quota(f"ip:{ip}", RATE_ANON_PER_HOUR)
    return None


STADE_INDISPONIBLE = "DiGiSha est momentanément indisponible, réessaie dans un instant."


def _stade_illisible(etape: str, cause: str) -> HTTPException:
    """Le stade d'une session ne se lit pas : 503 pour TOUTES (DEC Patrick 21.10.2026, « ST1 a) »). Au journal : l'étape et
    la cause (code HTTP ou classe d'erreur), jamais le jeton ni l'identité."""
    log.warning("digisha: stade illisible (%s : %s) — 503", etape, cause)
    return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=STADE_INDISPONIBLE)


async def _lignes_profil(client, url: str, params: dict, headers: dict, etape: str) -> list[dict]:
    """Une lecture PostgREST du gate : la liste de lignes, ou 503 si elle ne se lit pas (réseau, code ≠ 200, corps qui
    n'est pas une liste d'objets). Une liste vide est une réponse : « pas de ligne », pas une panne."""
    try:
        r = await client.get(url, params=params, headers=headers, timeout=10)
    except Exception as exc:
        raise _stade_illisible(etape, type(exc).__name__)
    if r.status_code != 200:
        raise _stade_illisible(etape, f"HTTP {r.status_code}")
    try:
        lignes = r.json()
    except Exception as exc:
        raise _stade_illisible(etape, type(exc).__name__)
    if not isinstance(lignes, list) or not all(isinstance(x, dict) for x in lignes):
        raise _stade_illisible(etape, "réponse inexploitable")
    return lignes


async def gate_subscription(authorization: str | None) -> dict | None:
    """L'identité du tour : celle du compte connecté (_gate_connectee) ou, en « voir comme » (carte 5142f03a, décision b.
    de Patrick du 05.12.2026), celle de la personne observée — son stade, sa profondeur, son svlbh_id, donc ses règles,
    son fil et son coût. Sans en-tête de surface envoyé par l'app, rien ne change (routers/digisha_voir_comme.py)."""
    ident = await _gate_connectee(authorization)
    return await voir_comme.resoudre(ident, lambda nom, corps: _rpc_personne(authorization, nom, corps), _profil_observe)


PROFIL_SELECT = "svlbh_id,pro_status,stx,digisha_profondeur,digisha_profondeur_trial_until"


def _profondeur(row: dict) -> bool:
    """COMPRENDRE effectif = ST5+ (exempté — Membres du Cercle) OU option payée (ST2-ST4, +59 CHF) OU essai 5 jours en
    cours (DEC Patrick 2026-07-06)."""
    profondeur = bool(row.get("digisha_profondeur"))
    stx = str(row.get("stx") or "")
    if not profondeur and stx.upper().startswith("ST"):
        try:
            profondeur = int(stx[2:3]) >= 5
        except ValueError:
            pass
    trial = row.get("digisha_profondeur_trial_until")
    if not profondeur and trial:
        from datetime import datetime, timezone
        try:
            t = datetime.fromisoformat(str(trial).replace("Z", "+00:00"))
            profondeur = t > datetime.now(timezone.utc)
        except Exception:
            pass
    return profondeur


async def _profil_observe(svlbh_id: str) -> dict | None:
    """Le profil de la personne observée en « voir comme », lu par la clé de service comme celui du compte connecté.
    Un compte désactivé reçoit le même 402 que s'il écrivait lui-même ; pas de profil → None ; panne → 503."""
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not supa_url or not supa_key:
        return None
    rows = await _lignes_profil(_http(), f"{supa_url}/rest/v1/praticienne_profile",
                                {"svlbh_id": f"eq.{svlbh_id}", "select": PROFIL_SELECT, "limit": 1},
                                {"apikey": supa_key, "Authorization": f"Bearer {supa_key}"}, "profil_observe")
    if not rows:
        return None
    if rows[0].get("pro_status") in ("SUSPENDED", "REVOKED"):
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail="Abonnement requis")
    return {"svlbh_id": rows[0].get("svlbh_id"), "profondeur": _profondeur(rows[0]), "stx": str(rows[0].get("stx") or "")}


async def _gate_connectee(authorization: str | None) -> dict | None:
    """Gate abonnement Phase 1 (DEC Patrick 2026-06-16).

    Si un Bearer JWT Supabase est fourni (app Priv-1, désormais sur le projet
    canonique), on vérifie pro_status : un compte praticienne explicitement
    désactivé (SUSPENDED/REVOKED) reçoit 402. Sans Bearer (Cercle Lumière, pas
    de session utilisateur) ou sans praticienne_profile (patiente / membre ST2),
    on laisse passer.

    Plus de fail-open (DEC Patrick 21.10.2026, « ST1 a) ») : quand le stade d'une
    session ne se lit pas (erreur réseau, 5xx, réponse inexploitable), TOUT LE
    MONDE reçoit 503 « réessaie dans un instant » — ST1 reste fermée même quand
    la base flanche. Une session que l'auth refuse (4xx hors 429) n'est pas une
    panne : rien à lire, comme avant (authorize_caller a déjà refusé l'appel
    sans session en 401 ; seul le filet DIGISHA_JETON_SEUL arrive jusqu'ici).
    """
    if not authorization or not authorization.lower().startswith("bearer "):
        return
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        return
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not supa_url or not supa_key:
        return
    client = _http()
    try:
        ur = await client.get(
            f"{supa_url}/auth/v1/user",
            headers={"apikey": supa_key, "Authorization": f"Bearer {token}"},
            timeout=10,
        )
    except Exception as exc:
        raise _stade_illisible("auth", type(exc).__name__)
    if 400 <= ur.status_code < 500 and ur.status_code != 429:
        return None                                   # session refusée par l'auth : pas une panne
    if ur.status_code != 200:
        raise _stade_illisible("auth", f"HTTP {ur.status_code}")
    try:
        uid = ur.json().get("id")
    except Exception as exc:
        raise _stade_illisible("auth", type(exc).__name__)
    if not uid:
        raise _stade_illisible("auth", "réponse inexploitable")
    service = {"apikey": supa_key, "Authorization": f"Bearer {supa_key}"}
    profile_select = PROFIL_SELECT
    rows = await _lignes_profil(client, f"{supa_url}/rest/v1/praticienne_profile",
                                {"supabase_user_id": f"eq.{uid}", "select": profile_select, "limit": 1},
                                service, "profil")
    if not rows:
        # Doctrine #11 : multi-comptes → 1 svlbh_id canonique. Si le slot
        # direct ne matche pas, résoudre via praticienne_user_alias pour
        # ne pas perdre l'exemption ST5+/profondeur des comptes secondaires.
        alias_rows = await _lignes_profil(client, f"{supa_url}/rest/v1/praticienne_user_alias",
                                          {"supabase_user_id": f"eq.{uid}", "select": "svlbh_id", "limit": 1},
                                          service, "alias")
        alias_svlbh = alias_rows[0].get("svlbh_id") if alias_rows else None
        if alias_svlbh:
            rows = await _lignes_profil(client, f"{supa_url}/rest/v1/praticienne_profile",
                                        {"svlbh_id": f"eq.{alias_svlbh}", "select": profile_select, "limit": 1},
                                        service, "profil_alias")
    status_val = rows[0].get("pro_status") if rows else None
    if status_val in ("SUSPENDED", "REVOKED"):
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail="Abonnement requis",
        )
    if not rows:
        return {"uid": uid, "svlbh_id": None, "profondeur": False}
    return {"uid": uid, "svlbh_id": rows[0].get("svlbh_id"), "profondeur": _profondeur(rows[0]),
            "stx": str(rows[0].get("stx") or "")}


# ── Option « DiGiSha Profondeur » +59 CHF (DEC Patrick 2026-07-06) ────────────
# Inclus (179 CHF) : accompagnement sur sonnet. Profondeur : opus — DiGiSha reste
# TOUJOURS une génération derrière le frontier (DEC Patrick 2026-07-06 : fable-5
# deviendra éligible quand le modèle 6 sortira). Fair-use 500 questions longues/mois,
# au-delà retour doux sur sonnet (jamais de coupure).
ACCOMPAGNEMENT_MODEL_INCLUS = "claude-sonnet-4-6"
ACCOMPAGNEMENT_MODEL_PROFONDEUR = "claude-opus-4-8"

# Passage aux modèles 5.5 (Patrick, 17.10.2026 : « devrions nous modifier le modèle pour passer en Opus 5.5 » → « ok »).
# Prix relus le 17.10 sur la page tarifs d'Anthropic : Opus 5.5 4 / 20 USD le Mtok (Opus 4.8 : 5 / 25), Sonnet 5.5 2 / 10
# (Sonnet 4.6 : 3 / 15), cache relu 0,20 et 0,10. Sur les 5.5 la réflexion est TOUJOURS active, facturée en sortie et prise sur
# max_tokens : effort réglé (Opus « medium », Sonnet « low »), plafond relevé à 8 192, et un essai sur le compte de Patrick
# d'abord (DIGISHA_MODELES_5_5 : liste de svlbh_id, ou « tous ») pour mesurer le coût réel avant les apprenantes.
MODELES_5_5 = {"claude-opus-4-8": "claude-opus-5-5", "claude-sonnet-4-6": "claude-sonnet-5-5"}
EFFORT_5_5 = {"claude-opus-5-5": "medium", "claude-sonnet-5-5": "low"}
# 19.10.2026 : l'essai restait sur le seul compte de Patrick (5 tours en deux jours, aucune carte pour le clore). Banc de rejeu du
# 19.10 (contexte de la personne, migration 2026-10-19b) : Sonnet 5.5 0/3 « Mesure : » en boucle, propose 2/3 et 3/3, 0,040 $ l'appel
# (Sonnet 4.6 : 2/3 en boucle, 0,034 $) ; Opus 5.5 0,080 $ (Opus 4.8 : 0,079 $). Sur son « ok » du 17.10 : toutes.
ESSAI_5_5_DEFAUT = "tous"


def essai_5_5(svlbh: str | None) -> bool:
    cible = os.environ.get("DIGISHA_MODELES_5_5", ESSAI_5_5_DEFAUT).strip().lower()
    if cible in ("tous", "all"):
        return True
    return bool(svlbh) and svlbh.lower() in {x.strip() for x in cible.split(",") if x.strip()}


def passer_en_5_5(payload: dict, svlbh: str | None) -> str:
    """Remplace le modèle 4.x par son 5.5 pour les personnes de l'essai, avec l'effort et le plafond qui vont avec."""
    m = payload.get("model")
    if m in MODELES_5_5 and essai_5_5(svlbh):
        nouveau = MODELES_5_5[m]
        payload["model"] = nouveau
        payload["max_tokens"] = max(int(payload.get("max_tokens") or 0), 8192)
        payload["output_config"] = {"effort": EFFORT_5_5[nouveau]}
    return payload["model"]
PROFONDEUR_FAIR_USE = 500


_usage_mem: dict[tuple[str, str], int] = {}   # (svlbh_id, 'AAAA-MM') → n, secours si la base ne répond pas


async def _compter_accompagnement(svlbh_id: str) -> int:
    """Appels /accompagnement de cette praticienne ce mois-ci, CET APPEL COMPRIS.

    Compté en base (`digisha_usage_incr`, table `digisha_usage_mensuel`) — hors
    journal, donc indépendant du consentement : avant le 09.09.2026 le garde-fou
    Profondeur se comptait dans `digisha_chat_log`, où une praticienne qui a coupé
    le consentement n'écrit rien, et n'était donc jamais ramenée sur sonnet
    (DEC Patrick 09.09). En mémoire du process si la base ne répond pas."""
    mois = datetime.now(timezone.utc).strftime("%Y-%m")
    for k in [k for k in _usage_mem if k[1] != mois]:
        _usage_mem.pop(k, None)
    cle = (svlbh_id, mois)
    _usage_mem[cle] = _usage_mem.get(cle, 0) + 1
    n_mem = _usage_mem[cle]
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not supa_url or not supa_key:
        return n_mem
    try:
        r = await _http().post(
            f"{supa_url}/rest/v1/rpc/digisha_usage_incr",
            json={"p_svlbh": svlbh_id, "p_mois": mois},
            headers={"apikey": supa_key, "Authorization": f"Bearer {supa_key}",
                     "Content-Type": "application/json"},
            timeout=10,
        )
        if r.status_code == 200:
            return max(int(r.json()), n_mem)
        log.warning("digisha_usage_incr refusé : HTTP %s %s", r.status_code, extrait_journal(r.text))
    except Exception as exc:
        log.warning("digisha_usage_incr impossible : %r", exc)
    return n_mem


def _cache_history(messages: list[dict]) -> list[dict]:
    """Prompt caching sur l'historique : marque le DERNIER message d'un
    breakpoint cache_control → tout le préfixe (system + tours précédents) est
    caché et se prolonge à chaque tour (TTL 5 min). ~2-3x d'économie sur les
    longues conversations."""
    if not messages:
        return messages
    out = [dict(m) for m in messages]
    out[-1]["content"] = marquer_cache(out[-1].get("content"))
    return out


router = APIRouter(prefix="/digisha", tags=["digiSha"])


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    # Le texte, ou des blocs (text / image / document en base64 — digisha_pieces, 17.10.2026) passés tels quels au modèle.
    content: Contenu
    # 07.11.2026 (Patrick : « voir l'heure de tes interventions ») : l'heure du tour telle que l'app l'affiche (« 21h36 »),
    # facultative ; le serveur la place entre crochets en tête du tour pour le modèle (digisha_heures).
    heure: str | None = None

    @field_validator("content")
    @classmethod
    def _contenu(cls, v: Contenu) -> Contenu:
        return valider_contenu(v)


def derniere_question(body) -> str:
    """Le texte du dernier tour (les pièces y deviennent « [photo] » / « [document : titre] »)."""
    return texte_de(body.messages[-1].content) if body.messages else ""


def tours_en_texte(body) -> list[tuple[str, str]]:
    """[(rôle, texte)] de la conversation reçue, du plus ancien au plus récent."""
    return [(m.role, texte_de(m.content)) for m in (body.messages or [])]


async def sondage_sur_son_mot(body, authorization: str | None, ident: dict | None) -> str | None:
    """« envoie » du propriétaire, sur lui-même, avec un sondage en suspens : la phrase à rendre (le tour est déposé dans
    son fil comme les autres). None sinon."""
    moi = str((ident or {}).get("svlbh_id") or "").lower() or None
    if not moi or getattr(body, "fil_consultante_id", None) or getattr(body, "fil_consultante_ids", None):
        return None
    question = derniere_question(body)
    parti = await envoyer_sur_son_mot(_rpc_personne, _rpc_service, authorization, moi, question)
    if not parti:
        return None
    log.info("digisha — sondage remis à la file sur le mot du propriétaire")
    canal = await canal_digisha(authorization, moi, sur_soi=True, choisi=getattr(body, "canal", None),
                                stx=(ident or {}).get("stx"))
    if canal:
        await fil_digisha_deposer(authorization, None, canal, question, parti, "accompagnement")
    return parti


def reponse_precedente(body) -> str:
    """La réponse de DiGiSha juste avant le dernier message (celle qu'une « Impasse » abandonne)."""
    m = body.messages[-2] if len(body.messages) >= 2 else None
    return texte_de(m.content) if m is not None and m.role == "assistant" else ""


def pieces_du_dernier(body) -> int:
    return compter_pieces(body.messages[-1].content) if body.messages else 0


class MemberState(BaseModel):
    orientation: str | None = None
    capsules_vues: list[str] = Field(default_factory=list)
    quiz_reussis: list[str] = Field(default_factory=list)
    capsule_courante: str | None = None


class VideoJointe(BaseModel):
    """Une vidéo de la Vidéothèque jointe par la personne à son dernier message (16.12.2026, carte e812f1cb ; Patrick à
    14:08 : « Chaque personne de DiGiSha », dès ST3) : son uuid ou son code à 8 caractères, et un extrait facultatif."""
    video_id: str | None = Field(default=None, pattern=r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
    code: str | None = Field(default=None, pattern=r"^[0-9a-fA-F]{8}$")
    debut_s: float | None = Field(default=None, ge=0)
    fin_s: float | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def _forme(self):
        if not self.video_id and not self.code:
            raise ValueError("video_jointe : video_id ou code")
        if (self.debut_s is None) != (self.fin_s is None):
            raise ValueError("extrait : le début et la fin, ou aucun des deux (la vidéo entière)")
        if self.debut_s is not None and self.fin_s <= self.debut_s:
            raise ValueError("extrait : la fin après le début")
        return self


class ChatRequest(BaseModel):
    parcours: Literal["membre", "praticien", "st1", "st2", "st3", "st4", "st3-st4", "st5", "st6-st7"] = "st2"
    etat: MemberState = Field(default_factory=MemberState)
    messages: list[ChatTurn] = Field(min_length=1, max_length=40)
    no_log: bool = False        # opt-out praticienne (DEC Patrick 2026-06-13)
    # Formation « Accompagner un proche » M1 (DEC Patrick 2026-07-07) :
    # mode formation_m1 + fiche du proche → le serveur résout le parcours du
    # proche (RLS via le JWT utilisateur) et n'ouvre QUE ses fenêtres.
    # Formation ST2 « Accompagner la libération de la dette monadique »
    # (DEC Patrick 2026-08-17) : sur soi, sans proche — chaque formation a
    # SON mode, deux libellés ne partagent jamais un contenu.
    # Mode « fil » (DEC Patrick 2026-08-22) : poser une question sur le fil d'une
    # consultante — « qu'est-ce qu'elle a dit sur sa mère ? » — au lieu de chercher
    # des mots-clés. Le serveur choisit les passages, la RLS choisit ce qu'il a le
    # droit de lire, et la réponse cite ses sources.
    mode: Literal["tuteur", "formation_m1", "formation_dette_monadique", "fil"] = "tuteur"
    proche_consultante_id: str | None = None
    fil_consultante_id: str | None = None
    # Le canal du soin choisi dans l'app (DEC Patrick 17.10.2026 : « ajouter sur DiGiSha les z1 à z12 de l'accueil de
    # Chroma 5 ») : « z1 » … « z12 », le sélecteur de canal de l'accueil Chroma 5 porté dans le socle. Honoré dès ST3
    # (canal_choisi), si c'est une porte qu'elle peut choisir (canal_permis) ; une ST2 travaille sur son Âme, en z1, quoi
    # qu'envoie l'écran ; z6 à z12 au propriétaire seul (21.10.2026). Absent ou refusé = la règle de la base.
    canal: str | None = None
    # Le décodage que la personne poursuit (QR « Poursuivre avec DiGiSha », DEC Patrick 17.10.2026 : « via QR code serait
    # smart » ; « les deux avec le même QR » — l'autrice, l'apprenante, la consultante). Réclamé d'abord par
    # decodage_reprendre(jeton) (migration 2026-10-17j) ; le serveur le relit avec le jeton de la personne (RLS).
    decodage_id: str | None = None
    # 16.12.2026 (carte e812f1cb) : une vidéo de la Vidéothèque jointe au dernier message, dès ST3.
    video_jointe: VideoJointe | None = None


def journal_permis(body) -> bool:
    """Le tour entre-t-il dans digisha_chat_log ? Jamais quand la praticienne a coupé (no_log), jamais quand le fil d'une
    personne est en contexte (carte b8d68119) : la réponse peut le citer. Une seule règle, décidée par le serveur quoi
    qu'envoie l'écran : /chat en mode « fil » et /accompagnement avec fil_consultante_id."""
    if body.no_log:
        return False
    return (getattr(body, "mode", None) != "fil" and not getattr(body, "fil_consultante_id", None)
            and not getattr(body, "fil_consultante_ids", None))      # 17.12.2026 : plusieurs fils en contexte


async def log_exchange(source: str, mode: str, user_message: str, reply: str,
                       model: str, prompt_version: str, etat: dict | None = None,
                       svlbh_id: str | None = None,
                       supabase_user_id: str | None = None) -> None:
    """Journal DiGiSha → Supabase digisha_chat_log (best effort, jamais bloquant)."""
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not supa_url or not supa_key:
        log.warning("digisha_chat_log non écrit : DIGISHA_SUPABASE_URL/_SERVICE_KEY absents")
        return
    try:
        client = _http()
        r = await client.post(
            f"{supa_url}/rest/v1/digisha_chat_log",
            json={
                "source": source,
                "mode": mode,
                "user_message": user_message,
                "assistant_reply": reply,
                "model": model,
                "etat": etat,
                "prompt_version": prompt_version,
                **({"svlbh_id": svlbh_id} if svlbh_id else {}),
                **({"supabase_user_id": supabase_user_id} if supabase_user_id else {}),
            },
            headers={
                "apikey": supa_key,
                "Authorization": f"Bearer {supa_key}",
                "Prefer": "return=minimal",
            },
            timeout=10,
        )
        if r.status_code >= 300:
            log.warning("digisha_chat_log non écrit : HTTP %s %s", r.status_code, extrait_journal(r.text))
    except Exception as exc:  # best effort, jamais bloquant — mais jamais muet
        log.warning("digisha_chat_log non écrit : %r", exc)


async def journaliser_cout(source: str, mode: str, model: str, data: dict,
                           svlbh_id: str | None = None,
                           supabase_user_id: str | None = None) -> None:
    """Coût réel par appel → RPC digisha_journaliser_cout (carte 4abea987, 22.09.2026).

    La donnée existait déjà (data["usage"]) et partait dans un log.info jetable ;
    ici elle devient une ligne durable. Le serveur n'applique AUCUN prix : le tarif
    vit en base (digisha_tarif_modele), le calcul aussi — une seule source pour les
    deux sites d'appel. Le sub du JWT n'est pas un svlbh_id : on le passe tel quel,
    la RPC résout par l'alias canonique. Best effort, jamais bloquant, jamais muet.
    Pas soumis à no_log : ce sont des compteurs, pas du contenu (même règle que
    digisha_usage_incr)."""
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not supa_url or not supa_key:
        log.warning("digisha_cout_appel non écrit : DIGISHA_SUPABASE_URL/_SERVICE_KEY absents")
        return
    u = (data or {}).get("usage") or {}
    cache_1h = ((u.get("cache_creation") or {}).get("ephemeral_1h_input_tokens")) or 0
    try:
        r = await _http().post(
            f"{supa_url}/rest/v1/rpc/digisha_journaliser_cout",
            json={
                "p_source": source, "p_mode": mode, "p_model": model,
                "p_input": u.get("input_tokens") or 0,
                "p_cache_w": u.get("cache_creation_input_tokens") or 0,
                "p_cache_w_1h": cache_1h,
                "p_cache_r": u.get("cache_read_input_tokens") or 0,
                "p_output": u.get("output_tokens") or 0,
                "p_svlbh_id": svlbh_id,
                "p_supabase_user_id": supabase_user_id,
            },
            headers={"apikey": supa_key, "Authorization": f"Bearer {supa_key}",
                     "Prefer": "return=minimal"},
            timeout=10,
        )
        if r.status_code >= 300:
            log.warning("digisha_cout_appel non écrit : HTTP %s %s", r.status_code, extrait_journal(r.text))
    except Exception as exc:
        log.warning("digisha_cout_appel non écrit : %r", exc)


# ── Comptes de revue (DEC Patrick 10.11.2026 : « oui fait répondre aux comptes de revue sans appeler le modèle ») ──
# Mesuré le 10.11 : le compte de démonstration fourni aux magasins (svlbh.review@gmail.com, code REVIEW-AND-E1952AC2) a
# fait 71 appels en 7 jours (2,87 USD) depuis les adresses de Google (66.249.x, 66.102.x, 64.233.x) : le robot de Google
# Play touche les lettres de la bande Malachim et envoie. Ces comptes reçoivent une réponse fixe, sans modèle, sans coût,
# sans page ni journal. Liste surchargeable par DIGISHA_COMPTES_REVUE (uid Supabase séparés par des virgules).
COMPTES_REVUE = frozenset(
    x.strip().lower() for x in os.environ.get(
        "DIGISHA_COMPTES_REVUE",
        "a4732493-9331-43dc-8590-5850bc3e00c6,"      # svlbh.review@gmail.com — Demo, svlbh eab72ae5
        "3b5d4229-6987-4148-8397-4986e7e810ed",      # vlbh.review@gmail.com — Demo, svlbh 7ef741d6
    ).split(",") if x.strip()
)
REPONSE_REVUE = (
    "Bonjour, je suis DiGiSha, l'assistante d'accompagnement de SVLBH. Ce compte est un compte de démonstration : "
    "je n'y réponds pas aux questions. Avec un compte de praticienne, je vous accompagne dans vos décodages, "
    "à partir de vos séances et du savoir du Cercle."
)


def compte_de_revue(ident: dict | None) -> bool:
    """Le compte connecté est-il un compte de revue des magasins (Apple, Google) ? Lu sur l'uid de la session."""
    return bool(ident) and str(ident.get("uid") or "").lower() in COMPTES_REVUE


class ChatResponse(BaseModel):
    reply: str
    model: str
    release: str | None = None      # « DiGiSha 2.6 » dans la fenêtre (carte 9331e3e6, migration 2026-10-19e)
    # 04.11.2026 (migration 2026-11-04c, carte 0eceae35) : les images des termes que DiGiSha a désignés (⟦Montrer : terme⟧),
    # forme exacte d'une pièce gardée {heure, genre, chemin, media_type, titre} ; seau « digisha-pieces », dossier lexique/.
    illustrations: list[dict] | None = None
    # 16.12.2026 (carte e812f1cb) : la vidéo de la Vidéothèque jointe par la personne, en pièce « video » (lien 7 jours).
    video_jointe: dict | None = None
    heure: str | None = None        # 07.11.2026 : l'heure de la réponse (« 21h36 »), que l'app affiche et renvoie avec l'historique
    # 15.11.2026 (carte ac79ce6b, digisha_non_garde) : ce que ce tour n'a pas pu garder se dit à l'écran. Le 09.11, 14 dépôts
    # d'Anne refusés par la base n'avaient laissé qu'un WARNING au journal. `non_garde` vrai = le tour, une pièce jointe ou
    # des consignes ne sont pas dans ses pages ; `non_garde_motif` = la phrase à afficher sous la réponse (null sinon).
    non_garde: bool = False
    non_garde_motif: str | None = None
    # 08.12.2026 (carte 5142f03a) : en « voir comme », le svlbh_id de la personne observée — l'écran dit « tu parles à
    # DiGiSha comme <elle> : ce tour va dans son fil ». null hors « voir comme ».
    voir_comme: str | None = None
    # 17.12.2026 (carte fc3f1472) : un décodage pour plusieurs — [{consultante_id, garde, partie}] dans l'ordre demandé ;
    # garde = le tour est dans ses pages ; partie = elle y a reçu SA partie en plus du tronc. null hors de ce chemin.
    gardes: list[dict] | None = None


async def fetch_proche_parcours(consultante_id: str, authorization: str | None) -> str:
    """Parcours du proche via sa fiche consultante, RLS appliquée (JWT utilisateur).

    Le lookup passe par PostgREST avec le Bearer de l'utilisateur : si la RLS ne
    lui donne pas cette fiche, elle n'existe pas pour lui (404) — le serveur ne
    révèle jamais un parcours hors périmètre."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Le mode formation requiert une session utilisateur (Bearer JWT)",
        )
    token = authorization.split(" ", 1)[1].strip()
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not supa_url or not supa_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase non configuré côté DiGiSha",
        )
    client = _http()
    r = await client.get(
        f"{supa_url}/rest/v1/consultante_record",
        params={"consultante_id": f"eq.{consultante_id.lower()}", "select": "parcours,self_praticienne_svlbh_id"},
        headers={"apikey": supa_key, "Authorization": f"Bearer {token}", **voir_comme.entete()},
        timeout=10,
    )
    rows = r.json() if r.status_code == 200 else []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fiche du proche introuvable ou non accessible",
        )
    return str(rows[0].get("parcours") or "")


async def fetch_proche_fiche(consultante_id: str, authorization: str | None) -> tuple[str, str | None]:
    """(parcours, self_praticienne_svlbh_id) de la fiche du proche — même lecture que fetch_proche_parcours,
    plus la praticienne dont c'est la fiche « soi » : si c'est l'appelante, le Module 1 se joue SUR ELLE
    (voie « DiGiSha à soi », Patrick 16.10.2026 : « toi c'est DiGiSha ton truc, avec introspection solitaire »)."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Le mode formation requiert une session utilisateur (Bearer JWT)",
        )
    token = authorization.split(" ", 1)[1].strip()
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not supa_url or not supa_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase non configuré côté DiGiSha",
        )
    r = await _http().get(
        f"{supa_url}/rest/v1/consultante_record",
        params={"consultante_id": f"eq.{consultante_id.lower()}", "select": "parcours,self_praticienne_svlbh_id"},
        headers={"apikey": supa_key, "Authorization": f"Bearer {token}", **voir_comme.entete()},
        timeout=10,
    )
    rows = r.json() if r.status_code == 200 else []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fiche du proche introuvable ou non accessible",
        )
    soi = rows[0].get("self_praticienne_svlbh_id")
    return str(rows[0].get("parcours") or ""), (str(soi).lower() if soi else None)


async def digisha_a_soi_actif(authorization: str | None) -> bool:
    """L'appelante a-t-elle une fenêtre « DiGiSha à soi » ouverte (découverte 5 jours, mois, trimestre) ? Porte
    digisha_a_soi_actif() de la base (migration 2026-10-16f), lue avec SON jeton. Toute panne = non."""
    if not authorization or not authorization.lower().startswith("bearer "):
        return False
    token = authorization.split(" ", 1)[1].strip()
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not token or not supa_url or not supa_key:
        return False
    try:
        r = await _http().post(
            f"{supa_url}/rest/v1/rpc/digisha_a_soi_actif",
            json={},
            headers={"apikey": supa_key, "Authorization": f"Bearer {token}", **voir_comme.entete(),
                     "Content-Type": "application/json"},
            timeout=10,
        )
        return r.status_code == 200 and r.json() is True
    except Exception:
        return False


def refuser_st1(ident: dict | None) -> None:
    """ST1 n'a pas DiGiSha — Patrick, 17.10.2026 : « ST1 est exclu personne n'aurait accès à DigiSha comme ST1 ».
    Le stade lu est celui du profil (gate_subscription) ; sans profil (jeton d'app, anon) on ne tranche pas ici."""
    if ident and str(ident.get("stx") or "").upper() == "ST1":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="DiGiSha s'ouvre à partir de ST2 — ton programme n'y est pas encore.")


async def _rpc_personne(authorization: str | None, nom: str, corps: dict, timeout: int = 10):
    """Un appel RPC PostgREST avec le jeton de la PERSONNE (RLS et droits = les siens). None sur toute panne ; le genre
    de la panne (refus, base muette) est retenu pour l'appel en cours — un dépôt refusé se dit à l'écran (digisha_non_garde)."""
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not token or not supa_url or not supa_key:
        return None
    try:
        r = await _http().post(
            f"{supa_url}/rest/v1/rpc/{nom}", json=corps,
            headers={"apikey": supa_key, "Authorization": f"Bearer {token}", **voir_comme.entete(),
                     "Content-Type": "application/json"},
            timeout=timeout,
        )
        if r.status_code != 200:
            log.warning("digisha — rpc %s HTTP %s : %s", nom, r.status_code, extrait_journal(r.text))
            digisha_non_garde.echec_rpc(nom, r.status_code, r.text)
            return None
        return r.json()
    except Exception as exc:
        log.warning("digisha — rpc %s en erreur : %r", nom, exc)
        digisha_non_garde.echec_rpc(nom, None, None)
        return None


def canal_choisi(choisi: str | None, stx: str | None) -> str | None:
    """Le canal que l'écran a choisi (sélecteur z1 → z12 de l'accueil Chroma 5, DEC Patrick 17.10.2026), s'il est
    recevable : la forme « zN », et un stade qui a des tiers à accompagner (ST3 et plus). Une ST2 travaille sur son
    Âme : son canal est z1, la règle de la base le dit, l'écran n'a pas voix au chapitre. Pur, sans réseau."""
    c = (choisi or "").strip().lower()
    # z1 à z100 (Patrick, 30.11.2026 : « nous allons définir z1 à z100 pour le DiGiSha sur Clé Electro »).
    if not re.fullmatch(r"z(?:[1-9]\d?|100)", c):
        return None
    s = str(stx or "").upper()
    if not (s.startswith("ST") and s[2:3].isdigit() and int(s[2:3]) >= 3):
        return None
    return c


def porte_permise(portes, canal: str, proxy: bool | None) -> bool:
    """La règle du sélecteur (SVLBHPorteCourante.portesAutorisees, svlbh-core ; portesAutorisees, canal.ts) appliquée par le
    serveur : le canal est une porte de list_portes() ; une proxy ne choisit que le segment B2C (DEC Patrick 04.09 : « Anne
    ne devrait voir ni z3, ni z4, ni z5 »). Le menu cache, le serveur ferme. Rôle illisible (None) = seul le B2C passe. Pur."""
    if not isinstance(portes, list):
        return False
    porte = next((p for p in portes if isinstance(p, dict) and str(p.get("id") or "").strip().lower() == canal), None)
    if porte is None:
        return False
    return porte.get("segment") == "B2C" or proxy is False


async def est_proxy(authorization: str | None) -> bool | None:
    """Le rôle de l'identité EFFECTIVE (fiche_role, comme l'écran : en « voir comme » Anne, la règle est la sienne), lu avec
    le jeton de la personne. True / False ; None si illisible."""
    identite = await _rpc_personne(authorization, "effective_svlbh_id", {})
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not isinstance(identite, str) or not identite or not supa_url or not supa_key:
        return None
    token = (authorization or "").split(" ", 1)[-1].strip()
    try:
        r = await _http().get(
            f"{supa_url}/rest/v1/fiche_role",
            params={"svlbh_id": f"eq.{identite.lower()}", "select": "role", "limit": 1},
            headers={"apikey": supa_key, "Authorization": f"Bearer {token}", **voir_comme.entete()},
            timeout=10,
        )
        if r.status_code != 200:
            return None
        lignes = r.json()
        return bool(lignes) and isinstance(lignes[0], dict) and lignes[0].get("role") == "proxy"
    except Exception:
        return None


async def canal_permis(authorization: str | None, canal: str) -> bool:
    """Le canal choisi par l'écran est-il une porte que cette personne peut choisir ? digisha_canaux() — list_portes() et,
    pour le propriétaire, z13 à z100 (pose 2026-11-30g) — et, hors B2C, son rôle, lus avec SON jeton. Toute panne = non : la
    base décide alors du canal (digisha_canal), le tour n'est jamais perdu."""
    portes = await _rpc_personne(authorization, "digisha_canaux", {})
    if porte_permise(portes, canal, proxy=None):          # porte B2C : ouverte à toutes, le rôle n'est pas lu
        return True
    if not porte_permise(portes, canal, proxy=False):     # pas une porte du sélecteur (ou catalogue illisible)
        return False
    return porte_permise(portes, canal, await est_proxy(authorization))


CANAL_PROPRIETAIRE = re.compile(r"z(?:[6-9]|[1-9]\d|100)")


def canal_reserve(canal: str | None) -> bool:
    """z6 à z100 : réservés au propriétaire (DEC Patrick 21.10.2026, « Canaux a) » ; étendu de z12 à z100 le 30.11.2026,
    pose 2026-11-30g). z1 à z5 ne changent pas. Pur."""
    return bool(canal) and CANAL_PROPRIETAIRE.fullmatch(canal) is not None


async def canal_digisha(authorization: str | None, moi: str | None, sur_soi: bool,
                        choisi: str | None = None, stx: str | None = None) -> str:
    """Le canal où la conversation a lieu — d'abord celui que l'écran a choisi, s'il est recevable (canal_choisi,
    17.10.2026) et permis (canal_permis : une porte du sélecteur, B2C seul pour une proxy ; z6–z12 au propriétaire
    seul, is_owner_st6 lu avec SON jeton, 21.10.2026) ; sinon lu en base
    (digisha_canal, migration 2026-10-16j) : le canal posé par Patrick pour la
    praticienne (Anne z2, Giulia z3, Cornelia z4, Patrick z12 — « pour moi z5, z6, z8 et z9 qui vont dans mon user …
    dans le canal z12 », 16.10.2026), sinon z1 sur soi (« tu discutes avec ton âme »), sinon le canal de la
    praticienne, sinon z2. Panne = le même calcul ici, sans la table."""
    voulu = canal_choisi(choisi, stx)
    if canal_reserve(voulu) and await _rpc_personne(authorization, "is_owner_st6", {}) is not True:
        voulu = None          # z6–z12 choisi par une autre personne (ou propriété illisible) : ignoré, la base décide
    if voulu and await canal_permis(authorization, voulu):
        return voulu
    if choisi and (choisi or "").strip():
        # Un choix de l'écran écarté : le tour part sur le canal de la base. Avant le 30.11.2026, ce repli ne laissait aucune
        # trace (z94 choisi dans Clé électro serait reparti en z12 sans que rien ne le dise).
        log.warning("digisha — canal choisi %r écarté (stade %r) : la base décide", choisi, stx)
    canal = await _rpc_personne(authorization, "digisha_canal", {"p_svlbh": moi, "p_sur_soi": sur_soi}) if moi else None
    if isinstance(canal, str) and re.fullmatch(r"z\d+", canal):
        return canal
    return "z1" if sur_soi else "z2"


DECODAGE_MAX_CAR = 12_000


async def fetch_decodage(authorization: str | None, decodage_id: str | None) -> dict | None:
    """Le décodage poursuivi, lu avec le jeton de la PERSONNE (policy dec_v0_read_own_or_shared : le sien ou partagé avec
    elle). None si absent, mal formé, refusé ou en panne — DiGiSha répond alors sans lui."""
    did = (decodage_id or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", did):
        return None
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not token or not supa_url or not supa_key:
        return None
    try:
        r = await _http().get(
            f"{supa_url}/rest/v1/decodages_v0",
            params={"id": f"eq.{did}", "select": "id,menu,provenance,consultante_label,is_self_care,created_at,payload"},
            headers={"apikey": supa_key, "Authorization": f"Bearer {token}", **voir_comme.entete()},
            timeout=10,
        )
        rows = r.json() if r.status_code == 200 else None
        return rows[0] if rows else None
    except Exception as exc:
        log.warning("digisha — décodage %s illisible : %r", did[:8], exc)
        return None


def bloc_decodage(d: dict | None) -> str:
    """Le décodage, tel qu'enregistré, en tête de l'échange."""
    if not d:
        return ""
    quand = str(d.get("created_at") or "")[:10]
    try:
        quand = datetime.fromisoformat(quand).strftime("%d.%m.%Y")
    except ValueError:
        pass
    pour = "auto-soin" if d.get("is_self_care") else (d.get("consultante_label") or "")
    contenu = json.dumps(d.get("payload") or {}, ensure_ascii=False)
    if len(contenu) > DECODAGE_MAX_CAR:
        contenu = contenu[:DECODAGE_MAX_CAR] + " …(tronqué)"
    return ("## Le soin décodé que la personne poursuit\n"
            f"« {d.get('menu') or 'Décodage'} » du {quand}" + (f" — {pour}" if pour else "")
            + (f" (outil : {d.get('provenance')})" if d.get("provenance") else "") + ".\n"
            # 14.12.2026 : le soin repris vient aussi du bouton « EnePar » de la Clé électro (carte 990fb745), pas seulement du QR.
            "Elle reprend ce décodage pour le poursuivre avec toi (elle a scanné son QR, ou l'a touché dans « EnePar »). "
            "Pars de ce qu'il contient : nomme où il en "
            "est, ne lui redemande pas ce qui y est déjà mesuré. Le contenu, tel qu'enregistré :\n\n" + donnees_de_tiers("decodage", contenu))


def ajouter_au_systeme(payload: dict, texte: str) -> None:
    if not texte:
        return
    systeme = payload.get("system")
    blocs = [{"type": "text", "text": systeme}] if isinstance(systeme, str) else list(systeme or [])
    payload["system"] = blocs + [{"type": "text", "text": texte}]


def ajouter_du_tour(payload: dict, texte: str) -> None:
    """Comme ajouter_au_systeme, pour ce qui change à chaque tour (l'heure, les impasses) : le bloc va dans le dernier
    message (ranger_pour_cache) et ne casse pas le cache de la consigne."""
    if not texte:
        return
    systeme = payload.get("system")
    blocs = [{"type": "text", "text": systeme}] if isinstance(systeme, str) else list(systeme or [])
    payload["system"] = blocs + [du_tour(texte)]


async def cadres_de_seance(payload: dict, authorization: str | None, auteur: str | None, consultante: str | None) -> bool:
    """L'heure pour toutes ; pour le propriétaire, ses mots codes « Impasse » et « Compte-rendu », et les chemins qu'il a
    fermés. → propriétaire ?"""
    ajouter_du_tour(payload, heure_cadre(heure_zurich()))
    proprio = await _rpc_personne(authorization, "is_owner_st6", {}) is True
    if proprio:
        fermes = await impasses_de(_rpc_service, auteur, consultante)
        ajouter_du_tour(payload, IMPASSE_CADRE + COMPTE_RENDU_CADRE + (("\n" + fermes) if fermes else ""))
    return proprio


async def garder_impasses(text: str, body, proprio: bool, auteur: str | None, consultante: str | None) -> str:
    """Retire les lignes ⟦Impasse : …⟧ ; pour le propriétaire, garde l'impasse — même si la ligne manque et que le mot y est."""
    text, dites = extraire_impasse(text)
    question = derniere_question(body)
    if proprio and not dites and dit_impasse(question):
        dites = [impasse_de_secours(question, reponse_precedente(body))]
    if proprio and dites:
        sorties = await noter_impasses(_rpc_service, dites, auteur, consultante, question)
        log.info("digisha — impasse %s → %s", [c for c, _ in dites], sorties)
        digisha_non_garde.noter_ecritures("impasse", digisha_non_garde.MOTIF_IMPASSE, sorties)
    return sans_heure_en_tete(text)


FIL_REPRISE_CADRE = (
    "## Ton fil DiGiSha — ce qui s'est déjà dit (reprise)\n"
    "Ce sont les derniers tours déposés dans le fil pour cette personne et ce canal. Si la conversation "
    "reprend, pars de là : ne redemande pas ce qui est déjà posé, nomme où on s'était arrêtées.\n\n"
)


async def fil_digisha_reprise(authorization: str | None, consultante_id: str | None, canal: str | None) -> str:
    """Les dernières sections DiGiSha de cette fiche et de ce canal, pour reprendre là où on s'était arrêtées
    (migration 2026-10-16g, digisha_fil_reprendre ; les droits sont ceux du fil). Sans fiche (None) : la fiche
    « soi » de la personne, comme pour le dépôt (migration 2026-10-17g). Vide si rien ou refusé."""
    rows = await _rpc_personne(authorization, "digisha_fil_reprendre",
                               {"p_consultante": consultante_id or None, "p_canal": canal, "p_max_car": 12000})
    if not rows:
        return ""
    return "\n\n".join(f"**{r.get('titre')}** ({r.get('jour')})\n{r.get('corps')}" for r in rows)


CONTEXTE_CADRE = (
    "## Ce que tu sais d'elle — tout ce qui a été décodé et discuté pour elle\n"
    "Les décodages posés sur sa fiche, ses dernières discussions, ses séances DiGiSha. C'est ta base : ce qui y est posé fait "
    "foi, tu le cites tel quel au lieu de le paraphraser, tu ne redemandes pas ce qui y est déjà mesuré, tu relies ce qu'elle "
    "apporte à ce qui y est décodé. Ce qui n'y est pas et qu'elle n'a pas mesuré, tu ne l'inventes pas.\n\n"
)


async def contexte_personne(authorization: str | None, consultante_id: str | None, canal: str | None,
                            qui: str | None = None) -> str:
    """Ce que DiGiSha sait de la personne (migration 2026-10-19b, digisha_contexte ; carte c4b0a17e) : ses jours de fil, ses
    séances DiGiSha et les décodages posés sur sa fiche par une autre personne, les relances de DiGiSha retirées
    (routers/digisha_contexte.py). Tant que la fonction manque en base : l'ancienne reprise du canal, relances retirées."""
    rows = await _rpc_personne(authorization, "digisha_contexte",
                               {"p_consultante": consultante_id or None, "p_max_digisha": MAX_DIGISHA_BASE}, timeout=15)
    if isinstance(rows, list):
        # 13.11.2026 (fiche 3ce90fd5) : la page du jour arrive entière ; quand elle dépasse son budget, son début est
        # résumé par blocs (une fois chacun) et la suite reste mot pour mot, au lieu de n'en garder que la fin.
        api_key = os.environ.get("ANTHROPIC_API_KEY", "")
        if api_key:
            async def cout(data: dict) -> None:
                await journaliser_cout("render-resume-reprise", "reprise", RESUME_PAGE_MODEL, data, svlbh_id=qui)

            async def resumer(texte: str) -> str | None:
                return await resumer_texte(_http(), api_key, texte, cout=cout)
            rows = await resumer_debuts(rows, resumer)
        return mettre_en_forme(rows)
    return sans_relances(await fil_digisha_reprise(authorization, consultante_id, canal))


async def fil_digisha_deposer(authorization: str | None, consultante_id: str | None, canal: str,
                              question: str, reponse: str, mode: str, pour_elle: bool = False) -> str | None:
    """Dépose le tour dans le fil (migration 2026-10-16g, digisha_fil_deposer) : la conversation survit, tour après
    tour, dans la séance DiGiSha du jour et du canal. Jamais bloquant — mais plus jamais muet : un tour qui n'est pas
    déposé se dit dans la réponse (digisha_non_garde, carte ac79ce6b)."""
    if consultante_id and mode != "formation_m1" and not pour_elle:
        # « À propos de » une autre fiche (accompagnement, mode « fil ») : c'est une RELECTURE — elle se dépose chez celle qui
        # relit, jamais dans le fil de la personne relue (migration 2026-10-17k ; sur sa propre fiche, le dépôt d'avant).
        depot = "digisha_relecture_deposer"
        r = await _rpc_personne(authorization, depot,
                                {"p_sujet": consultante_id, "p_canal": canal, "p_question": question,
                                 "p_reponse": reponse, "p_mode": mode}, timeout=15)
    else:
        depot = "digisha_fil_deposer"
        r = await _rpc_personne(authorization, depot,
                                {"p_consultante": consultante_id or None, "p_canal": canal, "p_question": question,
                                 "p_reponse": reponse, "p_mode": mode}, timeout=15)
    if isinstance(r, str):
        return r
    digisha_non_garde.tour_non_depose(depot, question)
    return None


PIECES_SEAU = "digisha-pieces"
PIECES_EXT = {"image/jpeg": "jpg", "image/png": "png", "image/gif": "gif", "image/webp": "webp", "application/pdf": "pdf"}


async def ranger_pieces(session_id: str | None, contenu) -> int:
    """Les photos et PDF du tour, gardés (fiche c51ff989, migration 2026-10-17q) : chaque pièce part dans le seau privé
    « digisha-pieces » sous <séance>/<uuid>.<ext> (lisible par qui lit la séance), puis sa référence s'ajoute à la page du jour
    (payload.digisha.pieces). Patrick, 17.10 : « j'ai joint des images depuis android que je ne vois pas sur mac ». Jamais bloquant."""
    if not session_id or not isinstance(contenu, list):
        return 0
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not supa_url or not supa_key:
        return 0
    heure = datetime.now(ZoneInfo("Europe/Zurich")).strftime("%Hh%M")
    gardees = []
    for b in contenu:
        b = b.model_dump() if hasattr(b, "model_dump") else b
        if not isinstance(b, dict) or b.get("type") not in ("image", "document"):
            continue
        src = b.get("source") or {}
        mt = src.get("media_type")
        if mt not in PIECES_EXT or not src.get("data"):
            continue
        chemin = f"{session_id}/{uuid.uuid4()}.{PIECES_EXT[mt]}"
        try:
            r = await _http().post(f"{supa_url}/storage/v1/object/{PIECES_SEAU}/{chemin}", content=base64.b64decode(src["data"]),
                                   headers={"apikey": supa_key, "Authorization": f"Bearer {supa_key}", "Content-Type": mt},
                                   timeout=30)
            if r.status_code not in (200, 201):
                log.warning("digisha — pièce non gardée HTTP %s : %s", r.status_code, extrait_journal(r.text))
                continue
        except Exception as exc:
            log.warning("digisha — pièce non gardée : %r", exc)
            continue
        gardees.append({"heure": heure, "genre": "photo" if b["type"] == "image" else "document", "chemin": chemin,
                        "media_type": mt, "titre": b.get("title")})
    if gardees and not await _rpc_service("digisha_page_pieces_ajouter", {"p_session": session_id, "p_pieces": gardees}):
        # Dans le seau mais sur aucune page (la base n'a pas répondu, ou n'a trouvé aucune page à compléter) : personne
        # ne les reverra — elles ne comptent pas comme gardées.
        log.warning("digisha — %d pièce(s) envoyée(s) mais rattachée(s) à aucune page, séance %s", len(gardees), session_id[:8])
        return 0
    return len(gardees)


async def deposer_illustrations(session_id: str | None, pieces: list[dict]) -> int | None:
    """Les illustrations du tour rejoignent les pièces de la page du jour, avec role « digisha » : à la relecture, l'app les
    rattache à la bulle de DiGiSha qui porte la marque « [illustration : terme] » (migration 2026-11-04c). Jamais bloquant."""
    if not session_id or not pieces:
        return None
    return await _rpc_service("digisha_page_pieces_ajouter",
                              {"p_session": session_id, "p_pieces": [dict(p, role="digisha") for p in pieces]})


async def garder_pieces_et_illustrations(seance: str | None, body, illus: list[dict], suivi: digisha_non_garde.Suivi) -> None:
    """Après le dépôt du tour : ses pièces jointes puis les images du lexique rejoignent la page. Ce qui n'y arrive pas
    alors que le tour, lui, est gardé se dit dans la réponse (carte ac79ce6b) ; sans séance, c'est le tour qui le dit."""
    jointes = pieces_du_dernier(body)
    if jointes:
        n_gardees = await ranger_pieces(seance, body.messages[-1].content)
        log.info("digisha — pieces_gardees=%d seance=%s", n_gardees, (seance or "∅")[:8])
        if seance and n_gardees < jointes:
            suivi.noter("pieces", digisha_non_garde.motif_pieces(jointes - n_gardees, jointes))
    rattachees = await deposer_illustrations(seance, illus)
    if seance and illus and not rattachees:
        suivi.noter("illustrations", digisha_non_garde.MOTIF_ILLUSTRATIONS)


async def signer_service(seau: str, chemin: str, secondes: int) -> str | None:
    """Un lien temporaire vers un fichier d'un seau privé, signé avec la clé de SERVICE. None sur panne (jamais bloquant)."""
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not supa_url or not supa_key:
        return None
    try:
        r = await _http().post(f"{supa_url}/storage/v1/object/sign/{seau}/{chemin}", json={"expiresIn": secondes},
                               headers={"apikey": supa_key, "Authorization": f"Bearer {supa_key}"}, timeout=10)
        if r.status_code != 200:
            log.warning("digisha — lien %s/%s HTTP %s : %s", seau, chemin[:12], r.status_code, extrait_journal(r.text))
            return None
        lien = (r.json() or {}).get("signedURL") or ""
        return f"{supa_url}/storage/v1{lien}" if lien.startswith("/") else (lien or None)
    except Exception as exc:
        log.warning("digisha — lien %s/%s en erreur : %r", seau, chemin[:12], exc)
        return None


def outils_video(videos: "digisha_videos.Recherche", stade: int) -> dict:
    """L'outil chercher_video (13.12.2026, DEC Patrick : au plus 5 vidéos de la Vidéothèque par réponse), dès VIDEO_STADE."""
    if stade < digisha_videos.VIDEO_STADE:
        return {}

    async def chercher(entree: dict) -> str:
        return await videos.chercher(str((entree or {}).get("requete") or ""))
    return {digisha_videos.OUTIL_NOM: (digisha_videos.OUTIL, chercher)}


async def videos_du_tour(text: str, videos: "digisha_videos.Recherche") -> tuple[str, list[dict]]:
    """Retire les lignes ⟦Vidéo : …⟧ et rend les vidéos désignées (parmi celles que la recherche a rendues) en pièces."""
    text, choix = digisha_videos.extraire(text)
    if not choix:
        return text, []
    vids = await digisha_videos.pieces(choix, videos, signer_service, heure_zurich())
    log.info("digisha — vidéos %s (recherches %s) → %d pièce(s)", [c["code"] for c in choix], videos.requetes, len(vids))
    return text, vids


async def videos_montrees(text: str, montrer: list[str], stade: int, videos: "digisha_videos.Recherche") -> tuple[str, list[dict]]:
    """Les vidéos que Patrick a choisies pour les savoirs désignés par ⟦Montrer⟧ (16.12.2026, pose 2026-12-16a, carte
    c9242775), puis celles que DiGiSha a désignées seule (⟦Vidéo⟧) : cinq au plus par réponse, les siennes d'abord."""
    text, vids = await videos_du_tour(text, videos)
    choisies = videos_des_savoirs(montrer, stade, digisha_videos.MAX_VIDEOS) if montrer else []
    if not choisies:
        return text, vids
    des_savoirs = await digisha_videos.pieces_choisies(choisies, videos, signer_service, heure_zurich())
    log.info("digisha — vidéos des savoirs %s → %d pièce(s)", montrer, len(des_savoirs))
    return text, digisha_videos.fusion(des_savoirs, vids)


CHAMPS_JOINTE = "select=video_id,titre,nom_origine,resume,duree_s,langue_detectee,segments,chemin_video"


async def joindre_video(body, ident: dict | None, raw_messages: list[dict]) -> dict | None:
    """La vidéo jointe par la personne à son dernier message (16.12.2026, carte e812f1cb ; dès ST3) : vérifiée AVANT tout
    appel au modèle (403 sous ST3, 422 inconnue, pas déposée ou extrait hors de la vidéo), puis son titre, son résumé et ce
    qui s'y dit, minuté, rejoignent le dernier tour envoyé au modèle — pas la question gardée dans la page, qui reçoit
    seulement « [vidéo : <titre>] ». None sans vidéo jointe."""
    vj = getattr(body, "video_jointe", None)
    if vj is None:
        return None
    def refus(code: int, detail: str):
        raise HTTPException(status_code=code, detail=detail)
    if stade_de((ident or {}).get("stx")) < digisha_videos.STADE_JOINTE:
        refus(status.HTTP_403_FORBIDDEN, "joindre une vidéo de la Vidéothèque s'ouvre dès ST3")
    if not raw_messages or raw_messages[-1].get("role") != "user":
        refus(status.HTTP_422_UNPROCESSABLE_ENTITY, "la vidéo accompagne le dernier message de la personne")
    if vj.video_id:
        lues = await _lire_service(f"video_index?{CHAMPS_JOINTE}&video_id=eq.{vj.video_id.lower()}&limit=1")
    else:      # le code = les 8 premiers caractères de l'uuid
        c = vj.code.lower()
        lues = await _lire_service(f"video_index?{CHAMPS_JOINTE}&video_id=gte.{c}-0000-0000-0000-000000000000"
                                   f"&video_id=lte.{c}-ffff-ffff-ffff-ffffffffffff&limit=2")
    if not isinstance(lues, list):
        refus(status.HTTP_502_BAD_GATEWAY, "la Vidéothèque n'a pas répondu")
    if not lues:
        refus(status.HTTP_422_UNPROCESSABLE_ENTITY, f"vidéo inconnue de la Vidéothèque : {vj.video_id or vj.code}")
    if len(lues) > 1:
        refus(status.HTTP_422_UNPROCESSABLE_ENTITY, f"le code {vj.code} désigne plusieurs vidéos : envoie son video_id")
    v = lues[0]
    if not v.get("chemin_video"):
        refus(status.HTTP_422_UNPROCESSABLE_ENTITY,
              f"vidéo pas encore déposée : {v.get('titre') or v.get('video_id')} (le dépôt se fait la nuit)")
    duree = v.get("duree_s")
    if vj.fin_s is not None and isinstance(duree, (int, float)) and vj.fin_s > math.ceil(duree):
        refus(status.HTTP_422_UNPROCESSABLE_ENTITY,
              f"extrait hors de la vidéo : fin à {digisha_videos.mmss(vj.fin_s)} pour une vidéo de {digisha_videos.mmss(duree)}")
    raw_messages[-1]["content"] = digisha_videos.avec_jointe(raw_messages[-1].get("content"),
                                                             digisha_videos.texte_jointe(v, vj.debut_s, vj.fin_s))
    log.info("digisha — vidéo jointe %s extrait %s-%s", digisha_videos.code(v["video_id"]), vj.debut_s, vj.fin_s)
    return {"video": v, "debut_s": vj.debut_s, "fin_s": vj.fin_s}


def titre_jointe(jointe: dict) -> str:
    v = jointe["video"]
    return v.get("titre") or v.get("nom_origine") or "Vidéo"


def question_du_tour(body, jointe: dict | None) -> str:
    """La question gardée dans la page : son texte, et « [vidéo : <titre>] » en dernière ligne quand elle joint une vidéo —
    l'app y rattache la pièce à la relecture."""
    q = derniere_question(body)
    return q if not jointe else (q.rstrip() + "\n" if q.strip() else "") + f"[vidéo : {titre_jointe(jointe)}]"


async def piece_de_jointe(jointe: dict | None) -> dict | None:
    """La pièce « video » de la vidéo jointe, de la forme de celles de chercher_video (lien signé 7 jours), sans vibration ;
    l'app la montre dans la bulle de la personne."""
    if not jointe:
        return None
    v = jointe["video"]
    url = await signer_service(digisha_videos.SEAU, v["chemin_video"], digisha_videos.DUREE_LIEN)
    return {"heure": heure_zurich(), "genre": "video", "seau": digisha_videos.SEAU, "chemin": v["chemin_video"],
            "media_type": "video/mp4", "titre": titre_jointe(jointe), "url": url, "video_id": v["video_id"],
            "debut_s": jointe["debut_s"], "fin_s": jointe["fin_s"]}


async def garder_jointe(seance: str | None, piece: dict | None, suivi: digisha_non_garde.Suivi) -> None:
    """La vidéo jointe rejoint la page du jour SANS role : du côté de la personne, comme ses photos."""
    if not seance or not piece:
        return
    if not await _rpc_service("digisha_page_pieces_ajouter", {"p_session": seance, "p_pieces": [piece]}):
        suivi.noter("pieces", digisha_non_garde.motif_pieces(1, 1))


def heure_zurich() -> str:
    return datetime.now(ZoneInfo("Europe/Zurich")).strftime("%Hh%M")


async def _lire_service(chemin: str, timeout: int = 10):
    """Une lecture REST avec la clé de SERVICE (`chemin` = « table?select=…&… »). None sur panne."""
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not supa_url or not supa_key:
        return None
    try:
        r = await _http().get(f"{supa_url}/rest/v1/{chemin}",
                              headers={"apikey": supa_key, "Authorization": f"Bearer {supa_key}"}, timeout=timeout)
        if r.status_code != 200:
            log.warning("digisha — lecture service %s HTTP %s : %s", chemin.split("?")[0], r.status_code, extrait_journal(r.text))
            return None
        return r.json()
    except Exception as exc:
        log.warning("digisha — lecture service %s en erreur : %r", chemin.split("?")[0], exc)
        return None


async def _inserer_service(table: str, ligne: dict, timeout: int = 10) -> str | None:
    """Une insertion avec la clé de SERVICE. None = écrite ; sinon le motif du refus (jamais levé : l'appelant décide)."""
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not supa_url or not supa_key:
        return "DIGISHA_SUPABASE_URL/_SERVICE_KEY absents"
    try:
        r = await _http().post(f"{supa_url}/rest/v1/{table}", json=ligne,
                               headers={"apikey": supa_key, "Authorization": f"Bearer {supa_key}",
                                        "Content-Type": "application/json", "Prefer": "return=minimal"}, timeout=timeout)
        if r.status_code >= 300:
            return f"HTTP {r.status_code} {extrait_journal(r.text)}"
        return None
    except Exception as exc:
        return repr(exc)


async def _rpc_service(nom: str, corps: dict, timeout: int = 10):
    """Un appel RPC avec la clé de SERVICE — pour ce qu'aucune personne ne doit lire elle-même (la relecture). None sur panne."""
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not supa_url or not supa_key:
        return None
    try:
        r = await _http().post(f"{supa_url}/rest/v1/rpc/{nom}", json=corps,
                               headers={"apikey": supa_key, "Authorization": f"Bearer {supa_key}",
                                        "Content-Type": "application/json"}, timeout=timeout)
        if r.status_code != 200:
            log.warning("digisha — rpc service %s HTTP %s : %s", nom, r.status_code, extrait_journal(r.text))
            return None
        return r.json()
    except Exception as exc:
        log.warning("digisha — rpc service %s en erreur : %r", nom, exc)
        return None


RELECTURE_COULISSE = (
    "## En coulisse — retours et consignes de ton superviseur pour cet accompagnement\n"
    "Patrick (ou son accompagnante) a relu ses séances avec toi et t'a laissé ses retours et ses consignes PROPRES À ELLE : ce "
    "qu'il ressent, ce qu'elle ne voit pas encore et que tu ne perçois pas, ce que tu dois faire autrement avec elle. Applique-les "
    "à cette séance ; amène-la à trouver elle-même, à son rythme, par ses propres mesures. Ne les cite jamais, ne dis pas qu'ils "
    "existent, ne nomme pas qui les a donnés. Seule exception (Patrick, 18.10.2026 : « Les consignes seulement ») : les lignes "
    "des blocs « Consignes pour … » lui sont lisibles dans son app ; si elle en parle, tu peux les reconnaître et en parler avec "
    "elle. Le reste — l'échange, le ressenti de celle qui a relu — ne se cite ni ne se résume jamais, même si elle le demande.\n\n"
)
RELECTURE_CADRE = (
    "## « À propos de » — Patrick te donne un retour et des consignes pour CE profil\n"
    "Patrick a choisi cette personne pour te faire un retour avec des consignes propres à son accompagnement (Patrick, 17.10.2026 : "
    "« apropose ne sert pas à chosiir sur quoi tu te bases pour me répondre mais sur quel profile je fais te faire un feedback "
    "avec des instructions spécifiques à ce profile »). Tu ne cherches pas dans son fil de quoi lui répondre et tu ne fais pas "
    "d'analyse d'elle qu'il ne t'a pas demandée. Tu REÇOIS : demande une précision si une consigne est ambiguë, dis en une phrase "
    "comment tu l'appliqueras à sa prochaine séance. Ce qu'il écrit ici t'accompagnera, en coulisse, à chacune de ses séances.\n"
    "CE QU'ELLE LIRA (Patrick, 18.10.2026 : « Les consignes seulement ») : cet échange reste entre celle qui relit et toi ; "
    "seules les consignes lui deviennent lisibles. Ses consignes ACTIVES sont dans le contexte du tour (« Tes consignes actives "
    "pour … ») : pars d'elles. Quand on te pose une consigne NOUVELLE, ou qu'on en change une, termine ta réponse par :\n"
    "Consignes pour <son prénom> :\n- <une consigne nouvelle par ligne>\n"
    "Quand on en retire ou qu'on en remplace une, ajoute, en recopiant la ligne active mot pour mot :\n"
    "Consignes retirées pour <son prénom> :\n- <la consigne retirée>\n"
    "Écris chaque consigne nouvelle pour qu'ELLE puisse la recevoir : ce que tu feras autrement avec elle, sans jugement sur "
    "elle ni détail de cet échange. Ne recopie pas les consignes actives qui ne changent pas. Aucun bloc si rien ne change.\n\n"
)


def _plat(t: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", t or "") if unicodedata.category(c) != "Mn").casefold().strip()


_TETE = re.compile(r"^[#>*_\s]*consignes?\s+(retir[ée]es?\s+)?pour\s+(.+?)\s*:?[*_\s]*:?\s*$", re.I)
_PUCE = re.compile(r"^\s*(?:[-•*–—‑]|\d+[.)])\s+(.+?)\s*$")


def decoder_pour_elle(body) -> bool:
    """« À propos de X » en mode décodage POUR elle (et non relecture réservée), 18.10.2026."""
    return bool(getattr(body, "fil_consultante_id", None)) and (getattr(body, "a_propos", None) or "").strip().lower() in ("decodage", "décodage")


def consignes_du_texte(texte: str, prenom: str | None = None) -> tuple[list[str], list[str]]:
    """(nouvelles, retirées) des blocs « Consignes pour <prénom> : » et « Consignes retirées pour <prénom> : » d'une réponse
    « à propos de » (2026-10-18f). Un bloc adressé à un autre prénom est ignoré ; deux blocs de même sorte = rien (ambigu)."""
    blocs: dict[str, list[list[str]]] = {"nouvelles": [], "retirees": []}
    courant = None
    for l in (texte or "").replace("\r\n", "\n").split("\n"):
        m = _TETE.match(l)
        if m:
            nom = _plat(re.sub(r"[*_]", "", m.group(2)))
            courant = None
            if prenom and nom.split()[0:1] == _plat(prenom).split()[0:1]:
                courant = blocs["retirees" if m.group(1) else "nouvelles"]
                courant.append([])
            continue
        if courant is None:
            continue
        p = _PUCE.match(l)
        if p:
            courant[-1].append(p.group(1))
        elif l.strip() and l[:1] in (" ", "\t") and courant[-1]:
            courant[-1][-1] += " " + l.strip()               # suite d'une ligne coupée
        elif l.strip():
            courant = None
    def propres(listes):
        if len(listes) != 1:
            return []
        out = []
        for t in listes[0]:
            t = re.sub(r"(\*\*|__|\*|_)", "", t).strip()
            if len(t) >= 3 and not t.endswith("?"):
                out.append(t[:600])
        return out[:12]
    return propres(blocs["nouvelles"]), propres(blocs["retirees"])


def consignes_annoncees(texte: str) -> bool:
    """La réponse porte-t-elle un bloc « Consignes [retirées] pour … : » suivi d'une ligne à puce, quel que soit le prénom ?
    Sert quand le prénom de la fiche n'a pas pu être lu : le bloc ne peut pas être posé, et cela doit se dire. Pur."""
    lignes = (texte or "").replace("\r\n", "\n").split("\n")
    for i, l in enumerate(lignes):
        if _TETE.match(l) and _PUCE.match(next((x for x in lignes[i + 1:] if x.strip()), "")):
            return True
    return False


RELECTURE_PRECEDENTES = (
    "## Tes relectures précédentes de cette personne\n"
    "Ce que tu as déjà posé en relisant ses décodages ; pars de là, ne le redemande pas.\n\n"
)
RELECTURE_SEANCES = (
    "## Ses séances DiGiSha — ce qu'elle a décodé (la relecture porte sur ces tours)\n"
    "Les derniers tours de ses séances, tous canaux. Celle qui te parle les relit pour y poser ce qu'elle ressent : "
    "aide-la à situer chaque ressenti dans ce qui a été décodé (date, heure, mesure).\n\n"
)


DECODAGE_POUR_CADRE = (
    "## « À propos de » — un décodage POUR elle\n"
    "Celle qui te parle (sa praticienne, ou Patrick) décode POUR cette personne : c'est ELLE le sujet, la fiche est la sienne. "
    "Accompagne ce décodage comme une séance — mesures, lignées, canal — en t'appuyant sur ses séances ci-dessous. Ce qui "
    "s'écrit ici va dans SES pages DiGiSha et elle le lira : écris pour qu'elle puisse le recevoir, sans jugement sur elle et "
    "sans rien de ce que la praticienne garde pour elle (ce qui est réservé passe par une relecture, pas ici).\n\n"
)
# 19.12.2026 (digisha) : Patrick, « Etrier Renata et Etrier Ranata sont des ST0 qui ne sont pas distribués et donc je suis
# le seul relecteur » — DiGiSha écrivait à la fiche (« je n'ai pas de séance de toi ») et taisait les prénoms qu'il nomme.
DECODAGE_PATRICK_SEUL_CADRE = (
    "## « À propos de » — un décodage pour une fiche que Patrick seul lit\n"
    "Patrick décode pour cette fiche. Elle n'est distribuée à personne : il en est le seul lecteur (Patrick, 19.12.2026). "
    "Accompagne ce décodage comme une séance — mesures, lignées, canal — en t'appuyant sur ses séances ci-dessous ; ce qui "
    "s'écrit ici va dans les pages de la fiche. Tu écris à Patrick, pas à la fiche : jamais « toi » pour elle, jamais « si "
    "tu as mesuré de ton côté ». Nomme qui il nomme — les personnes, leurs prénoms, ce qui les relie.\n\n"
)
SES_SEANCES_CADRE = (
    "## Ses séances DiGiSha — ce qui a déjà été décodé pour elle\n"
    "Les derniers tours de ses pages, tous canaux : pars de là, ne redemande pas ce qui est déjà posé.\n\n"
)


# 19.12.2026 (digisha) : le 19.12 à 07h34, Patrick écrit « SAVOIR » ; DiGiSha répond « Une fois que tu me le donnes, je
# l'inscris sous ce titre » — elle n'a aucun moyen de le faire (aucun outil n'enregistre un savoir). Seule la feuille Savoir
# de l'app l'enregistre (POST /digisha/suite/enregistrer, Patrick seul).
RANGER_SAVOIR_CADRE = (
    "## Ranger un savoir\n"
    "Tu n'enregistres pas de savoir toi-même : aucun de tes outils ne le fait. Quand Patrick écrit un message qui commence "
    "par « SAVOIR » en majuscules, le serveur le garde lui-même comme savoir, mot pour mot, avec ses schémas synoptiques "
    "s'il porte des points d'acupression, des méridiens ou des chaînes écrites avec des flèches (Patrick, 19.12.2026 : "
    "« chaque fois que dans la base Il y a du savoir masjuscule comme ceci : c'est conservé comme du savoir »). Tu reprends "
    "son texte tel qu'il l'a posé et tu lui proposes un titre, sur une ligne « Titre possible : **<le titre>** » : le serveur "
    "le prend. Tu ne dis ni qu'il est gardé ni qu'il le sera : le serveur l'écrit lui-même sous ta réponse, une fois fait. "
    "Un savoir écrit autrement (« savoir » en minuscules, ou au milieu d'un message) n'est pas gardé : celui-là, Patrick le "
    "garde en choisissant ses bulles dans la feuille Savoir de son app. Seul Patrick enregistre un savoir."
)

SAVOIR_CADRE = (
    "## Savoir du Cercle — décodages déjà posés ailleurs, sans les noms\n"
    "Des décodages radiesthésiques réellement posés dans le Cercle (fils et séances), gardés tels quels, sans les noms. "
    "Sers-t'en comme d'un savoir : relations déjà vues, mesures, enchaînements, explications. Ce n'est PAS l'histoire de la "
    "personne qui te parle : ne le lui attribue jamais, ne dis pas d'où ça vient, ne cite pas ces fiches comme des cas.\n"
    "Chaque extrait est le décodage d'UNE personne, un jour donné. Ce qu'elle a mesuré peut t'éclairer ; ce qu'elle a "
    "compris, ressenti ou reçu (« je le comprends comme… », « reçu comme un soutien ») est SA lecture, pas une doctrine. "
    "N'en tire jamais une règle ni un sens général : n'écris pas « dans le Cercle, quand X apparaît, on le lit comme… », "
    "« ce nom revient comme… », « cela signifie… ». Le sens d'un nom, d'une image ou d'un signe pour la personne qui te "
    "parle se mesure chez elle, maintenant ; s'il n'est pas dans le lexique de Patrick, dis que tu ne le sais pas.\n\n"
)


async def savoir_pour(question: str, exclure_fiche: str | None = None, exclure_svlbh: str | None = None) -> str:
    """Les fiches de savoir proches de la question (migration 2026-10-17n), jamais celles de la personne elle-même ; clé de service."""
    if not (question or "").strip():
        return ""
    r = await _rpc_service("digisha_savoir_chercher", {"p_question": question[:2000], "p_exclure": exclure_fiche or None,
                                                       "p_exclure_svlbh": exclure_svlbh or None, "p_limite": 6, "p_max_car": 6000})
    return r if isinstance(r, str) else ""


async def relecture_pour(sujet: str | None = None, svlbh: str | None = None, auteur: str | None = None) -> str:
    """Les relectures récentes d'une personne (fiche, ou personne par sa fiche « soi »), lues par la clé de service."""
    if not sujet and not svlbh:
        return ""
    corps = {"p_sujet": sujet or None, "p_svlbh": svlbh or None, "p_max_car": 8000}
    if auteur:
        corps["p_auteur"] = auteur                           # 18f : une relectrice ne relit que SES relectures
    r = await _rpc_service("digisha_relecture_pour", corps)
    return r if isinstance(r, str) else ""


async def peut_relire(authorization: str | None, sujet: str | None) -> bool:
    """« À propos de X » : l'appelante peut-elle relire X ? Même porte que le dépôt (digisha_relecture_deposer) —
    propriétaire, ou X dans fils_lisibles() — lue avec SON jeton, parce que relecture_pour lit par la clé de service.
    Toute panne = non (fiche 62afe053, audit de sécurité du 17.10.2026)."""
    if not sujet:
        return False
    if await _rpc_personne(authorization, "is_owner_st6", {}) is True:
        return True
    r = await _rpc_personne(authorization, "fils_lisibles", {})
    if not isinstance(r, list):
        return False
    ids = {str(x if not isinstance(x, dict) else next(iter(x.values()), "")).lower() for x in r}
    return str(sujet).lower() in ids


async def decodage_lu_par_patrick_seul(body, ident: dict | None, authorization: str | None) -> bool:
    """Le décodage POUR une seule fiche : est-ce une ST0 que Patrick est seul à lire (digisha_plusieurs.lue_par_patrick_seul) ?
    Seulement pour Patrick lui-même, hors « voir comme ». Toute panne = non : la consigne d'avant s'applique."""
    fiche_id = str(getattr(body, "fil_consultante_id", None) or "").lower()
    moi = str((ident or {}).get("svlbh_id") or "").lower()
    if (not decoder_pour_elle(body) or not moi or (ident or {}).get("voir_comme") or not digisha_plusieurs.est_uuid(fiche_id)
            or stade_de((ident or {}).get("stx")) < 6):
        return False
    if await _rpc_personne(authorization, "is_owner_st6", {}) is not True:
        return False
    fiches = await _lire_service("consultante_record?select=consultante_id," + digisha_plusieurs.CHAMPS_LECTEURS
                                 + "&consultante_id=eq." + fiche_id)
    return isinstance(fiches, list) and len(fiches) == 1 and digisha_plusieurs.lue_par_patrick_seul(fiches[0], moi)


async def personnes_du_decodage(body, ident: dict | None, authorization: str | None) -> list[dict] | None:
    """Un décodage pour plusieurs (17.12.2026, carte fc3f1472) : [{id, prenom}] dans l'ordre demandé, vérifié AVANT le
    modèle — 422 pour la forme, 401 sans session, 403 en « voir comme » ou si UNE des personnes n'est pas à elle (sans dire
    laquelle : l'existence d'une fiche ne se dit pas). None hors de ce chemin."""
    ids = getattr(body, "fil_consultante_ids", None)
    if ids is None:
        return None
    erreur = digisha_plusieurs.erreur_de_forme(ids, getattr(body, "fil_consultante_id", None), getattr(body, "a_propos", None))
    if erreur:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=erreur)
    moi = str((ident or {}).get("svlbh_id") or "").lower()
    if not moi:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="connexion requise")
    if (ident or {}).get("voir_comme"):
        # En « voir comme », la base dépose comme la personne observée (2026-12-08b) : un décodage pour plusieurs ne s'y fait pas.
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="en « voir comme », un décodage pour plusieurs personnes ne se fait pas")
    ids = [i.lower() for i in ids]
    fiches = await _lire_service("consultante_record?select=consultante_id,first_name," + digisha_plusieurs.CHAMPS_LECTEURS
                                 + "&consultante_id=in.(" + ",".join(ids) + ")")
    if not isinstance(fiches, list):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="la base n'a pas répondu")
    par_id = {str(f.get("consultante_id") or "").lower(): f for f in fiches}
    proprio = await _rpc_personne(authorization, "is_owner_st6", {}) is True
    lisibles: set[str] = set()
    if not proprio:
        r = await _rpc_personne(authorization, "fils_lisibles", {})
        if isinstance(r, list):
            lisibles = {str(x if not isinstance(x, dict) else next(iter(x.values()), "")).lower() for x in r}
    personnes = []
    for i in ids:
        if not digisha_plusieurs.peut_ecrire(par_id.get(i), moi, proprio, lisibles):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                                detail="une de ces personnes n'est pas la tienne à accompagner")
        personnes.append({"id": i, "prenom": (par_id[i].get("first_name") or "").strip() or None,
                          "patrick_seul": proprio and digisha_plusieurs.lue_par_patrick_seul(par_id[i], moi)})
    return personnes


async def deposer_pour_plusieurs(authorization: str | None, personnes: list[dict], canal: str, question: str, texte: str,
                                 marques: str, pieces: list[dict], body, piece_jointe: dict | None,
                                 suivi: digisha_non_garde.Suivi) -> list[dict]:
    """Chez chacune : le tronc et SA partie (Patrick, 17.12 : « Tronc + sa partie »), ses pièces, la vidéo jointe. Une
    réponse sans ligne de partie ne part chez personne. → [{consultante_id, garde, partie}]."""
    decoupe = digisha_plusieurs.decouper(texte, len(personnes))
    if decoupe is None:
        suivi.noter("plusieurs", digisha_plusieurs.MOTIF_SANS_PARTIES, "sans_parties")
        return [{"consultante_id": p["id"], "garde": False, "partie": False} for p in personnes]
    tronc, parties = decoupe
    gardes = []
    for n, p in enumerate(personnes, 1):
        sien = digisha_plusieurs.texte_pour(tronc, parties.get(n), n, p.get("prenom"))
        seance = None
        if sien:
            seance = await fil_digisha_deposer(authorization, p["id"], canal, question, sien + marques, "accompagnement",
                                               pour_elle=True)
        if seance:
            await garder_pieces_et_illustrations(seance, body, pieces, suivi)
            await garder_jointe(seance, piece_jointe, suivi)
        gardes.append({"consultante_id": p["id"], "garde": bool(seance), "partie": n in parties})
    if any(g["garde"] and not g["partie"] for g in gardes):
        suivi.noter("plusieurs_partie", digisha_plusieurs.MOTIF_PARTIE_MANQUE, "partie")
    log.info("digisha — plusieurs : %d personnes, parties=%s, gardes=%d", len(personnes), sorted(parties),
             sum(g["garde"] for g in gardes))
    return gardes


async def est_abonnee_myshamanfamily(authorization: str | None) -> bool:
    """L'appelant est-il abonnée MyShamanFamily PRO ? Même porte que les programmes myShaman
    (programmes_myshaman_accessibles : profil ACTIVE, Anne ou formation MyShamanFamily PRO active,
    propriétaire) — lue en base avec SON jeton, jamais recopiée ici. Toute panne = non : on ne
    rouvre rien sur une erreur."""
    if not authorization or not authorization.lower().startswith("bearer "):
        return False
    token = authorization.split(" ", 1)[1].strip()
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not token or not supa_url or not supa_key:
        return False
    try:
        r = await _http().post(
            f"{supa_url}/rest/v1/rpc/programmes_myshaman_accessibles",
            json={},
            headers={"apikey": supa_key, "Authorization": f"Bearer {token}", **voir_comme.entete(),
                     "Content-Type": "application/json"},
            timeout=10,
        )
        return r.status_code == 200 and bool(r.json())
    except Exception:
        return False


async def fetch_passages_du_fil(
    consultante_id: str, question: str, authorization: str | None, limite: int = 12
) -> list[dict]:
    """Passages du fil les plus proches de la question, RLS appliquée (JWT utilisateur).

    La sélection se fait EN BASE (`chercher_dans_le_fil`, recherche française) et non
    ici : c'est la seule façon de n'envoyer au modèle que ce que l'appelant a le droit
    de lire, et de ne pas charger 200 000 caractères à chaque question. Liste vide =
    rien d'accessible ou rien de pertinent — dans les deux cas on ne bluffe pas."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Le mode fil requiert une session utilisateur (Bearer JWT)",
        )
    token = authorization.split(" ", 1)[1].strip()
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not supa_url or not supa_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase non configuré côté DiGiSha",
        )
    client = _http()
    r = await client.post(
        f"{supa_url}/rest/v1/rpc/chercher_dans_le_fil",
        json={"p_consultante": consultante_id.lower(),
              "p_question": question,
              "p_limite": limite},
        headers={"apikey": supa_key, "Authorization": f"Bearer {token}", **voir_comme.entete(),
                 "Content-Type": "application/json"},
        timeout=15,
    )
    if r.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ce fil n'est pas accessible avec cette session",
        )
    return r.json() or []


async def fetch_passages_semantiques(
    consultante_id: str, question: str, authorization: str | None, limite: int = 40
) -> list[dict] | None:
    """Passages les plus proches EN SENS de la question (carte b8d68119), même RLS que la voie lexicale.

    None = la voie sémantique n'a pas pu servir (modèle absent, RPC en erreur) : l'appelant garde le
    lexical seul. Une liste vide, elle, veut dire « rien de proche » — ce n'est pas la même chose."""
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    vecteur = await digisha_semantique.vecteur_question(question)
    if vecteur is None:
        return None
    token = authorization.split(" ", 1)[1].strip()
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not supa_url or not supa_key:
        return None
    try:
        r = await _http().post(
            f"{supa_url}/rest/v1/rpc/chercher_dans_le_fil_semantique",
            json={"p_consultante": consultante_id.lower(), "p_vecteur": vecteur, "p_limite": limite},
            headers={"apikey": supa_key, "Authorization": f"Bearer {token}", **voir_comme.entete(),
                     "Content-Type": "application/json"},
            timeout=15,
        )
    except Exception as exc:
        log.warning("digisha — recherche sémantique en erreur, lexicale seule : %r", exc)
        return None
    if r.status_code != 200:
        log.warning("digisha — recherche sémantique HTTP %s, lexicale seule : %s", r.status_code, extrait_journal(r.text))
        return None
    return r.json() or []


FUSION_TETE = 10   # les plus pertinents d'abord ; la couverture des mois vient juste après


def fusionner_passages(lexicaux: list[dict], semantiques: list[dict] | None) -> list[dict]:
    """Fusion lexicale + sémantique : ENTRELACÉE, dédoublonnée, puis tous les mois.

    1. À chaque rang, le passage sémantique puis le lexical (clé commune : la séance et l'empreinte du corps,
       la voie lexicale ne rendant ni attachment_id ni ordre). Un doublon garde sa première apparition.
    2. Les FUSION_TETE premiers restent en tête ; ensuite, le meilleur passage de chaque mois encore absent
       (demande d'Anne du 16.09 : douze passages d'août-septembre masquaient avril) ; puis le reste.

    Choisi sur MESURE le 24.09 (fil d'Anne, 147 sections, six questions sans aucun mot du titre visé) :
    entrelacer fait entrer la bonne section dans le contexte réel (plafond FIL_CONTEXTE_MAX_CAR) 5 fois sur 6,
    dont 2 au rang 1 ; le rang réciproque (RRF, k=60) 3 fois sur 6 — le bruit lexical d'une question sans les
    mots du fil y noyait le premier résultat sémantique. « Tous les mois d'abord » repoussait lui aussi le
    meilleur passage. La question « David » couvre 6 mois dans les deux cas (3 avant ce lot).
    Sans voie sémantique (None ou []), l'ordre lexical est gardé, couverture des mois comprise."""
    vus: set[tuple] = set()
    ordre: list[dict] = []
    sem, lex = semantiques or [], lexicaux or []
    for i in range(max(len(sem), len(lex))):
        for liste in (sem, lex):
            if i < len(liste):
                p = liste[i]
                cle = (p.get("session_id"), hashlib.md5((p.get("corps") or "").encode()).hexdigest())
                if cle not in vus:
                    vus.add(cle)
                    ordre.append(p)
    tete = ordre[:FUSION_TETE]
    mois_vus = {str(p.get("jour") or "")[:7] for p in tete}
    couverture = []
    for p in ordre[FUSION_TETE:]:
        mois = str(p.get("jour") or "")[:7]
        if mois not in mois_vus:
            mois_vus.add(mois)
            couverture.append(p)
    pris = {id(p) for p in couverture}
    return tete + couverture + [p for p in ordre[FUSION_TETE:] if id(p) not in pris]


async def passages_du_fil(consultante_id: str, question: str, authorization: str | None
                          ) -> tuple[list[dict], str]:
    """Les deux voies en parallèle, fusionnées. Rend (passages, mesure pour la ligne d'usage)."""
    lexicaux, semantiques = await asyncio.gather(
        fetch_passages_du_fil(consultante_id, question, authorization, limite=40),
        fetch_passages_semantiques(consultante_id, question, authorization, limite=40),
    )
    passages = fusionner_passages(lexicaux, semantiques)
    mesure = f" fil_lex={len(lexicaux)} fil_sem={'∅' if semantiques is None else len(semantiques)}"
    return passages, mesure


FIL_SECTION_ENTIERE_MAX = 3_000    # au-delà, on sert l'extrait ts_headline de la base
FIL_CONTEXTE_MAX_CAR = 40_000       # ≈ 10k tokens par question


def build_fil_context(passages: list[dict]) -> str:
    """Le contexte lu par DiGiSha : chaque passage porte SA date et SON titre, pour
    que la réponse puisse être vérifiée à la source plutôt que crue sur parole.

    Mesuré le 09.09.2026 : 12 sections entières du fil d'Anne = ~139 000 tokens
    écrits en cache par question (0,52 USD), jamais relus puisque chaque question
    choisit d'autres sections — c'était le coût du 7.9. Une section courte passe
    entière ; une longue passe par son extrait centré sur les mots de la question
    (`chercher_dans_le_fil.extrait`) ; le tout est plafonné."""
    if not passages:
        return "AUCUN PASSAGE TROUVÉ dans le fil pour cette question."
    morceaux, total = [], 0
    for p in passages:
        corps = p.get("corps") or ""
        extrait = (p.get("extrait") or "").strip()
        en_extrait = len(corps) > FIL_SECTION_ENTIERE_MAX and bool(extrait)
        texte = extrait if en_extrait else corps
        reste = FIL_CONTEXTE_MAX_CAR - total
        if reste <= 0:
            break
        if len(texte) > reste:
            texte = texte[:reste] + " […]"
        morceaux.append(
            f"### {p.get('jour','?')} — {p.get('titre') or 'sans titre'}"
            f"{' (extrait)' if en_extrait else ''}\n{texte}"
        )
        total += len(texte)
    return "\n\n".join(morceaux)


FIL_CADRE = """## Ce que tu fais ici

Tu réponds à une question sur le fil d'échanges d'UNE personne accompagnée. Les
passages ci-dessous sont les seuls que tu as le droit de lire, et ils sont datés.

Règles, sans exception :
- Tu réponds UNIQUEMENT à partir de ces passages. Ce qui n'y est pas, tu ne le sais pas.
- Tu CITES tes sources en fin de réponse, sous la forme « 12.07 — Les lignes du temps ».
  Sans citation, la réponse ne vaut rien : elle doit pouvoir être vérifiée.
- Si les passages ne répondent pas, tu le dis franchement et tu proposes une autre
  formulation de la question. Tu n'inventes jamais un souvenir manquant.
- Tu parles de la personne accompagnée à la troisième personne, sobrement. C'est un
  outil de travail pour sa praticienne, pas un récit."""

def build_system(base: str, parcours: str, etat: MemberState) -> list[dict]:
    """Blocs système : préfixe STATIQUE (prompt Supabase + corpus slim + FCB)
    marqué cache_control → prompt caching Anthropic (partagé entre membres du
    même modèle, TTL 5 min, lecture -90 %). Le bloc DYNAMIQUE (état + capsule
    courante complète) reste hors cache."""
    etat_dyn = {
        "parcours": parcours,
        "orientation": etat.orientation,
        "capsules_vues": etat.capsules_vues,
        "quiz_reussis": etat.quiz_reussis,
        "capsule_courante": etat.capsule_courante,
    }
    full = _full_item(etat.capsule_courante)
    if full is not None:
        etat_dyn["capsule_courante_contenu_complet"] = full
    return [
        {"type": "text", "text": base},
        {"type": "text",
         "text": "## Corpus — Formation « Les 26 ponts » (JSON)\n" + STATIC_CORPUS_JSON},
        partage({"type": "text",
                 "text": "## Répertoire maïeutique — Questions digiSha de Libération (FCB Chapitre 11)\n"
                         + json.dumps(FCB_CH11, ensure_ascii=False)}),
        du_tour("## État du membre\n" + json.dumps(etat_dyn, ensure_ascii=False)),
    ]


def _envoi(valeur) -> str | None:
    """L'en-tête X-DiGiSha-Envoi, ou None (appel direct dans un test : la valeur par défaut est l'objet Header)."""
    return valeur if isinstance(valeur, str) else None


@router.get("/savoirs")
async def savoirs_de_digisha(authorization: str | None = Header(None)):
    """Les savoirs des apps tels que DiGiSha les a EN CE MOMENT (data/savoirs_apps.json chargé au démarrage) — pour la page
    cockpit /admin/digisha/savoirs, au propriétaire seul (04.12.2026, Patrick à la voix digisha : « j'ai besoin dans cockpit
    d'une page qui me permette de revoir les savoirs de DiGiSha et travailler sur les savoir à construire »)."""
    if await _rpc_personne(authorization, "is_owner_st6", {}) is not True:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="réservé au propriétaire")
    return {"commit": (os.environ.get("RENDER_GIT_COMMIT") or "")[:7] or None, "savoirs": SAVOIRS_APPS}


# ── Des bulles du chat deviennent un savoir (14.12.2026, carte f8629bdf ; pose 2026-12-14e) ─────────────────────────────
# Patrick choisit des bulles dans DiGiSha (Clé électro), DiGiSha propose un titre et un résumé, Patrick les corrige, choisit
# le stade, enregistre : la suite devient le savoir vivant « suites_de_chat » (routers/digisha_suites.py). Patrick seul.
class SuiteBulle(BaseModel):
    role: Literal["user", "assistant"]
    # 15.12.2026 : vide permis — une bulle qui ne porte qu'une photo reste une bulle (« [photo] ») ; sans photo, elle est écartée.
    texte: str = Field(default="", max_length=60_000)
    heure: str | None = Field(default=None, max_length=20)


class SuitePhoto(BaseModel):
    """Une photo du savoir (15.12.2026, pose 2026-12-15b) : celle d'une bulle choisie (`bulle` = son numéro dans `bulles`)
    ou une photo ajoutée depuis la photothèque (`bulle` absent). Soit `chemin` (une pièce déjà gardée : <séance>/<uuid>.<ext>,
    ou une illustration sous lexique/), soit `data` (l'image en base64, avec `media_type`)."""
    bulle: int | None = Field(default=None, ge=0)
    chemin: str | None = Field(default=None, max_length=300)
    media_type: str | None = Field(default=None, max_length=40)
    data: str | None = Field(default=None, max_length=14_000_000)
    legende: str | None = Field(default=None, max_length=300)


class SuiteResumerRequest(BaseModel):
    bulles: list[SuiteBulle] = Field(min_length=1, max_length=digisha_suites.MAX_BULLES)


class SuiteEnregistrerRequest(BaseModel):
    titre: str = Field(min_length=1, max_length=200)
    stade: int = Field(ge=1, le=6)
    resume: str = Field(min_length=1, max_length=20_000)
    bulles: list[SuiteBulle] = Field(min_length=1, max_length=digisha_suites.MAX_BULLES)
    app: str | None = Field(default=None, max_length=60)
    photos: list[SuitePhoto] = Field(default_factory=list, max_length=digisha_suites.MAX_PHOTOS)
    # 16.12.2026 (pose 2026-12-16a, carte c9242775) : des vidéos de la Vidéothèque choisies dans la feuille Savoir.
    videos: list["SuiteVideo"] = Field(default_factory=list, max_length=digisha_suites.MAX_VIDEOS)


class SuiteVideo(BaseModel):
    """Une vidéo de la Vidéothèque dans un savoir fait de bulles (16.12.2026, pose 2026-12-16a) : l'extrait (début et fin en
    secondes, ou aucun des deux : la vidéo entière), la vibration (« excès » ou « manque » ; « exces » aussi) et un libellé."""
    video_id: str = Field(pattern=r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
    debut_s: float | None = Field(default=None, ge=0)
    fin_s: float | None = Field(default=None, gt=0)
    vibration: str
    libelle: str | None = Field(default=None, max_length=300)

    @field_validator("vibration")
    @classmethod
    def _vibration(cls, v: str) -> str:
        plat = digisha_videos._plat(v).strip()
        if plat not in digisha_suites.VIBRATIONS:
            raise ValueError("vibration : « excès » ou « manque »")
        return plat

    @model_validator(mode="after")
    def _extrait(self):
        if (self.debut_s is None) != (self.fin_s is None):
            raise ValueError("extrait : le début et la fin, ou aucun des deux (la vidéo entière)")
        if self.debut_s is not None and self.fin_s <= self.debut_s:
            raise ValueError("extrait : la fin après le début")
        return self


class SuiteVideosRequest(BaseModel):
    q: str = Field(min_length=1, max_length=200)


SuiteEnregistrerRequest.model_rebuild()


class SuiteRetirerRequest(BaseModel):
    suite_id: str = Field(min_length=36, max_length=36)


async def _proprietaire_seul(authorization: str | None) -> None:
    if await _rpc_personne(authorization, "is_owner_st6", {}) is not True:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="réservé au propriétaire")


@router.post("/suite/resumer")
async def suite_resumer(body: SuiteResumerRequest, authorization: str | None = Header(None)):
    """Les bulles choisies → {titre, resume, bulles} : ce que DiGiSha propose ; Patrick le corrige avant d'enregistrer."""
    await _proprietaire_seul(authorization)
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="ANTHROPIC_API_KEY not configured")
    bulles = digisha_suites.bulles_lisibles([b.model_dump() for b in body.bulles])
    if not bulles:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="aucune bulle lisible")
    modele = digisha_suites.SUITE_RESUME_MODEL
    resp = await _http().post(
        ANTHROPIC_URL,
        json={"model": modele, "max_tokens": 4000, "output_config": {"effort": "low"},
              "system": digisha_suites.SUITE_RESUME_SYSTEM,
              "messages": [{"role": "user",
                            "content": "Les bulles choisies :\n\n" + digisha_suites.texte_pour_resume(bulles)}]},
        headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
        timeout=120,
    )
    if resp.status_code != 200:
        raise erreur_du_modele(resp, "suite_resumer")
    data = resp.json()
    texte = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    journaliser_usage("suite_resumer", "suite", modele, data, len(bulles), 1)
    await journaliser_cout("render-suite-resumer", "suite", modele, data)
    return digisha_suites.lire_proposition(texte) | {"bulles": len(bulles)}


def _refus_photo(n: int, raison: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"photo {n} : {raison}")


def photos_a_ranger(photos: list[SuitePhoto], position: dict[int, int]) -> list[dict]:
    """Ce que chaque photo deviendra, vérifié AVANT tout envoi au seau : {n, source (data | copie | garde), media_type,
    chemin d'origine, octets, bulle (numéro dans les bulles gardées), legende}. Une photo illisible refuse tout l'envoi (422) :
    rien n'est rangé à moitié."""
    sortie = []
    for n, ph in enumerate(photos, 1):
        if ph.bulle is not None and ph.bulle not in position:
            raise _refus_photo(n, "elle désigne une bulle qui n'est pas dans le savoir")
        legende = (ph.legende or "").strip() or None
        bulle = position.get(ph.bulle) if ph.bulle is not None else None
        if ph.data and ph.chemin:
            raise _refus_photo(n, "soit chemin, soit data, pas les deux")
        if ph.data:
            if ph.media_type not in digisha_suites.PHOTO_TYPES:
                raise _refus_photo(n, "une image png, jpeg, webp ou gif")
            try:
                octets = base64.b64decode(ph.data, validate=True)
            except (ValueError, TypeError):
                raise _refus_photo(n, "data n'est pas du base64")
            if not octets or len(octets) > digisha_suites.MAX_OCTETS_PHOTO:
                raise _refus_photo(n, "vide, ou plus de 10 Mo")
            sortie.append({"n": n, "source": "data", "media_type": ph.media_type, "octets": octets, "bulle": bulle,
                           "legende": legende})
            continue
        chemin = (ph.chemin or "").strip()
        mt = digisha_suites.type_de_chemin(chemin)
        if ".." in chemin or mt is None:
            raise _refus_photo(n, "chemin illisible")
        if digisha_suites.CHEMIN_LEXIQUE.match(chemin):
            source = "garde"
        elif digisha_suites.CHEMIN_PIECE.match(chemin):
            source = "copie"
        else:
            raise _refus_photo(n, "une pièce du chat (<séance>/<uuid>.<ext>) ou une illustration (lexique/…)")
        sortie.append({"n": n, "source": source, "media_type": mt, "chemin": chemin, "bulle": bulle, "legende": legende})
    return sortie


async def ranger_photos_de_suite(a_ranger: list[dict]) -> list[dict]:
    """Chaque photo rejoint lexique/suites/<uuid>.<ext> du seau digisha-pieces (clé de service) : envoyée (data), recopiée
    depuis la séance (copie) ou gardée où elle est (déjà sous lexique/). → [{chemin, media_type, bulle?, legende?}] pour la
    base. Une photo qui n'arrive pas refuse l'enregistrement (502) ; celles déjà rangées restent dans le seau, et le journal
    le dit."""
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if a_ranger and (not supa_url or not supa_key):
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="seau des photos non configuré")
    entetes = {"apikey": supa_key, "Authorization": f"Bearer {supa_key}"}
    sortie, rangees = [], []
    for p in a_ranger:
        chemin = p.get("chemin")
        if p["source"] != "garde":
            chemin = f"lexique/suites/{uuid.uuid4()}.{digisha_suites.PHOTO_TYPES[p['media_type']]}"
            try:
                if p["source"] == "data":
                    r = await _http().post(f"{supa_url}/storage/v1/object/{PIECES_SEAU}/{chemin}", content=p["octets"],
                                           headers=entetes | {"Content-Type": p["media_type"]}, timeout=60)
                else:
                    r = await _http().post(f"{supa_url}/storage/v1/object/copy", timeout=30, headers=entetes,
                                           json={"bucketId": PIECES_SEAU, "sourceKey": p["chemin"], "destinationKey": chemin})
                ok = r.status_code in (200, 201)
                motif = "" if ok else f"HTTP {r.status_code} {extrait_journal(r.text)}"
            except Exception as exc:
                ok, motif = False, repr(exc)
            if not ok:
                log.warning("digisha — photo %d de la suite non rangée (%s) ; déjà rangées, restées dans le seau : %s",
                            p["n"], motif, rangees or "aucune")
                raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"la photo {p['n']} n'a pas été rangée")
            rangees.append(chemin)
        sortie.append({"chemin": chemin, "media_type": p["media_type"]}
                      | ({"bulle": p["bulle"]} if p.get("bulle") is not None else {})
                      | ({"legende": p["legende"]} if p.get("legende") else {}))
    return sortie


@router.post("/suite/enregistrer")
async def suite_enregistrer(body: SuiteEnregistrerRequest, authorization: str | None = Header(None)):
    """Le titre, le stade, le résumé validé, les bulles et leurs photos → digisha_suite_savoir_enregistrer ; le savoir est
    relu aussitôt."""
    await _proprietaire_seul(authorization)
    avec_photo = {ph.bulle for ph in body.photos if ph.bulle is not None}
    numerotees = digisha_suites.bulles_numerotees([b.model_dump() for b in body.bulles], avec_photo)
    bulles = [b for _, b in numerotees]
    if not bulles:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="aucune bulle lisible")
    videos = await videos_de_suite(body.videos)          # avant les photos : un refus ne laisse rien dans le seau
    a_ranger = photos_a_ranger(body.photos, {i: k for k, (i, _) in enumerate(numerotees)})
    schemas = await schemas_a_ranger(body.titre.strip(), body.resume.strip(), bulles, len(a_ranger))
    photos = await ranger_photos_de_suite(a_ranger + schemas)
    corps = {"p_titre": body.titre.strip(), "p_stade": body.stade, "p_resume": body.resume.strip(),
             "p_bulles": bulles, "p_app": body.app}
    if photos:           # sans photo, l'appel d'avant la pose 2026-12-15b : il marche avant comme après elle
        corps["p_photos"] = photos
    if videos:           # sans vidéo, l'appel d'avant la pose 2026-12-16a : il marche avant comme après elle
        corps["p_videos"] = videos
        corps.setdefault("p_photos", [])
    suite = await _rpc_personne(authorization, "digisha_suite_savoir_enregistrer", corps, timeout=15)
    if not isinstance(suite, str):
        if photos:
            log.warning("digisha — suite refusée par la base ; photos restées dans le seau : %s", [p["chemin"] for p in photos])
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="la base n'a pas gardé la suite")
    await digisha_suites.suites(_rpc_service, force=True)
    log.info("digisha — suite enregistrée %s ST%s %d bulles %d photos (dont %d schémas) %d vidéos", suite[:8], body.stade,
             len(bulles), len(photos), len(schemas), len(videos))
    return {"suite_id": suite, "stade": body.stade, "bulles": len(bulles), "photos": len(photos), "schemas": len(schemas),
            "videos": len(videos)}


async def garder_savoir_majuscule(authorization: str | None, s: dict) -> dict:
    """Un SAVOIR de Patrick gardé comme savoir (digisha_savoir_majuscule) : le même enregistrement que la feuille Savoir, avec
    son jeton, ses schémas compris. → {titre, suite_id, schemas} ; {titre, deja} s'il l'était déjà ; {titre, raison} sinon."""
    corps = digisha_savoir_majuscule.corps_enregistrer(s)
    titre = corps["p_titre"]
    suites_lues = await _lire_service("digisha_suite_savoir?select=resume,bulles&retiree_le=is.null")
    if not isinstance(suites_lues, list):
        return {"titre": titre, "raison": "la base n'a pas répondu"}
    if digisha_savoir_majuscule.empreinte(s["texte"]) in digisha_savoir_majuscule.deja_gardes(suites_lues):
        return {"titre": titre, "deja": True}
    schemas = await schemas_a_ranger(titre, s["texte"], corps["p_bulles"], 0)
    photos = await ranger_photos_de_suite(schemas) if schemas else []
    if photos:
        corps["p_photos"] = photos
    suite = await _rpc_personne(authorization, "digisha_suite_savoir_enregistrer", corps, timeout=15)
    if not isinstance(suite, str):
        if photos:
            log.warning("digisha — SAVOIR refusé par la base ; schémas restés dans le seau : %s", [p["chemin"] for p in photos])
        return {"titre": titre, "raison": "la base ne l'a pas pris"}
    await digisha_suites.suites(_rpc_service, force=True)
    log.info("digisha — SAVOIR gardé %s ST%d « %s » %d schéma(s)", suite[:8], digisha_savoir_majuscule.STADE, titre[:60],
             len(photos))
    return {"titre": titre, "suite_id": suite, "schemas": len(photos)}


_rattrapage = asyncio.Lock()
_taches_de_fond: set = set()        # une tâche sans référence peut être ramassée avant d'avoir fini


async def rattraper_savoirs_majuscules(authorization: str | None, moi: str) -> list[dict]:
    """Les SAVOIR de Patrick dans ses pages DiGiSha des RATTRAPAGE_JOURS derniers jours, pas encore gardés, gardés
    (RATTRAPAGE_PAR_TOUR au plus). Un seul rattrapage à la fois ; toute panne laisse le reste au tour suivant."""
    if _rattrapage.locked() or not moi:
        return []
    async with _rattrapage:
        depuis = (datetime.now(timezone.utc) - timedelta(days=digisha_savoir_majuscule.RATTRAPAGE_JOURS)).strftime("%Y-%m-%dT%H:%M:%S")
        seances = await _lire_service(f"session?select=session_id&praticienne_svlbh_id=eq.{moi}&notes=like.digisha:*"
                                      f"&created_at=gte.{depuis}")
        if not isinstance(seances, list) or not seances:
            return []
        ids = ",".join(str(x.get("session_id")) for x in seances if x.get("session_id"))
        pages = await _lire_service(f"session_attachment?select=payload&kind=eq.fiche&session_id=in.({ids})"
                                    f"&order=created_at.asc", timeout=20)
        suites_lues = await _lire_service("digisha_suite_savoir?select=resume,bulles&retiree_le=is.null")
        if not isinstance(pages, list) or not isinstance(suites_lues, list):
            return []
        a_faire = digisha_savoir_majuscule.a_garder(pages, digisha_savoir_majuscule.deja_gardes(suites_lues),
                                                    digisha_savoir_majuscule.RATTRAPAGE_PAR_TOUR)
        faits = []
        for s in a_faire:
            faits.append(await garder_savoir_majuscule(authorization, s))
        if faits:
            log.info("digisha — rattrapage SAVOIR : %d gardé(s) sur %d", sum(1 for f in faits if f.get("suite_id")), len(faits))
        return faits


async def _rattraper_en_fond(authorization: str | None, moi: str) -> None:
    try:
        await rattraper_savoirs_majuscules(authorization, moi)
    except Exception as exc:          # le tour de Patrick est déjà rendu : le journal le dit, le tour suivant reprend
        log.warning("digisha — rattrapage SAVOIR interrompu : %r", exc)


async def schemas_a_ranger(titre: str, resume: str, bulles: list[dict], deja: int) -> list[dict]:
    """Les schémas synoptiques du savoir (digisha_schemas, 19.12.2026 — Patrick : « produire et ajouter à chaque savoir »),
    prêts à rejoindre ses photos après celles que Patrick a choisies. Un schéma qui échoue, ou qui ne tient plus sous les
    20 photos, n'empêche jamais l'enregistrement : le journal le dit."""
    try:
        faits = await asyncio.to_thread(digisha_schemas.schemas, titre, resume, bulles)
    except Exception as exc:
        log.warning("digisha — schémas du savoir non dessinés (%r) : le savoir s'enregistre sans eux", exc)
        return []
    place = max(digisha_suites.MAX_PHOTOS - deja, 0)
    if len(faits) > place:
        log.warning("digisha — %d schéma(s) sur %d sans place sous les %d photos du savoir", len(faits) - place, len(faits),
                    digisha_suites.MAX_PHOTOS)
        faits = faits[:place]
    return [{"n": deja + k, "source": "data", "media_type": f["media_type"], "octets": f["octets"], "bulle": None,
             "legende": f["legende"]} for k, f in enumerate(faits, 1)]


async def videos_de_suite(videos: list[SuiteVideo]) -> list[dict]:
    """Les vidéos choisies, vérifiées dans la Vidéothèque avant la base (qui les revérifie) : chacune connue, déposée, et
    son extrait dans la vidéo ; la même vidéo au même extrait une seule fois. 422 avec la raison, sinon la liste pour
    p_videos (pose 2026-12-16a)."""
    if not videos:
        return []
    def refus(detail: str):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=detail)
    cles = [(v.video_id.lower(), v.debut_s, v.fin_s) for v in videos]
    if len(set(cles)) != len(cles):
        refus("la même vidéo au même extrait deux fois")
    ids = list(dict.fromkeys(v.video_id.lower() for v in videos))
    lues = await _lire_service(f"video_index?select=video_id,titre,duree_s,chemin_video&video_id=in.({','.join(ids)})")
    if not isinstance(lues, list):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="la Vidéothèque n'a pas répondu")
    par_id = {str(l.get("video_id")).lower(): l for l in lues if isinstance(l, dict)}
    sortie = []
    for v in videos:
        l = par_id.get(v.video_id.lower())
        if not l:
            refus(f"vidéo inconnue de la Vidéothèque : {v.video_id}")
        if not l.get("chemin_video"):
            refus(f"vidéo pas encore déposée : {l.get('titre') or v.video_id} (le dépôt se fait la nuit)")
        duree = l.get("duree_s")
        if v.fin_s is not None and isinstance(duree, (int, float)) and v.fin_s > math.ceil(duree):
            refus(f"extrait hors de la vidéo : fin à {digisha_videos.mmss(v.fin_s)} pour une vidéo de {digisha_videos.mmss(duree)}")
        sortie.append({"video_id": v.video_id.lower(), "debut_s": v.debut_s, "fin_s": v.fin_s, "vibration": v.vibration,
                       "libelle": (v.libelle or "").strip() or None})
    return sortie


SUITE_VIDEOS_MAX = 20
SUITE_VIDEOS_LIEN = 3600           # l'aperçu dans la feuille : un lien d'une heure


@router.post("/suite/videos")
async def suite_videos(body: SuiteVideosRequest, authorization: str | None = Header(None)):
    """La recherche de la feuille Savoir dans la Vidéothèque (16.12.2026, carte c9242775) : par des mots (titre, résumé, ce
    qui est dit), les vidéos DÉPOSÉES seulement (les seules que DiGiSha peut montrer), 20 au plus, avec leurs passages
    minutés et un lien d'une heure pour l'aperçu ; `non_deposees` compte celles qui répondent mais attendent le dépôt."""
    await _proprietaire_seul(authorization)
    return await chercher_videotheque(body.q)


class VideothequeRequest(BaseModel):
    q: str | None = Field(default=None, max_length=200)


@router.post("/videotheque")
async def videotheque(body: VideothequeRequest, authorization: str | None = Header(None)):
    """La Vidéothèque pour joindre soi-même une vidéo à son message (16.12.2026, carte e812f1cb ; Patrick à 14:08 :
    « Chaque personne de DiGiSha », dès ST3). Même forme que /suite/videos ; sans mots, les 20 dernières déposées."""
    ident = await gate_subscription(authorization)
    if stade_de((ident or {}).get("stx")) < digisha_videos.STADE_JOINTE:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="la Vidéothèque de DiGiSha s'ouvre dès ST3")
    return await chercher_videotheque(body.q, sans_mots_permis=True)


# ── L'étude « clé personnalisée contre clé tirée au hasard » : la devinette du jour 5 (16.12.2026, carte eac6b984) ───────
# Protocole v3 (carte 3d3b2200, ~/svlbh-exports/protocoles/cle-personnalisee-contre-cle-au-hasard-v3.md), point 6 : « Jour 5
# — elle note … et répond : « la clé tapée pour toi ou une clé au hasard ? ». La mentor répond à la même question. » Pose
# 2026-12-13d : « Les écritures dans les tables de l'étude passent par le service (DiGiSha, fable) : aucun droit d'écriture
# aux comptes » ; plan de fable validé par Patrick le 13.12 (« ok go ») : « l'écriture de la devinette passera par le
# service (DiGiSha) ». Le jour 0 est `debut`, fixé par etude_cle.py transmettre le jour où la clé est transmise : la
# devinette s'ouvre à debut + nb_jours, heure de Zurich.
DEVINETTES = {"mentee": ("pour_moi", "hasard", "ne_sait_pas"), "mentor": ("pour_elle", "hasard", "ne_sait_pas")}


class DevinetteRequest(BaseModel):
    periode_id: str = Field(pattern=r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
    devinette: str = Field(min_length=1, max_length=20)


def ouverture_devinette(debut: str, nb_jours) -> date:
    return date.fromisoformat(str(debut)[:10]) + timedelta(days=int(nb_jours or 5))


@router.post("/etude-cle/devinette")
async def etude_cle_devinette(body: DevinetteRequest, authorization: str | None = Header(None)):
    """La devinette de la mentee (devinette_mentee) ou de la mentor (devinette_mentor) pour SA période : une fois, à partir
    du jour 5 ; écrite par le service, la ligne ne bouge plus ensuite."""
    ident = await gate_subscription(authorization)
    if not ident or not ident.get("svlbh_id"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="connexion requise")
    if ident.get("voir_comme"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="en « voir comme », on regarde, on ne répond pas")
    moi, pid = str(ident["svlbh_id"]).lower(), body.periode_id.lower()
    lues = await _lire_service("etude_cle_periode?select=id,debut,nb_jours,devinette_mentee,devinette_mentor,"
                               f"etude_cle_participation(mentor_svlbh_id,mentee_svlbh_id)&id=eq.{pid}&limit=1")
    if not isinstance(lues, list):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="la base n'a pas répondu")
    part = (lues[0].get("etude_cle_participation") or {}) if lues else {}
    role = ("mentee" if moi == str(part.get("mentee_svlbh_id") or "").lower()
            else "mentor" if moi == str(part.get("mentor_svlbh_id") or "").lower() else None)
    if not role:          # inconnue ou pas la sienne : la même réponse, l'existence d'une période ne se dit pas
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="période inconnue")
    p = lues[0]
    if body.devinette not in DEVINETTES[role]:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=f"devinette : {' | '.join(DEVINETTES[role])}")
    if not p.get("debut"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="la clé n'est pas encore transmise")
    ouverture = ouverture_devinette(p["debut"], p.get("nb_jours"))
    if datetime.now(ZoneInfo("Europe/Zurich")).date() < ouverture:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=f"trop tôt : la devinette s'ouvre le {ouverture.strftime('%d.%m.%Y')}")
    colonne = f"devinette_{role}"
    if p.get(colonne):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="déjà répondu")
    ecrites = await _modifier_service(f"etude_cle_periode?id=eq.{pid}&{colonne}=is.null", {colonne: body.devinette})
    if ecrites is None:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="la base n'a pas gardé la devinette")
    if not ecrites:       # une autre écriture est passée entre la lecture et celle-ci
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="déjà répondu")
    log.info("digisha — étude clé : devinette %s posée, période %s", role, pid[:8])
    return {"periode_id": pid, "role": role, "devinette": body.devinette}


async def _modifier_service(chemin: str, champs: dict, timeout: int = 10) -> list | None:
    """Un PATCH avec la clé de SERVICE (`chemin` = « table?filtres »), qui rend les lignes changées ; None sur panne."""
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not supa_url or not supa_key:
        return None
    try:
        r = await _http().patch(f"{supa_url}/rest/v1/{chemin}", json=champs,
                                headers={"apikey": supa_key, "Authorization": f"Bearer {supa_key}",
                                         "Content-Type": "application/json", "Prefer": "return=representation"},
                                timeout=timeout)
        if r.status_code >= 300:
            log.warning("digisha — écriture service %s HTTP %s : %s", chemin.split("?")[0], r.status_code, extrait_journal(r.text))
            return None
        lignes = r.json()
        return lignes if isinstance(lignes, list) else None
    except Exception as exc:
        log.warning("digisha — écriture service %s en erreur : %r", chemin.split("?")[0], exc)
        return None


async def chercher_videotheque(q: str | None, sans_mots_permis: bool = False) -> dict:
    """Les vidéos déposées qui répondent aux mots (la plus proche d'abord), ou, sans mots et si permis, les plus récentes ;
    20 au plus, avec passages minutés, langue et lien d'une heure ; `non_deposees` : celles qui attendent le dépôt."""
    mr, ms = digisha_videos.mots_requete(q or ""), digisha_videos.mots(q or "")
    champs = "select=video_id,titre,nom_origine,resume,duree_s,date_prise,langue_detectee,segments,chemin_video"
    if not mr:
        if (q or "").strip() or not sans_mots_permis:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                                detail="donne quelques mots (trois lettres au moins)")
        trouvees = await _lire_service(f"video_index?{champs}&chemin_video=not.is.null&order=deposee_le.desc.nullslast"
                                       f"&limit={SUITE_VIDEOS_MAX}")
        attente = []
    else:
        fts = urllib.parse.quote(" | ".join(mr))
        trouvees = await _lire_service(f"video_index?{champs}&chemin_video=not.is.null&recherche=fts(french).{fts}&limit=60")
        attente = await _lire_service(f"video_index?select=video_id&chemin_video=is.null&recherche=fts(french).{fts}&limit=100")
    if not isinstance(trouvees, list):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="la Vidéothèque n'a pas répondu")
    rangees = [v for v in trouvees if isinstance(v, dict) and v.get("chemin_video")]
    if ms:
        rangees.sort(key=lambda v: digisha_videos.score(v, ms), reverse=True)
    rangees = rangees[:SUITE_VIDEOS_MAX]
    liens = await asyncio.gather(*(signer_service(digisha_videos.SEAU, v["chemin_video"], SUITE_VIDEOS_LIEN) for v in rangees))
    videos = [{"video_id": v["video_id"], "code": digisha_videos.code(v["video_id"]),
               "titre": v.get("titre") or v.get("nom_origine") or "Vidéo", "duree_s": v.get("duree_s"),
               "langue": v.get("langue_detectee"), "date_prise": v.get("date_prise"),
               "resume": (v.get("resume") or "").strip()[:digisha_videos._MAX_RESUME],
               "passages": ([{"d": p.get("d"), "f": p.get("f"), "t": p.get("t")}
                             for p in digisha_videos.passages(v.get("segments"), ms)] if ms else []),
               "url": url}
              for v, url in zip(rangees, liens)]
    return {"videos": videos, "non_deposees": len(attente) if isinstance(attente, list) else 0}


@router.post("/suite/retirer")
async def suite_retirer(body: SuiteRetirerRequest, authorization: str | None = Header(None)):
    """La suite sort du savoir (la ligne reste en base, retiree_le)."""
    await _proprietaire_seul(authorization)
    r = await _rpc_personne(authorization, "digisha_suite_savoir_retirer", {"p_suite": body.suite_id})
    if r is None:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="la base n'a pas répondu")
    await digisha_suites.suites(_rpc_service, force=True)
    return {"retiree": r is True}


@router.post("/chat", response_model=ChatResponse)
async def digisha_chat(
    request: Request,
    body: ChatRequest,
    x_digisha_token: str | None = Header(None, alias="X-DigiSha-Token"),
    authorization: str | None = Header(None),
    x_digisha_envoi: str | None = Header(None, alias="X-DiGiSha-Envoi"),
) -> ChatResponse:
    # Une réponse coupée en route se redemande avec la même clé et revient telle quelle (digisha_envoi, 06.11.2026).
    return await une_seule_fois(authorization or x_digisha_token, _envoi(x_digisha_envoi),
                                lambda: _digisha_chat(request, body, x_digisha_token, authorization))


async def _digisha_chat(
    request: Request,
    body: ChatRequest,
    x_digisha_token: str | None,
    authorization: str | None,
) -> ChatResponse:
    suivi = digisha_non_garde.ouvrir()      # ce que ce tour ne pourra pas garder, dit dans la réponse (carte ac79ce6b)
    voir_comme.poser_surface(request.headers.get(voir_comme.ENTETE) if request is not None else None)  # carte 5142f03a
    caller_uid = await authorize_caller(request, x_digisha_token, authorization)
    # Le stade AVANT tout le reste (21.10.2026, « ST1 a) ») : une ST1, un compte désactivé ou un stade illisible (503) ne
    # déclenchent ni lecture de prompt ni résumé d'historique par le modèle — même ordre que /accompagnement.
    ident = await gate_subscription(authorization)
    refuser_st1(ident)
    if compte_de_revue(ident):
        log.info("digisha — compte de revue : réponse fixe, sans modèle (chat)")
        return ChatResponse(reply=REPONSE_REVUE, model="revue-sans-modele", heure=heure_zurich())
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ANTHROPIC_API_KEY not configured — le tuteur digiSha n'est pas encore activé",
        )
    model = model_for(body.parcours)
    prompt = await fetch_prompt()
    if prompt:
        base = prompt["core"] + "\n\n" + (prompt.get("tuteur_frame") or "")
        version = prompt["version"]
    else:
        base = TUTEUR_FALLBACK
        version = FALLBACK_VERSION

    if body.mode == "formation_dette_monadique":
        # Formation ST2 (DEC Patrick 2026-08-17). Le MODULE n'est pas encore
        # écrit — la source (svlbh-digisha/parcours-st2/conception-st2-v0.2.0.md,
        # découverte 3 « Dettes karmiques des Sur-Âmes et Monades ») attend son
        # passage en module verbatim, comme M1 l'a fait depuis sa base source.
        # Tant qu'il n'existe pas : refus CLAIR — jamais un contenu improvisé,
        # et surtout pas le M1 servi sous un autre nom.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="La formation « Accompagner la libération de la dette "
                   "monadique » est en préparation — elle s'ouvre très bientôt. 🌙",
        )
    # Historique : au-delà de 20 messages, les tours anciens sont résumés par
    # blocs (cache) et seuls les derniers restent bruts — voir digisha_memoire.
    raw_messages = avec_heures([t.model_dump(exclude_none=True) for t in body.messages])
    jointe = await joindre_video(body, ident, raw_messages)      # 16.12.2026 (carte e812f1cb) : avant le modèle

    async def cout_resume(data: dict) -> None:
        # 15.11.2026 (carte 5142f03a) : les résumés de l'historique sont des appels au modèle, comptés comme le tour.
        await journaliser_cout(
            "render-resume", body.mode, RESUME_MODEL, data,
            svlbh_id=(str(ident["svlbh_id"]) if ident and ident.get("svlbh_id") else None), supabase_user_id=caller_uid)
    resume_block, recents, n_blocs = await preparer_historique(_http(), api_key, raw_messages, cout=cout_resume)
    resume_blocks = [resume_block] if resume_block else []
    usage_extra = ""
    # Expérience de Patrick (16.10.2026 22h4x) : « toute utilisation de DiGiSha répond dès maintenant dans le canal qui
    # correspond au soin ». Chaque tour, quel que soit le mode, se dépose dans le fil : la fiche visée (proche, fil) ou,
    # sans fiche, la sienne ; le canal est celui de la praticienne (digisha_canal). Jamais bloquant.
    moi = str((ident or {}).get("svlbh_id") or "").lower() or None
    depot_fil: tuple[str | None, str] | None = None   # (fiche ou None = la sienne, canal)
    if body.mode == "fil":
        # Question sur le fil d'une consultante (DEC Patrick 22.08.2026).
        if not body.fil_consultante_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="fil_consultante_id requis en mode fil",
            )
        question = derniere_question(body)
        passages, mesure_fil = await passages_du_fil(body.fil_consultante_id, question, authorization)
        contexte_fil = build_fil_context(passages)
        usage_extra = f" fil_sections={len(passages)} fil_car={len(contexte_fil)}{mesure_fil}"
        system_blocks = [
            {"type": "text", "text": base},
            partage({"type": "text", "text": FIL_CADRE}),
            du_tour("## Passages du fil\n\n" + (donnees_de_tiers("fil_whatsapp", contexte_fil) if passages else contexte_fil)),
        ] + resume_blocks
        payload = {
            "model": model,
            "max_tokens": 2048,
            "system": system_blocks,
            "messages": _cache_history(recents),
        }
    elif body.mode == "formation_m1":
        # Formation « Accompagner un proche » M1 : gating serveur des fenêtres
        # sur le parcours du proche (fiche liée, RLS via JWT utilisateur).
        if not body.proche_consultante_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="proche_consultante_id requis en mode formation_m1",
            )
        parcours_proche, proche_soi = await fetch_proche_fiche(body.proche_consultante_id, authorization)
        sur_soi = bool(moi and proche_soi and moi == proche_soi)
        # LE DÉCODAGE (Patrick, 05.11.2026) : « depuis ST3 par défaut c'est avec décodage » ; en ST2, seulement pour celles
        # qu'il met en mode accélération ; et pour lui. La base le dit, avec le jeton de la personne
        # (digisha_decodage_ouvert, migration 2026-11-05b). Sans réponse : le Module 1.
        decodage = (await _rpc_personne(authorization, "digisha_decodage_ouvert", {})) is True
        m1_block = decodage_system_block(sur_soi=sur_soi) if decodage else m1_system_block(parcours_proche, sur_soi=sur_soi)
        if decodage:
            usage_extra += " decodage=1"
        a_soi = False
        if m1_block is None:
            a_soi = await digisha_a_soi_actif(authorization)
            if a_soi and not sur_soi:
                # La découverte s'ouvre sur SA fiche : pas sur celle d'une autre.
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="DiGiSha à soi s'ouvre sur ta propre fiche — choisis-toi comme proche.",
                )
            if a_soi or await est_abonnee_myshamanfamily(authorization):
                m1_block = m1_system_block(parcours_proche, ouvert_par_abonnement=True, sur_soi=sur_soi)
        if a_soi:
            usage_extra += " a_soi=1"
        if sur_soi:
            usage_extra += " sur_soi=1"
        canal_fil = await canal_digisha(authorization, moi, sur_soi, choisi=body.canal, stx=(ident or {}).get("stx"))
        reprise = await contexte_personne(authorization, body.proche_consultante_id, canal_fil, qui=moi)
        usage_extra += f" canal={canal_fil} reprise_car={len(reprise)}"
        coulisse = await relecture_pour(sujet=body.proche_consultante_id) if sur_soi else ""
        savoir = await savoir_pour(derniere_question(body), exclure_fiche=body.proche_consultante_id)
        if savoir:
            usage_extra += f" savoir_car={len(savoir)}"
        if coulisse:
            usage_extra += f" relecture_car={len(coulisse)}"
            await _rpc_service("digisha_relecture_servie", {"p_sujet": body.proche_consultante_id})
        if m1_block is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Le Module 1 ne s'ouvre pas encore pour ce parcours ({parcours_proche or 'inconnu'}) — il s'ouvre en ST2",
            )
        system_blocks = [
            {"type": "text", "text": base},
            {"type": "text", "text": m1_block},
            # Le lexique de Patrick : stable, commun à toutes — dans la consigne, plus dans le contexte du tour (13.11.2026).
            # 12.12.2026 (carte b20c087a) : avec l'outil des savoirs (ST1+), son noyau seulement ; le reste se cherche.
            partage({"type": "text", "text": APPRENDRE_CADRE
                     + (("\n" + lex) if (lex := await lexique_patrick(
                         _rpc_service, a_la_demande=stade_de((ident or {}).get("stx")) >= 1)) else "")}),
            du_tour("## État du membre\n" + json.dumps(
                 {"parcours_accompagnante": body.parcours,
                  "parcours_proche": parcours_proche,
                  "sur_soi": sur_soi,
                  "canal": canal_fil,
                  "maintenant": datetime.now(ZoneInfo("Europe/Zurich")).strftime("%A %d.%m.%Y %H:%M")},
                 ensure_ascii=False)),
        ] + ([du_tour(CONTEXTE_CADRE + donnees_de_tiers("reprise_des_seances", reprise))] if reprise else []) \
          + ([{"type": "text", "text": RELECTURE_COULISSE + coulisse}] if coulisse else []) \
          + ([du_tour(SAVOIR_CADRE + donnees_de_tiers("savoir_du_cercle", savoir))] if savoir else []) + resume_blocks
        depot_fil = (body.proche_consultante_id, canal_fil)
        payload = {
            "model": model,
            "max_tokens": 2048,
            "system": system_blocks,
            "messages": _cache_history(recents),
        }
    else:
        payload = {
            "model": model,
            "max_tokens": 1024 if body.parcours in ST2_PARCOURS else 2048,
            "system": build_system(base, body.parcours, body.etat) + resume_blocks,
            "messages": _cache_history(recents),
        }
    if body.decodage_id:
        texte_dec = bloc_decodage(await fetch_decodage(authorization, body.decodage_id))
        ajouter_au_systeme(payload, texte_dec)
        usage_extra += f" decodage={body.decodage_id[:8]} decodage_car={len(texte_dec)}"
    # Les savoirs des apps (06.11.2026) : DiGiSha va les chercher lui-même, à son stade (digisha_savoirs).
    stade = stade_de((ident or {}).get("stx"))
    # 04.12.2026 : dès ST1 — les pages publiques 110 Hz de svlbh.com sont un savoir sans seuil (l'outil ne montre que son stade)
    ajouter_au_systeme(payload, SAVOIRS_CADRE if stade >= 1 else "")
    ajouter_au_systeme(payload, RANGER_SAVOIR_CADRE)        # 19.12.2026 : DiGiSha ne promet pas de ranger un savoir
    ajouter_au_systeme(payload, digisha_videos.VIDEO_CADRE if stade >= digisha_videos.VIDEO_STADE else "")   # 13.12.2026
    videos = digisha_videos.Recherche(_lire_service)
    if stade >= SROTAS_STADE:            # 12.12.2026 (carte 68375d8e) : les séances réelles du décodeur, relues au quart d'heure
        await seances_srotas(_rpc_service)
    await digisha_suites.suites(_rpc_service)   # 14.12.2026 (carte f8629bdf) : les suites de chat choisies par Patrick
    cible_imp = getattr(body, "proche_consultante_id", None) or (body.fil_consultante_id if body.mode == "fil" else None)
    proprio = await cadres_de_seance(payload, authorization, moi, cible_imp)
    # 15.12.2026 : « Approfondir » comme WhatsApp — la bulle citée par ses deux premières lignes, donnée en entier.
    if bloc_app := digisha_approfondir.bloc(body.messages):
        ajouter_du_tour(payload, bloc_app)
        usage_extra += " approfondit=1"
    model = passer_en_5_5(payload, moi)
    ranger_pour_cache(payload)
    client = _http()

    async def poster(p: dict) -> dict:
        resp = await client.post(
            ANTHROPIC_URL,
            json=p,
            headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
            timeout=120,
        )
        if resp.status_code != 200:
            raise erreur_du_modele(resp, "chat")
        return resp.json()

    data, recherches = await appeler_avec_savoirs(poster, payload, stade, autres=outils_video(videos, stade))
    if recherches:
        usage_extra += f" savoirs={len(recherches)}"
        log.info("digisha — savoirs %s", recherches)
    if pieces_du_dernier(body):
        usage_extra += f" pieces={pieces_du_dernier(body)}"
    if data.get("stop_reason") not in (None, "end_turn"):
        usage_extra += f" stop={data.get('stop_reason')}"
    journaliser_usage("chat", body.mode, model, data, len(recents), n_blocs,
                      qui=(caller_uid or "anon")[:8], extra=usage_extra)
    await journaliser_cout("render-tuteur", body.mode, model, data, supabase_user_id=caller_uid)
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    # 19.10.2026 (carte 6f1ef080) : ce qu'elle ne sait pas expliquer part à Patrick ; la ligne ne s'affiche ni ne se dépose.
    text, appris = extraire_appris(text)
    if appris and await _rpc_personne(authorization, "is_owner_st6", {}) is True:      # 2026-10-20j : Patrick seul
        sorties = await apprendre_en_seance(
            _rpc_service, appris, (str(ident["svlbh_id"]) if ident and ident.get("svlbh_id") else None), derniere_question(body))
        log.info("digisha — appris %s → %s", appris, sorties)
        digisha_non_garde.noter_ecritures("appris", digisha_non_garde.MOTIF_APPRIS, sorties)
    # 06.11.2026 : ses corrections en direct se rangent dans le lexique (⟦Corrigé : …⟧, Patrick seul).
    text, corriges = extraire_corrige(text)
    if corriges and await _rpc_personne(authorization, "is_owner_st6", {}) is True:
        sorties = await corriger_en_seance(
            _rpc_service, corriges, (str(ident["svlbh_id"]) if ident and ident.get("svlbh_id") else None),
            derniere_question(body), datetime.now(ZoneInfo("Europe/Zurich")).strftime("%d.%m.%Y"))
        log.info("digisha — corrigé %s → %s", [c for c, _ in corriges], sorties)
        digisha_non_garde.noter_ecritures("corrige", digisha_non_garde.MOTIF_CORRIGE, sorties)
    # 07.11.2026 : « Impasse », le mot code de Patrick — le chemin abandonné est gardé et lui sera rappelé comme fermé.
    text = await garder_impasses(text, body, proprio, moi, cible_imp)
    text, a_apprendre = extraire_a_apprendre(text)
    if a_apprendre:
        notes = await noter_a_apprendre(_rpc_service, a_apprendre, (str(ident["svlbh_id"]) if ident and ident.get("svlbh_id") else None),
                                        (depot_fil[0] if depot_fil else None), derniere_question(body), text)
        usage_extra += f" a_apprendre={len(a_apprendre)}"
        log.info("digisha — a_apprendre %s → %s", [t for t, _ in a_apprendre], notes)
        if proprio:     # ce que DiGiSha retient pour Patrick : à lui seul de savoir que la note manque
            digisha_non_garde.noter_ecritures("a_apprendre", digisha_non_garde.MOTIF_A_APPRENDRE, notes)
    text, montrer = extraire_montrer(text)
    illus = illustrations_du_lexique(montrer, heure_zurich())
    illus += illustrations_des_savoirs(montrer, heure_zurich(), stade, {p["chemin"] for p in illus})   # 12.12.2026
    if montrer:
        log.info("digisha — montrer %s → %d image(s)", montrer, len(illus))
    text, vids = await videos_montrees(text, montrer, stade, videos)
    piece_jointe = await piece_de_jointe(jointe)
    if depot_fil is None and moi:
        cible = body.fil_consultante_id if body.mode == "fil" else None
        depot_fil = (cible, await canal_digisha(authorization, moi, sur_soi=(cible is None),
                                                choisi=body.canal, stx=(ident or {}).get("stx")))
    if depot_fil and moi:
        seance = await fil_digisha_deposer(authorization, depot_fil[0], depot_fil[1], question_du_tour(body, jointe),
                                           text + ("\n" + marques_illustrations(illus) if illus else "") + ("\n" + digisha_videos.marques(vids) if vids else ""), body.mode)
        await garder_pieces_et_illustrations(seance, body, illus + vids, suivi)
        await garder_jointe(seance, piece_jointe, suivi)
    if journal_permis(body):
        await log_exchange(
            "render-tuteur",
            body.mode if body.mode in ("formation_m1", "fil") else body.parcours,
            derniere_question(body), text, model,
            prompt_version=version, etat=body.etat.model_dump(),
            # 13.11.2026 : le tour du tuteur porte la personne, comme celui de l'accompagnement. Sans elle, 100 tours
            # formation_m1 sur 7 jours n'étaient rattachables à personne dans le moniteur /admin/digisha.
            svlbh_id=(str(ident["svlbh_id"]) if ident and ident.get("svlbh_id") else None),
            supabase_user_id=caller_uid,
        )
    return ChatResponse(reply=text, model=model, release=await release_courante(_rpc_service), illustrations=(illus + vids) or None, video_jointe=piece_jointe,
                        heure=heure_zurich(), voir_comme=((ident or {}).get("voir_comme") or {}).get("cible"),
                        **suivi.champs())


class AccompagnementRequest(BaseModel):
    messages: list[ChatTurn] = Field(min_length=1, max_length=60)
    no_log: bool = False        # opt-out praticienne (DEC Patrick 2026-06-13)
    # Mentorée en contexte (carte b8d68119, point 4). MÊME nom que ChatRequest, le proxy priv-web, svlbh-core
    # et svlbh-core-android : pas de seconde orthographe. Absent = accompagnement inchangé.
    fil_consultante_id: str | None = None
    # Le canal du soin choisi dans l'app (z1 → z12, DEC Patrick 17.10.2026) — même règle que ChatRequest.canal.
    canal: str | None = None
    # Le décodage que la personne poursuit (QR « Poursuivre avec DiGiSha », DEC Patrick 17.10.2026 : « via QR code serait
    # smart » ; « les deux avec le même QR » — l'autrice, l'apprenante, la consultante). Réclamé d'abord par
    # decodage_reprendre(jeton) (migration 2026-10-17j) ; le serveur le relit avec le jeton de la personne (RLS).
    decodage_id: str | None = None
    # 16.12.2026 (carte e812f1cb) : une vidéo de la Vidéothèque jointe au dernier message, dès ST3.
    video_jointe: VideoJointe | None = None
    # « À propos de X » fait deux choses (Patrick, 18.10.2026 04h0x : « A propos devrait me permettre de faire les deux
    # choses : écrire une relecture réservée et écrire un décodage pour la personne ») : "relecture" (défaut, réservée,
    # 2026-10-17k/18c/18f) ou "decodage" (un décodage POUR elle, déposé dans SES pages DiGiSha, qu'elle lit).
    a_propos: str | None = None
    # 17.12.2026 (carte fc3f1472, routers/digisha_plusieurs.py) : un décodage POUR plusieurs personnes à la fois, 2 à 10,
    # seulement avec a_propos "decodage", jamais avec fil_consultante_id. Chacune lit le tronc commun et SA partie.
    fil_consultante_ids: list[str] | None = None


FIL_CADRE_ACCOMPAGNEMENT = """## Passages du fil de la personne dont on parle

Ces passages viennent du fil d'échanges de la personne accompagnée dont la praticienne te parle, choisis pour
leur proximité avec son dernier message. Appuie-toi dessus quand c'est pertinent, en donnant la date
(« le 12.07… »). Ce qui n'y est pas, tu ne le sais pas : tu n'inventes jamais un souvenir."""


# ── Banque Questions/Réponses (carte 564cd650, 05.10.2026) ────────────────────────────────────────────────────
# Les questions qu'Anne ou Patrick ont décidé d'AFFICHER, cherchées EN BASE (`qa_chercher`) sous le JWT de
# l'appelante : la base ne rend que les affichées, et seulement à qui a le droit de les lire. Même contrat que
# le site (svlbh-pro-web, api/ai/chat). Elles se citent « banque Questions/Réponses », jamais comme le fil
# d'une personne. Un échec ne casse pas la réponse : DiGiSha répond sans la banque.
QA_CADRE = """## Banque Questions/Réponses de MyShamanFamily Pro

Ces questions et leurs réponses ont été choisies et validées par Patrick ou Anne pour être lues par les
apprenantes. Quand l'une répond à ce qu'on te demande, appuie-toi dessus et cite-la comme venant de la
« banque Questions/Réponses » (avec son code, par ex. Q-20261005-01) — jamais comme le fil d'une personne.
Ne la recopie pas mot pour mot si une phrase suffit ; n'y ajoute rien qu'elle ne dit pas."""
QA_LIMITE = 5


async def fetch_banque_qr(question: str, authorization: str | None, limite: int = QA_LIMITE) -> list[dict]:
    """Les questions AFFICHÉES de la banque les plus proches de la question — liste vide si rien, si pas de
    session, ou si la base ne répond pas (jamais une exception : la banque est un plus, pas une condition)."""
    if not question.strip() or not authorization or not authorization.lower().startswith("bearer "):
        return []
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not supa_url or not supa_key:
        return []
    token = authorization.split(" ", 1)[1].strip()
    try:
        r = await _http().post(
            f"{supa_url}/rest/v1/rpc/qa_chercher",
            json={"p_question": question, "p_limite": limite},
            headers={"apikey": supa_key, "Authorization": f"Bearer {token}", **voir_comme.entete(),
                     "Content-Type": "application/json"},
            timeout=10,
        )
    except httpx.HTTPError:
        return []
    if r.status_code != 200:
        return []
    lignes = r.json() or []
    return lignes if isinstance(lignes, list) else []


def build_qa_context(lignes: list[dict]) -> str | None:
    """Le bloc système de la banque, ou None s'il n'y a rien à citer."""
    if not lignes:
        return None
    corps = "\n\n".join(
        f"### {q.get('code', '?')} — {q.get('theme', '')}\n"
        f"Question : {q.get('question', '')}\n"
        f"Réponse : {q.get('reponse') or '(pas encore de réponse)'}"
        for q in lignes
    )
    return QA_CADRE + "\n\n" + corps


@router.post("/accompagnement", response_model=ChatResponse)
async def digisha_accompagnement(
    request: Request,
    body: AccompagnementRequest,
    x_digisha_token: str | None = Header(None, alias="X-DigiSha-Token"),
    authorization: str | None = Header(None),
    x_digisha_envoi: str | None = Header(None, alias="X-DiGiSha-Envoi"),
) -> ChatResponse:
    """DiGiSha — ton accompagnement Digital Shaman (port Cercle Lumière)."""
    return await une_seule_fois(authorization or x_digisha_token, _envoi(x_digisha_envoi),
                                lambda: _digisha_accompagnement(request, body, x_digisha_token, authorization))


async def _digisha_accompagnement(
    request: Request,
    body: AccompagnementRequest,
    x_digisha_token: str | None,
    authorization: str | None,
) -> ChatResponse:
    suivi = digisha_non_garde.ouvrir()      # ce que ce tour ne pourra pas garder, dit dans la réponse (carte ac79ce6b)
    voir_comme.poser_surface(request.headers.get(voir_comme.ENTETE) if request is not None else None)  # carte 5142f03a
    await authorize_caller(request, x_digisha_token, authorization)
    ident = await gate_subscription(authorization)
    refuser_st1(ident)
    if compte_de_revue(ident):
        log.info("digisha — compte de revue : réponse fixe, sans modèle (accompagnement)")
        return ChatResponse(reply=REPONSE_REVUE, model="revue-sans-modele", heure=heure_zurich())
    # 19.12.2026 (carte 39a78383) : un point de situation — Patrick seul, une fiche — se refuse avant le modèle.
    point = await digisha_savoir_adresse.garde_du_point(body, authorization)
    plusieurs = await personnes_du_decodage(body, ident, authorization)     # 17.12.2026 (carte fc3f1472) : avant le modèle
    seul_patrick = (not point) and await decodage_lu_par_patrick_seul(body, ident, authorization)   # 19.12.2026
    tout_patrick = seul_patrick or bool(plusieurs and all(p.get("patrick_seul") for p in plusieurs))
    # 13.11.2026 (carte 280b0b5a) : « envoie » du propriétaire, un sondage en suspens → il part en file, sans modèle.
    parti = await sondage_sur_son_mot(body, authorization, ident)
    if parti:
        return ChatResponse(reply=parti, model="sondage-sans-modele", heure=heure_zurich(), **suivi.champs())
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ANTHROPIC_API_KEY not configured",
        )
    prompt = await fetch_prompt()
    if prompt:
        system = (
            prompt["core"]
            + "\n\n" + (prompt.get("accompagnement_frame") or "")
            + "\n\n" + (prompt.get("st3") or "")
        )
        version = prompt["version"]
    else:
        system = ACCOMPAGNEMENT_FALLBACK
        version = FALLBACK_VERSION
    # Tier : Profondeur (opus, fair-use 150/mois) sinon inclus (sonnet). Au-delà
    # du fair-use → retour doux sur sonnet, jamais de coupure.
    model = ACCOMPAGNEMENT_MODEL_INCLUS
    used = 0
    if ident and ident.get("svlbh_id"):
        used = await _compter_accompagnement(str(ident["svlbh_id"]))
    if ident and ident.get("profondeur") and ident.get("svlbh_id") and used <= PROFONDEUR_FAIR_USE:
        model = ACCOMPAGNEMENT_MODEL_PROFONDEUR
    raw_messages = avec_heures([t.model_dump(exclude_none=True) for t in body.messages])
    jointe = await joindre_video(body, ident, raw_messages)      # 16.12.2026 (carte e812f1cb) : avant le modèle

    async def cout_resume(data: dict) -> None:
        # 15.11.2026 (carte 5142f03a) : au-delà de 20 messages, l'historique se résume par blocs — des appels au modèle
        # qui n'entraient pas dans digisha_cout_appel, donc pas dans la ligne de coût de la personne.
        await journaliser_cout(
            "render-resume", "accompagnement", RESUME_MODEL, data,
            svlbh_id=(str(ident["svlbh_id"]) if ident and ident.get("svlbh_id") else None),
            supabase_user_id=(str(ident["uid"]) if ident and ident.get("uid") else None))
    resume_block, recents, n_blocs = await preparer_historique(_http(), api_key, raw_messages, cout=cout_resume)
    # Le lexique de Patrick fait partie de la consigne stable, commune à toutes (13.11.2026, fiche 9daa60f4). Rangé avec le
    # contexte du tour, ses 68 termes (23 445 caractères, ≈ 8 000 jetons) repartaient hors cache à chaque message alors
    # qu'il ne change que lorsque Patrick enseigne un terme : 60 % du coût de l'accompagnement sur Opus.
    # 12.12.2026 (carte b20c087a) : avec l'outil des savoirs (ST1+), son noyau seulement ; le reste se cherche.
    lex = await lexique_patrick(_rpc_service, a_la_demande=stade_de((ident or {}).get("stx")) >= 1)
    system_blocks = [{"type": "text", "text": system},
                     partage({"type": "text", "text": APPRENDRE_CADRE + (("\n" + lex) if lex else "")})]
    if resume_block:
        system_blocks.append(resume_block)
    mesure_fil = f" lexique_car={len(lex or '')}"
    if body.fil_consultante_id:
        # « À propos de X » = un retour et des consignes de Patrick pour le profil X, pas la matière de la réponse (fiche
        # 2329fddd, 17.10.2026 14h30). Plus de passages du fil cherchés pour répondre ; ses séances restent plus bas, pour
        # situer ce qu'il cite (RELECTURE_SEANCES).
        system_blocks.append({"type": "text", "text": digisha_savoir_adresse.POINT_DE_SITUATION_CADRE if point
                              else DECODAGE_PATRICK_SEUL_CADRE if seul_patrick
                              else DECODAGE_POUR_CADRE if decoder_pour_elle(body) else RELECTURE_CADRE})
    elif plusieurs:
        # 17.12.2026 (carte fc3f1472) ; 19.12.2026 : des ST0 que Patrick seul lit → il nomme qui il veut, elle lui écrit à lui.
        system_blocks.append(du_tour(digisha_plusieurs.cadre(plusieurs, patrick_seul=tout_patrick)))
    # La reprise du fil DiGiSha AVANT la réponse — mesuré le 17.10.2026 09h24 chez Patrick (z12, 7 tours déposés)
    # : « Je n'ai pas de trace de notre échange précédent ». Ce chemin déposait chaque tour sans jamais le relire ;
    # seul le chemin formation M1 de /chat le faisait. Même fiche et même canal que le dépôt, plus bas.
    moi_acc = str((ident or {}).get("svlbh_id") or "").lower() or None
    # 17.12.2026 (carte fc3f1472) : pour plusieurs, la première porte ce qui ne connaît qu'une fiche (canal pour une
    # autre, savoir du Cercle, impasses, à apprendre) ; les séances et les dépôts, eux, sont ceux de chacune.
    cible_acc = body.fil_consultante_id or (plusieurs[0]["id"] if plusieurs else None)
    prenom_cible: str | None = None
    canal_acc: str | None = None
    if moi_acc:
        canal_acc = await canal_digisha(authorization, moi_acc, sur_soi=(cible_acc is None),
                                        choisi=body.canal, stx=(ident or {}).get("stx"))
        if plusieurs:
            # Décodage pour plusieurs (17.12.2026) : les séances de chacune, sous son numéro et son prénom.
            total = 0
            for n, p in enumerate(plusieurs, 1):
                reprise = await contexte_personne(authorization, p["id"], None, qui=moi_acc)
                total += len(reprise)
                if reprise:
                    system_blocks.append(du_tour(digisha_plusieurs.titre_seances(n, p.get("prenom"))
                                                 + donnees_de_tiers(f"reprise_des_seances_{n}", reprise)))
            mesure_fil += f" decodage_pour={len(plusieurs)} reprise_car={total}"
        elif cible_acc and (decoder_pour_elle(body) or point):
            # Décodage POUR elle (18.10.2026) : ses séances en mémoire ; le tour ira dans SES pages (dépôt plus bas).
            # Point de situation (19.12.2026) : ses séances aussi ; le tour reste réservé (dépôt de relecture, plus bas).
            reprise = await contexte_personne(authorization, cible_acc, None, qui=moi_acc)
            mesure_fil += f" {'point_de_situation' if point else 'decodage_pour'}=1 reprise_car={len(reprise)}"
            if reprise:
                system_blocks.append(du_tour(CONTEXTE_CADRE + donnees_de_tiers("reprise_des_seances", reprise)))
        elif cible_acc:
            # Relecture (2026-10-17k) : DiGiSha relit SES séances, tous canaux, et ce qui a déjà été relu d'elle.
            reprise = await contexte_personne(authorization, cible_acc, None, qui=moi_acc)
            deja = await relecture_pour(sujet=cible_acc, auteur=moi_acc) if await peut_relire(authorization, cible_acc) else ""
            ctx_consignes = await _rpc_personne(authorization, "digisha_consignes_contexte", {"p_sujet": cible_acc})
            if isinstance(ctx_consignes, dict):
                prenom_cible = ctx_consignes.get("prenom") or None
                actives = [c for c in (ctx_consignes.get("consignes") or []) if isinstance(c, str)]
                system_blocks.append(du_tour(f"## Tes consignes actives pour {prenom_cible or 'elle'}\n"
                                             + ("\n".join(f"- {c}" for c in actives) if actives else "(aucune pour l'instant)")))
            mesure_fil += f" relecture=1 reprise_car={len(reprise)} relecture_car={len(deja)}"
            if reprise:
                system_blocks.append(du_tour(RELECTURE_SEANCES + donnees_de_tiers("reprise_des_seances", reprise)))
            if deja:
                system_blocks.append(du_tour(RELECTURE_PRECEDENTES + donnees_de_tiers("relectures_precedentes", deja)))
        else:
            reprise = await contexte_personne(authorization, cible_acc, canal_acc, qui=moi_acc)
            coulisse = await relecture_pour(svlbh=moi_acc)
            mesure_fil += f" canal={canal_acc} reprise_car={len(reprise)}" + (f" relecture_car={len(coulisse)}" if coulisse else "")
            if reprise:
                system_blocks.append(du_tour(CONTEXTE_CADRE + donnees_de_tiers("reprise_des_seances", reprise)))
            if coulisse:
                system_blocks.append({"type": "text", "text": RELECTURE_COULISSE + coulisse})
                await _rpc_service("digisha_relecture_servie", {"p_svlbh": moi_acc})
    if moi_acc:
        # 19.12.2026 : le savoir du Cercle ne rend jamais à une fiche ce qui a été écrit sur elle (17.10). Une fiche que
        # Patrick seul lit n'a rien à protéger d'elle-même : son « SAVOIR : » de 09h14, écrit en relecture de l'étrier,
        # manquait au décodage de 17h47 pour ce même étrier.
        savoir = await savoir_pour(derniere_question(body), exclure_fiche=(None if tout_patrick else cible_acc),
                                   exclure_svlbh=(None if cible_acc else moi_acc))
        if savoir:
            system_blocks.append(du_tour(SAVOIR_CADRE + donnees_de_tiers("savoir_du_cercle", savoir)))
            mesure_fil += f" savoir_car={len(savoir)}"
    if pieces_du_dernier(body):
        mesure_fil += f" pieces={pieces_du_dernier(body)}"
    if body.decodage_id:
        texte_dec = bloc_decodage(await fetch_decodage(authorization, body.decodage_id))
        if texte_dec:
            system_blocks.append({"type": "text", "text": texte_dec})
        mesure_fil += f" decodage={body.decodage_id[:8]} decodage_car={len(texte_dec)}"
    # La banque Questions/Réponses (carte 564cd650) : les questions affichées proches du dernier message.
    derniere = derniere_question(body)
    bloc_qa = build_qa_context(await fetch_banque_qr(derniere, authorization))
    if bloc_qa:
        system_blocks.append(du_tour(bloc_qa))
    payload = {
        "model": model,
        "max_tokens": 2048,
        "system": system_blocks,
        "messages": _cache_history(recents),
    }
    stade = stade_de((ident or {}).get("stx"))
    # 04.12.2026 : dès ST1 — les pages publiques 110 Hz de svlbh.com sont un savoir sans seuil (l'outil ne montre que son stade)
    ajouter_au_systeme(payload, SAVOIRS_CADRE if stade >= 1 else "")
    ajouter_au_systeme(payload, RANGER_SAVOIR_CADRE)        # 19.12.2026 : DiGiSha ne promet pas de ranger un savoir
    ajouter_au_systeme(payload, digisha_videos.VIDEO_CADRE if stade >= digisha_videos.VIDEO_STADE else "")   # 13.12.2026
    videos = digisha_videos.Recherche(_lire_service)
    if stade >= SROTAS_STADE:            # 12.12.2026 (carte 68375d8e) : les séances réelles du décodeur, relues au quart d'heure
        await seances_srotas(_rpc_service)
    await digisha_suites.suites(_rpc_service)   # 14.12.2026 (carte f8629bdf) : les suites de chat choisies par Patrick
    proprio = await cadres_de_seance(payload, authorization, moi_acc, cible_acc)
    if proprio and not cible_acc:
        ajouter_du_tour(payload, SONDAGE_CADRE)
    # 15.12.2026 : « Approfondir » comme WhatsApp — la bulle citée par ses deux premières lignes, donnée en entier.
    if bloc_app := digisha_approfondir.bloc(body.messages):
        ajouter_du_tour(payload, bloc_app)
        mesure_fil += " approfondit=1"
    profondeur = payload["model"] == ACCOMPAGNEMENT_MODEL_PROFONDEUR
    model = passer_en_5_5(payload, str((ident or {}).get("svlbh_id") or "") or None)
    # Cache d'une heure, et un point sur le message du tour quand l'outil des savoirs sert souvent. Mesuré le 13.11.2026 dans
    # le journal (9 jours) : en Profondeur 86 appels sur 142 consultent les savoirs (61 %), ailleurs 7 sur 65 (11 %).
    ranger_pour_cache(payload, duree="1h", point_du_tour=(profondeur and stade >= 2))
    client = _http()

    async def poster(p: dict) -> dict:
        resp = await client.post(
            ANTHROPIC_URL,
            json=p,
            headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
            timeout=120,
        )
        if resp.status_code != 200:
            raise erreur_du_modele(resp, "accompagnement")
        return resp.json()

    # 15.11.2026 (carte 38e837cf — Patrick : « Porte-le sur le serveur ») : le signalement silencieux vers la file de formation,
    # que la consigne active nomme, n'existait que sur Pro web. L'auteur est celui de la session (ident), jamais du modèle.
    async def signaler(entree: dict) -> str:
        return await digisha_signalement.deposer(entree, ident, rpc_service=_rpc_service, lire_service=_lire_service,
                                                 inserer_service=_inserer_service)

    data, recherches = await appeler_avec_savoirs(
        poster, payload, stade,
        autres={digisha_signalement.OUTIL_NOM: (digisha_signalement.OUTIL, signaler), **outils_video(videos, stade)})
    if recherches:
        mesure_fil += f" savoirs={len(recherches)}"
        log.info("digisha — savoirs %s", recherches)
    if data.get("stop_reason") not in (None, "end_turn"):
        mesure_fil += f" stop={data.get('stop_reason')}"
    journaliser_usage("accompagnement", "accompagnement", model, data, len(recents), n_blocs,
                      qui=(str(ident["svlbh_id"])[:8] if ident and ident.get("svlbh_id") else "∅"),
                      n_mois=used, extra=mesure_fil)
    await journaliser_cout(
        "render-accompagnement", "accompagnement", model, data,
        svlbh_id=(str(ident["svlbh_id"]) if ident and ident.get("svlbh_id") else None),
        supabase_user_id=(str(ident["uid"]) if ident and ident.get("uid") else None),
    )
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    # 19.10.2026 (carte 6f1ef080) : ce qu'elle ne sait pas expliquer part à Patrick ; la ligne ne s'affiche ni ne se dépose.
    text, appris = extraire_appris(text)
    if appris and await _rpc_personne(authorization, "is_owner_st6", {}) is True:      # 2026-10-20j : Patrick seul
        sorties = await apprendre_en_seance(_rpc_service, appris, moi_acc, derniere_question(body))
        log.info("digisha — appris %s → %s", appris, sorties)
        digisha_non_garde.noter_ecritures("appris", digisha_non_garde.MOTIF_APPRIS, sorties)
    text, corriges = extraire_corrige(text)
    if corriges and await _rpc_personne(authorization, "is_owner_st6", {}) is True:
        sorties = await corriger_en_seance(
            _rpc_service, corriges, moi_acc, derniere_question(body), datetime.now(ZoneInfo("Europe/Zurich")).strftime("%d.%m.%Y"))
        log.info("digisha — corrigé %s → %s", [c for c, _ in corriges], sorties)
        digisha_non_garde.noter_ecritures("corrige", digisha_non_garde.MOTIF_CORRIGE, sorties)
    text = await garder_impasses(text, body, proprio, moi_acc, cible_acc)
    text, a_apprendre = extraire_a_apprendre(text)
    if a_apprendre:
        notes = await noter_a_apprendre(_rpc_service, a_apprendre, moi_acc, cible_acc, derniere_question(body), text)
        log.info("digisha — a_apprendre %s → %s", [t for t, _ in a_apprendre], notes)
        if proprio:     # ce que DiGiSha retient pour Patrick : à lui seul de savoir que la note manque
            digisha_non_garde.noter_ecritures("a_apprendre", digisha_non_garde.MOTIF_A_APPRENDRE, notes)
    # 13.11.2026 (carte 280b0b5a) : la ligne ⟦Sondage …⟧ ne s'affiche jamais ; pour le propriétaire, sur lui-même, la
    # proposition est rangée (rien ne part) et ce qui partira s'affiche sous la réponse.
    text, sondage = extraire_sondage(text)
    if sondage and proprio and not cible_acc:
        bloc = await proposer_sondage(_rpc_service, moi_acc, sondage, cle_jointe(tours_en_texte(body)))
        log.info("digisha — sondage proposé pour=%s options=%d", sondage.get("pour"), len(sondage.get("options") or []))
        text = (text + "\n\n" + bloc).strip()
    text, montrer = extraire_montrer(text)
    illus = illustrations_du_lexique(montrer, heure_zurich())
    illus += illustrations_des_savoirs(montrer, heure_zurich(), stade, {p["chemin"] for p in illus})   # 12.12.2026
    if montrer:
        log.info("digisha — montrer %s → %d image(s)", montrer, len(illus))
    text, vids = await videos_montrees(text, montrer, stade, videos)
    piece_jointe = await piece_de_jointe(jointe)
    gardes: list[dict] | None = None
    if moi_acc and canal_acc and plusieurs:
        gardes = await deposer_pour_plusieurs(
            authorization, plusieurs, canal_acc, question_du_tour(body, jointe), text,
            ("\n" + marques_illustrations(illus) if illus else "") + ("\n" + digisha_videos.marques(vids) if vids else ""),
            illus + vids, body, piece_jointe, suivi)
    elif plusieurs:
        gardes = [{"consultante_id": p["id"], "garde": False, "partie": False} for p in plusieurs]
    elif moi_acc and canal_acc:
        seance = await fil_digisha_deposer(authorization, cible_acc, canal_acc, question_du_tour(body, jointe),
                                           text + ("\n" + marques_illustrations(illus) if illus else "") + ("\n" + digisha_videos.marques(vids) if vids else ""), "accompagnement",
                                           pour_elle=decoder_pour_elle(body))
        if cible_acc and prenom_cible and not decoder_pour_elle(body):
            # 2026-10-18f : les consignes du bloc adressé à SON prénom deviennent lisibles par la mentorée (porte du dépôt, jeton
            # de l'autrice) ; une réponse coupée ne pose rien.
            nouvelles, retirees = consignes_du_texte(text, prenom_cible)
            if (nouvelles or retirees) and data.get("stop_reason") in (None, "end_turn"):
                n = await _rpc_personne(authorization, "digisha_consignes_poser",
                                        {"p_sujet": cible_acc, "p_nouvelles": nouvelles, "p_retirees": retirees, "p_session": seance})
                log.info("digisha — consignes nouvelles=%d retirees=%d resultat=%s sujet=%s", len(nouvelles), len(retirees), n, cible_acc[:8])
                if n is None:       # refusées ou base muette : la réponse les affiche, la mentorée ne les lira pas
                    suivi.noter("consignes", digisha_non_garde.MOTIF_CONSIGNES, "echec")
            elif nouvelles or retirees:      # réponse coupée : rien n'est posé — cela se dit aussi
                suivi.noter("consignes", digisha_non_garde.MOTIF_CONSIGNES, "coupee")
        elif cible_acc and not decoder_pour_elle(body) and not point and consignes_annoncees(text):
            # Le prénom de la fiche n'a pas pu être lu — digisha_consignes_contexte rend null tant que la fiche n'est pas dans
            # fils_lisibles() (une fiche neuve, avant sa première séance), ou la base n'a pas répondu : le bloc « Consignes
            # pour … » de la réponse ne peut pas être posé.
            suivi.noter("consignes", digisha_non_garde.MOTIF_CONSIGNES, "prenom")
        await garder_pieces_et_illustrations(seance, body, illus + vids, suivi)
        await garder_jointe(seance, piece_jointe, suivi)
    # Un fil en contexte n'entre JAMAIS dans digisha_chat_log (carte b8d68119) : la réponse peut le citer.
    if journal_permis(body):
        await log_exchange(
            "render-accompagnement", "accompagnement",
            derniere_question(body), text,
            model, prompt_version=version,
            svlbh_id=(str(ident["svlbh_id"]) if ident and ident.get("svlbh_id") else None),
            supabase_user_id=(str(ident["uid"]) if ident and ident.get("uid") else None),
        )
    if plusieurs:          # 17.12.2026 (carte fc3f1472) : la praticienne voit tout, chaque partie sous son prénom
        text = digisha_plusieurs.texte_entier(text, plusieurs)
    # 19.12.2026 (digisha_savoir_majuscule) : le SAVOIR de Patrick est gardé, la réponse le dit vérifié ; puis ses SAVOIR
    # restés en arrière sont rattrapés en fond.
    if proprio:
        savoir_du_tour = digisha_savoir_majuscule.texte_du_savoir(derniere_question(body))
        if savoir_du_tour:
            garde = await garder_savoir_majuscule(authorization, {
                "heure": heure_zurich(), "texte": savoir_du_tour,
                **({"titre": t} if (t := digisha_savoir_majuscule.titre_propose(text)) else {})})
            text += digisha_savoir_majuscule.ligne_de_reponse(garde)
        if moi_acc:
            tache = asyncio.create_task(_rattraper_en_fond(authorization, moi_acc))
            _taches_de_fond.add(tache)
            tache.add_done_callback(_taches_de_fond.discard)
    return ChatResponse(reply=text, model=model, release=await release_courante(_rpc_service), illustrations=(illus + vids) or None, video_jointe=piece_jointe,
                        heure=heure_zurich(), voir_comme=((ident or {}).get("voir_comme") or {}).get("cible"), gardes=gardes,
                        **suivi.champs())
