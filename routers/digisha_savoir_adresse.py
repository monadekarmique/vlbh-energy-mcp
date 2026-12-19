"""Le savoir adressé (19.12.2026, cartes 39a78383, 040fd4ec, ed1b707d ; pose 2026-12-19c).

Patrick demande à DiGiSha un point de situation sur une fiche (/digisha/accompagnement, a_propos « point_de_situation »),
le relit et le corrige dans la conversation, puis le garde : il devient un savoir ADRESSÉ à une praticienne de la fiche,
lisible par elle, par Patrick, par les ST4 et ST5. Un message WhatsApp court, en son nom, porte le lien ; il part par
l'envoyeur local (pont-envois) après que Patrick a vu le texte exact. Chaque envoi et la première ouverture sont journalisés.

Contrat : docs/specs/savoir-adresse.md. Les droits sont ceux de la base : chaque appel porte le jeton de la personne, et les
fonctions de la pose refusent ce qui n'est pas permis (Patrick seul garde et envoie ; la destinataire, Patrick, une ST4 ou
ST5 lit). Le serveur ne lit jamais le numéro de la destinataire : la base le lit elle-même au moment de l'envoi.
"""
from __future__ import annotations

import logging
import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Header, HTTPException, Query, status
from pydantic import BaseModel, Field

from routers import digisha_suites

log = logging.getLogger("digisha")

router = APIRouter(prefix="/digisha/savoir-adresse", tags=["digiSha"])

A_PROPOS = "point_de_situation"
PONTS = ("z1", "z2", "z3", "z4")         # z5 reste à Patrick seul : jamais par ce circuit
# Patrick, 19.12.2026 (fenêtre digisha) : « un envoie est déposé sur le z1 de la Théreopezte St3+ » — une thérapeute ST3 et
# au-delà reçoit le savoir adressé sur z1, quel que soit le canal de sa fiche ; en dessous, le canal de sa fiche.
PONT_ST3 = "z1"
GRACE_S = 5                              # pont-envois attend 5 s avant de prendre une demande : le temps d'annuler
LIEN_SECONDES = 3600                     # les photos du savoir : un lien d'une heure
UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")

# Les erreurs de la base, telles que les fonctions de la pose les lèvent, en codes HTTP.
CODES = {"42501": status.HTTP_403_FORBIDDEN, "P0002": status.HTTP_404_NOT_FOUND,
         "22023": status.HTTP_422_UNPROCESSABLE_ENTITY, "23505": status.HTTP_409_CONFLICT,
         "P0001": status.HTTP_422_UNPROCESSABLE_ENTITY}

POINT_DE_SITUATION_CADRE = """## Un point de situation pour le cercle

Patrick te demande un point de situation sur la personne de cette fiche. Il l'adressera à une praticienne du cercle qui
la connaît (sa référente, celle qui l'accompagne). Écris-le dans ton style, pour cette praticienne : où elle en est, ce
que ses séances ont montré, ce que Patrick observe aujourd'hui, ce qui est à suivre. Appuie-toi sur ses séances
ci-dessous et sur ce que Patrick écrit ; ce qui n'y est pas, tu ne le sais pas.

Quand Patrick te demande d'enlever, d'ajouter ou de mettre quelque chose avant, réécris le point de situation EN ENTIER,
corrigé : ta dernière réponse est toujours la version complète, jamais un morceau ni un commentaire sur ce qui a changé.
Tu ne gardes rien et tu n'envoies rien toi-même : Patrick garde la version avec « Garder » dans son app, puis choisit à
qui l'envoyer."""


def lien_de(savoir_id: str) -> str:
    """Le lien universel du savoir (contrat (f)) : priv.svlbh.com/savoir/<id>, ouvert par SVLBH 5 Elements & Hues."""
    base = (os.environ.get("SAVOIR_ADRESSE_LIEN_BASE") or "https://priv.svlbh.com").rstrip("/")
    return f"{base}/savoir/{savoir_id}"


def titre_par_defaut(maintenant: datetime | None = None) -> str:
    """Le titre que la base donne à un savoir gardé sans titre (même règle que digisha_savoir_adresse_garder)."""
    quand = maintenant or datetime.now(ZoneInfo("Europe/Zurich"))
    return "Point de situation du " + quand.strftime("%d.%m.%Y")


def texte_du_message(prenom_destinataire: str | None, prenom_sujet: str | None, lien: str) -> str:
    """Le message WhatsApp, en nom de Patrick, sans le symptôme (Patrick, 19.12 : « Plus court »)."""
    debut = f"{prenom_destinataire.strip()}, " if (prenom_destinataire or "").strip() else ""
    pour = f" pour {prenom_sujet.strip()}" if (prenom_sujet or "").strip() else ""
    phrase = f"mon point de situation{pour} : {lien}"
    return debut + phrase if debut else phrase[0].upper() + phrase[1:]


def pont_propose(stade: str | None, canal_de_sa_fiche: str | None) -> str | None:
    """Le pont proposé pour une destinataire : z1 dès ST3 (Patrick, 19.12), sinon le canal de sa fiche (z1 à z4)."""
    m = re.search(r"ST(\d+)", stade or "")
    if m and int(m.group(1)) >= 3:
        return PONT_ST3
    return canal_de_sa_fiche if canal_de_sa_fiche in PONTS else None


def point_de_situation(body) -> bool:
    """Ce tour d'accompagnement est-il un point de situation (a_propos « point_de_situation ») ?"""
    return (getattr(body, "a_propos", None) or "").strip().lower().replace(" ", "_") == A_PROPOS


async def garde_du_point(body, authorization: str | None) -> bool:
    """Avant le modèle : un point de situation demande une fiche (422) et Patrick (403). Rend True si c'en est un."""
    if not point_de_situation(body):
        return False
    if not getattr(body, "fil_consultante_id", None):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="point de situation : il faut une fiche (fil_consultante_id)")
    if getattr(body, "fil_consultante_ids", None):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="point de situation : une seule fiche")
    code, rep = await _rpc(authorization, "is_owner_st6", {})
    if rep is not True:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="le point de situation est réservé à Patrick")
    return True


async def _rpc(authorization: str | None, nom: str, corps: dict, timeout: int = 15) -> tuple[int | None, object]:
    """Un appel RPC avec le jeton de la PERSONNE → (statut HTTP, corps). (None, None) sans jeton ou sur panne réseau."""
    from routers import digisha as dg
    if not authorization or not authorization.lower().startswith("bearer "):
        return None, None
    token = authorization.split(" ", 1)[1].strip()
    supa_url = os.environ.get("DIGISHA_SUPABASE_URL", "")
    supa_key = os.environ.get("DIGISHA_SUPABASE_SERVICE_KEY", "")
    if not token or not supa_url or not supa_key:
        return None, None
    try:
        r = await dg._http().post(
            f"{supa_url}/rest/v1/rpc/{nom}", json=corps, timeout=timeout,
            headers={"apikey": supa_key, "Authorization": f"Bearer {token}", **dg.voir_comme.entete(),
                     "Content-Type": "application/json"})
    except Exception as exc:
        log.warning("digisha — savoir adressé : rpc %s en erreur : %r", nom, exc)
        return None, None
    try:
        data = r.json()
    except ValueError:
        data = None
    if r.status_code != 200:
        log.warning("digisha — savoir adressé : rpc %s HTTP %s : %s", nom, r.status_code, dg.extrait_journal(r.text))
    return r.status_code, data


def _leve(code: int | None, data, panne: str) -> None:
    """Un refus de la base → le HTTP du contrat, avec son motif en français ; une panne → 502 avec `panne`."""
    if code == 200:
        return
    if isinstance(data, dict) and data.get("code") in CODES:
        raise HTTPException(status_code=CODES[data["code"]], detail=str(data.get("message") or panne))
    if code in (401, 403):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="réservé au propriétaire")
    raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=panne)


async def appeler(authorization: str | None, nom: str, corps: dict, panne: str):
    code, data = await _rpc(authorization, nom, corps)
    if code is None and not (authorization or "").lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="connexion requise")
    _leve(code, data, panne)
    return data


def _uuid(valeur: str | None, quoi: str) -> str:
    if not valeur or not UUID.match(valeur.strip()):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"{quoi} : un identifiant")
    return valeur.strip().lower()


def _pont(valeur: str | None) -> str:
    p = (valeur or "").strip().lower()
    if p not in PONTS:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="pont : z1 à z4")
    return p


# ── (c) Les destinataires d'une fiche ─────────────────────────────────────────────────────────────────────────────────
@router.get("/destinataires")
async def destinataires(fil_consultante_id: str = Query(...), authorization: str | None = Header(None)):
    """Les praticiennes liées à la fiche (référente, accompagnante, praticienne, collaboratrices ; Patrick exclu), avec
    le pont proposé (z1 dès ST3, sinon le canal de sa fiche) et si sa propre fiche porte un numéro — jamais le numéro."""
    fiche = _uuid(fil_consultante_id, "fiche")
    lignes = await appeler(authorization, "digisha_savoir_adresse_destinataires", {"p_fiche": fiche},
                           "la base n'a pas rendu les destinataires")
    return [{"svlbh_id": l.get("svlbh_id"), "prenom": l.get("prenom"), "role": l.get("role"), "stade": l.get("stade"),
             "canal": pont_propose(l.get("stade"), l.get("canal")), "joignable": bool(l.get("joignable")),
             "appareil": l.get("appareil")}
            for l in (lignes or []) if isinstance(l, dict)]


async def _destinataire(authorization: str | None, fiche: str, svlbh_id: str) -> dict:
    for d in await destinataires(fiche, authorization):
        if str(d.get("svlbh_id") or "").lower() == svlbh_id:
            return d
    raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail="cette personne n'est pas une destinataire de la fiche")


# ── (b) Garder ────────────────────────────────────────────────────────────────────────────────────────────────────────
class Bulle(BaseModel):
    role: str = Field(pattern=r"^(user|assistant)$")
    texte: str = Field(default="", max_length=60_000)
    heure: str | None = Field(default=None, max_length=20)


class GarderRequest(BaseModel):
    fil_consultante_id: str
    destinataire_svlbh_id: str
    texte: str = Field(max_length=20_000)
    bulles: list[Bulle] = Field(default_factory=list, max_length=digisha_suites.MAX_BULLES)
    titre: str | None = Field(default=None, max_length=200)
    app: str | None = Field(default=None, max_length=60)


@router.post("/garder")
async def garder(body: GarderRequest, authorization: str | None = Header(None)):
    """La dernière réponse de DiGiSha, mot pour mot, devient le savoir adressé (stade 4), avec ses schémas synoptiques."""
    from routers import digisha as dg
    fiche = _uuid(body.fil_consultante_id, "fiche")
    pour = _uuid(body.destinataire_svlbh_id, "destinataire")
    texte = body.texte.strip()
    if not texte:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="le texte est vide")
    dest = await _destinataire(authorization, fiche, pour)     # Patrick seul, fiche connue, destinataire liée : avant le seau
    bulles = digisha_suites.bulles_lisibles([b.model_dump() for b in body.bulles]) or [{"role": "assistant", "texte": texte}]
    titre = (body.titre or "").strip() or titre_par_defaut()
    schemas = await dg.schemas_a_ranger(titre, texte, bulles, 0)
    photos = await dg.ranger_photos_de_suite(schemas)
    savoir = await appeler(authorization, "digisha_savoir_adresse_garder",
                           {"p_fiche": fiche, "p_destinataire": pour, "p_titre": titre, "p_texte": texte,
                            "p_bulles": bulles, "p_app": body.app, "p_photos": photos},
                           "la base n'a pas gardé le savoir")
    if not isinstance(savoir, str):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="la base n'a pas gardé le savoir")
    await digisha_suites.suites(dg._rpc_service, force=True)
    log.info("digisha — savoir adressé gardé %s fiche %s pour %s, %d schéma(s)", savoir[:8], fiche[:8], pour[:8], len(photos))
    return {"savoir_id": savoir, "lien": lien_de(savoir), "titre": titre,
            "destinataire": {"svlbh_id": dest.get("svlbh_id"), "prenom": dest.get("prenom")}, "schemas": len(photos)}


async def _savoir_de_patrick(authorization: str | None, savoir_id: str) -> dict:
    """La ligne du savoir adressé (fiche, destinataire), lue APRÈS que la base a dit que l'appelant est Patrick."""
    from routers import digisha as dg
    code, moi = await _rpc(authorization, "is_owner_st6", {})
    if moi is not True:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="réservé au propriétaire")
    lignes = await dg._lire_service("digisha_suite_savoir?select=suite_id,sujet_consultante_id,destinataire_svlbh_id"
                                    f"&suite_id=eq.{savoir_id}&retiree_le=is.null&destinataire_svlbh_id=not.is.null")
    if lignes is None:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="la base n'a pas répondu")
    if not lignes:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="savoir inconnu")
    return lignes[0]


# ── (d) L'aperçu du message exact ─────────────────────────────────────────────────────────────────────────────────────
class ApercuRequest(BaseModel):
    savoir_id: str
    pont: str | None = None


@router.post("/apercu")
async def apercu(body: ApercuRequest, authorization: str | None = Header(None)):
    """Le texte EXACT qui partira, en nom de Patrick ; il peut le corriger dans l'app, c'est le texte affiché qui part."""
    from routers import digisha as dg
    savoir_id = _uuid(body.savoir_id, "savoir")
    ligne = await _savoir_de_patrick(authorization, savoir_id)
    dest = await _destinataire(authorization, str(ligne["sujet_consultante_id"]).lower(),
                               str(ligne["destinataire_svlbh_id"]).lower())
    sujet = await dg._lire_service(f"consultante_record?select=first_name&consultante_id=eq.{ligne['sujet_consultante_id']}")
    prenom_sujet = (sujet[0].get("first_name") if isinstance(sujet, list) and sujet else None)
    pont = _pont(body.pont) if body.pont else dest.get("canal")
    lien = lien_de(savoir_id)
    nom = await dg._lire_service(f"praticienne_profile?select=first_name,last_name&svlbh_id=eq.{ligne['destinataire_svlbh_id']}")
    cible_nom = " ".join(x for x in ((nom[0].get("first_name"), nom[0].get("last_name")) if isinstance(nom, list) and nom
                                     else (dest.get("prenom"),)) if x).strip() or None
    return {"texte": texte_du_message(dest.get("prenom"), prenom_sujet, lien), "pont": pont, "cible_nom": cible_nom,
            "lien": lien, "joignable": bool(dest.get("joignable"))}


# ── (e) L'envoi, l'annulation, le journal ─────────────────────────────────────────────────────────────────────────────
class EnvoyerRequest(BaseModel):
    savoir_id: str
    pont: str
    texte: str = Field(max_length=4000)


@router.post("/envoyer")
async def envoyer(body: EnvoyerRequest, authorization: str | None = Header(None)):
    """Le texte affiché, tel quel, part en demande au pont (pont-envois le prend après 5 s). Le numéro, la base le lit."""
    savoir_id = _uuid(body.savoir_id, "savoir")
    pont = _pont(body.pont)
    if not body.texte.strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="le texte est vide")
    if f"/savoir/{savoir_id}" not in body.texte.lower():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="le texte ne porte pas le lien du savoir")
    demande = await appeler(authorization, "digisha_savoir_adresse_envoyer",
                            {"p_savoir": savoir_id, "p_pont": pont, "p_texte": body.texte},
                            "la base n'a pas pris la demande")
    if not isinstance(demande, str):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="la base n'a pas pris la demande")
    log.info("digisha — savoir adressé %s : demande %s sur %s", savoir_id[:8], demande[:8], pont)
    return {"demande_id": demande, "etat": "attente", "grace_s": GRACE_S}


class AnnulerRequest(BaseModel):
    demande_id: str


@router.post("/annuler")
async def annuler(body: AnnulerRequest, authorization: str | None = Header(None)):
    """Pendant la grâce : la demande passe à « annule » si elle attend encore ; false si elle est déjà partie."""
    demande = _uuid(body.demande_id, "demande")
    fait = await appeler(authorization, "pont_annuler", {"p_demande": demande}, "la base n'a pas répondu")
    return {"annule": fait is True}


@router.get("/{savoir_id}/journal")
async def journal(savoir_id: str, authorization: str | None = Header(None)):
    """Le journal du savoir, le plus récent d'abord : chaque envoi (avec l'état de sa demande) et l'ouverture."""
    sid = _uuid(savoir_id, "savoir")
    lignes = await appeler(authorization, "digisha_savoir_adresse_journal_lire", {"p_savoir": sid},
                           "la base n'a pas rendu le journal")
    return [{"quoi": l.get("quoi"), "le": l.get("le"), "par": l.get("par"), "pont": l.get("pont"), "etat": l.get("etat"),
             "resultat": l.get("resultat"), "demande_id": l.get("demande_id")} for l in (lignes or []) if isinstance(l, dict)]


# ── (f) La lecture ────────────────────────────────────────────────────────────────────────────────────────────────────
@router.get("/{savoir_id}")
async def lire(savoir_id: str, authorization: str | None = Header(None)):
    """Le savoir, pour la destinataire, Patrick, une ST4 ou ST5 (la base décide) ; ses photos en liens d'une heure."""
    from routers import digisha as dg
    sid = _uuid(savoir_id, "savoir")
    s = await appeler(authorization, "digisha_savoir_adresse_lire", {"p_savoir": sid}, "la base n'a pas rendu le savoir")
    if not isinstance(s, dict):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="la base n'a pas rendu le savoir")
    photos = []
    for ph in s.get("photos") or []:
        if isinstance(ph, dict) and ph.get("chemin"):
            url = await dg.signer_service(dg.PIECES_SEAU, ph["chemin"], LIEN_SECONDES)
            if url:
                photos.append({"url": url, "legende": ph.get("legende")})
    return {"savoir_id": s.get("savoir_id"), "titre": s.get("titre"), "texte": s.get("texte"), "de": s.get("de"),
            "sujet": s.get("sujet") or {"prenom": None}, "cree_le": s.get("cree_le"), "photos": photos}
