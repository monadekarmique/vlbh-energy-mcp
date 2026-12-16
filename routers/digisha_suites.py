"""Des bulles du chat, choisies par Patrick, deviennent un savoir de DiGiSha (digisha, 14.12.2026, carte f8629bdf ; pose 2026-12-14e).

Patrick, 14.12.2026 (fenêtre digisha) : « j'aimerais qu'il soit possible de définir sur Clé électro une suite de chat comme le
savoir à ajouter à DiGiSha ». À ses trois questions : « je touche les bulles qui doivent être ajoutées ? » (il choisit les
bulles une à une) ; « Les deux » (le résumé de DiGiSha, qu'il corrige et valide, et les bulles mot pour mot derrière lui) ;
« Choisi à l'enregistrement » (le stade qui lit ce savoir, de ST1 à ST6). Patrick seul enregistre (DEC 21.10.2026 : une
praticienne ne nourrit pas DiGiSha) — la base le vérifie aussi.

Trois temps :
  1. l'app envoie les bulles choisies → POST /digisha/suite/resumer : DiGiSha propose un titre et un résumé ;
  2. Patrick corrige, choisit le stade → POST /digisha/suite/enregistrer (digisha_suite_savoir_enregistrer) ;
  3. le serveur relit les suites (digisha_suites_savoir, clé de service) et en fait le savoir vivant « suites_de_chat » :
     chaque suite lue à partir de son stade — le résumé pour chercher, les bulles mot pour mot pour citer.
Sans suite en base (ou avant la pose), pas de savoir : rien ne change.

15.12.2026 (digisha, pose 2026-12-15b) — Patrick : « est ce que je peux instruire DiGiSha au moyen du texte SAVOIR : d'ajouter
une Photo ? », puis « Les deux » : les photos des bulles choisies entrent dans le savoir, et la feuille Savoir peut en ajouter
d'autres (photothèque). Chaque photo est rangée sous lexique/suites/ du seau digisha-pieces, que toute app connectée lit déjà
(les illustrations du lexique et des savoirs y sont) ; l'entrée « <titre> » porte alors ses images et la ligne
⟦Montrer : <titre>⟧, que DiGiSha écrit pour les afficher sous sa réponse quand elle cite ce savoir. Une bulle qui ne porte
qu'une photo, sans texte, reste une bulle (« [photo] »).

16.12.2026 (digisha, pose 2026-12-16a, carte c9242775 ; part Apple : carte f8fe6cce) — Patrick : « comment est ce que
j'ajoute une vidéo dans DiGiSha depuis la vidéothpèque ? », puis « oui tu prépares la spec pour les voix qui devront
implémenter cela » et « oui tu commnces ». La feuille Savoir cherche dans la Vidéothèque (POST /digisha/suite/videos) et
garde jusqu'à 5 vidéos déposées, chacune avec son extrait (ou la vidéo entière), sa vibration (excès ou manque) et un
libellé. La même ligne ⟦Montrer : <titre>⟧ les rend sous la réponse, à l'extrait choisi, avant celles que DiGiSha choisit
seule (digisha_videos.fusion), cinq au plus par réponse.
"""
import re
import time
from datetime import datetime

from routers.digisha_savoirs import VIVANTS
from routers.digisha_videos import mmss

SUITES_ID = "suites_de_chat"
MAX_VIDEOS = 5                    # 16.12.2026 (pose 2026-12-16a) : DEC 13.12 « 5 viédos au maximum »
VIBRATIONS = {"exces": "excès", "manque": "manque"}
MAX_PHOTOS = 20
MAX_OCTETS_PHOTO = 10 * 1024 * 1024
PHOTO_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif"}
_EXT_TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif"}
# Une pièce du chat (ranger_pieces) : <séance>/<uuid>.<ext>, lisible par qui lit la séance → recopiée sous lexique/suites/.
CHEMIN_PIECE = re.compile(r"^[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}\.(jpg|png|gif|webp)$")
# Déjà sous lexique/ (une illustration que DiGiSha a montrée) : lisible par toutes, gardée telle quelle.
CHEMIN_LEXIQUE = re.compile(r"^lexique/[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*\.(png|jpg|jpeg|webp|gif)$")
MARQUE_PHOTO = "[photo]"
MAX_BULLES = 200
MAX_CAR_BULLES = 120_000          # ce qu'on donne au modèle pour le résumé, au plus
_cache: dict = {"t": 0.0}

SUITE_RESUME_MODEL = "claude-opus-5-5"
SUITE_RESUME_SYSTEM = (
    "Tu es DiGiSha, l'assistante de Patrick Bays (SVLBH). Patrick a choisi des bulles de votre conversation pour en faire un "
    "savoir que tu retrouveras plus tard, et que liront aussi d'autres personnes de son cercle. Tu en tires :\n"
    "1. un titre court (dix mots au plus) qui nomme ce qu'on y apprend ;\n"
    "2. un résumé fidèle, en français : ce qui y est établi, avec les mots de Patrick quand il enseigne ou corrige (entre "
    "guillemets), TOUTES les mesures et valeurs telles qu'écrites (scores, pourcentages, lettres, points, directions, "
    "codes), les termes SVLBH exacts. Ce qu'il a corrigé passe avant ce que tu avais dit. Rien d'inventé, aucune "
    "hypothèse nouvelle, aucune salutation. "
    "En listes courtes ; 300 mots au plus.\n"
    "Réponds exactement sous cette forme :\nTITRE : <le titre>\nRÉSUMÉ :\n<le résumé>"
)


def bulles_lisibles(bulles, avec_photo=()) -> list[dict]:
    """Les bulles telles que l'app les envoie, [{role: user|assistant, texte, heure?}] → les mêmes, nettoyées ; une bulle
    vide ou d'un rôle inconnu est écartée, 200 au plus. `avec_photo` : les numéros (dans l'envoi) des bulles qui portent une
    photo — vides de texte, elles restent, avec « [photo] » pour texte (15.12.2026)."""
    return [b for _, b in bulles_numerotees(bulles, avec_photo)]


def bulles_numerotees(bulles, avec_photo=()) -> list[tuple[int, dict]]:
    """[(numéro dans l'envoi, bulle nettoyée)] — ce que bulles_lisibles garde, avec d'où vient chaque bulle."""
    sortie = []
    for i, b in enumerate(bulles if isinstance(bulles, list) else []):
        if not isinstance(b, dict):
            continue
        role, texte = b.get("role"), str(b.get("texte") or "").strip()
        if not texte and i in set(avec_photo or ()):
            texte = MARQUE_PHOTO
        if role not in ("user", "assistant") or not texte:
            continue
        heure = str(b.get("heure") or "").strip() or None
        sortie.append((i, {"role": role, "texte": texte} | ({"heure": heure} if heure else {})))
    return sortie[:MAX_BULLES]


def type_de_chemin(chemin: str) -> str | None:
    return _EXT_TYPES.get(chemin.rsplit(".", 1)[-1].lower()) if "." in chemin else None


def photos_lisibles(photos, n_bulles: int) -> list[dict]:
    """Les photos d'une suite telles que la base les rend → [{chemin, media_type, legende?, bulle?}] ; une photo hors
    lexique/, d'un type inconnu ou d'une bulle qui n'existe pas est écartée."""
    sortie = []
    for p in photos if isinstance(photos, list) else []:
        if not isinstance(p, dict):
            continue
        chemin, mt = str(p.get("chemin") or ""), p.get("media_type")
        if not CHEMIN_LEXIQUE.match(chemin) or ".." in chemin or mt not in PHOTO_TYPES:
            continue
        bulle = p.get("bulle")
        if bulle is not None and (not isinstance(bulle, int) or isinstance(bulle, bool) or not 0 <= bulle < n_bulles):
            continue
        legende = str(p.get("legende") or "").strip()[:300] or None
        sortie.append({"chemin": chemin, "media_type": mt} | ({"legende": legende} if legende else {})
                      | ({"bulle": bulle} if bulle is not None else {}))
    return sortie[:MAX_PHOTOS]


def videos_lisibles(videos) -> list[dict]:
    """Les vidéos d'une suite telles que la base les rend (pose 2026-12-16a) → [{video_id, debut_s, fin_s, vibration,
    libelle}] ; une vidéo sans identifiant ou à la vibration inconnue est écartée, un extrait boiteux devient la vidéo
    entière ; cinq au plus."""
    sortie = []
    for v in videos if isinstance(videos, list) else []:
        if not isinstance(v, dict) or not str(v.get("video_id") or "").strip() or v.get("vibration") not in VIBRATIONS:
            continue
        debut, fin = v.get("debut_s"), v.get("fin_s")
        if not (isinstance(debut, (int, float)) and isinstance(fin, (int, float)) and 0 <= debut < fin):
            debut = fin = None
        libelle = str(v.get("libelle") or "").strip()[:300] or None
        sortie.append({"video_id": str(v["video_id"]).strip(), "debut_s": debut, "fin_s": fin,
                       "vibration": v["vibration"], "libelle": libelle})
        if len(sortie) >= MAX_VIDEOS:
            break
    return sortie


def ligne_de_video(n: int, v: dict) -> str:
    """« vidéo 1 : le passage — 0:30–1:00 — manque » (la vidéo entière : « vidéo entière »)."""
    extrait = f"{mmss(v['debut_s'])}–{mmss(v['fin_s'])}" if v.get("debut_s") is not None else "vidéo entière"
    return f"vidéo {n}" + (f" : {v['libelle']}" if v.get("libelle") else "") + f" — {extrait} — {VIBRATIONS[v['vibration']]}"


def _qui(role: str) -> str:
    return "Patrick" if role == "user" else "DiGiSha"


def ligne_de_bulle(b: dict) -> str:
    """« [10h31] Patrick : … » — la bulle mot pour mot, avec son heure quand elle est donnée."""
    return (f"[{b['heure']}] " if b.get("heure") else "") + f"{_qui(b['role'])} : {b['texte']}"


def texte_pour_resume(bulles: list[dict]) -> str:
    """Les bulles, une par paragraphe, bornées : au-delà de MAX_CAR_BULLES, les dernières sont tues et le texte le dit."""
    lignes, total = [], 0
    for b in bulles:
        l = ligne_de_bulle(b)
        if total + len(l) > MAX_CAR_BULLES:
            lignes.append(f"(… {len(bulles) - len(lignes)} bulle(s) de plus, non lues ici)")
            break
        lignes.append(l)
        total += len(l)
    return "\n\n".join(lignes)


def lire_proposition(texte: str) -> dict:
    """« TITRE : …\\nRÉSUMÉ :\\n… » → {titre, resume} ; une réponse hors forme devient le résumé entier, sans titre."""
    t = (texte or "").strip()
    titre, resume = "", t
    tete, sep, reste = t.partition("\n")
    if tete.upper().startswith("TITRE") and ":" in tete:
        titre = tete.split(":", 1)[1].strip().strip("«»\"' ")
        corps = reste.lstrip()
        if corps.upper().startswith(("RÉSUMÉ", "RESUME")) and ":" in corps.split("\n", 1)[0]:
            premiere, _, suite = corps.partition("\n")
            corps = (premiere.split(":", 1)[1].strip() + "\n" + suite).strip()
        resume = corps.strip()
    return {"titre": titre[:200], "resume": resume}


def _jour(cree_le) -> str | None:
    try:
        return datetime.fromisoformat(str(cree_le).replace("Z", "+00:00")).strftime("%d.%m.%Y")
    except ValueError:
        return None


def savoir_des_suites(lignes) -> dict | None:
    """Les suites non retirées → le savoir vivant « suites_de_chat » : une version par stade (lue à partir de ce stade),
    deux entrées par suite — « <titre> » (le résumé validé) et « <titre> › bulles » (les bulles mot pour mot)."""
    par_stade: dict[int, list[dict]] = {}
    vues: set[str] = set()
    for l in lignes if isinstance(lignes, list) else []:
        if not isinstance(l, dict) or not str(l.get("titre") or "").strip() or not str(l.get("resume") or "").strip():
            continue
        try:
            stade = int(l.get("stade"))
        except (TypeError, ValueError):
            continue
        if not 1 <= stade <= 6:
            continue
        envoyees = l.get("bulles") if isinstance(l.get("bulles"), list) else []
        numerotees = bulles_numerotees(envoyees)
        bulles = [b for _, b in numerotees]
        jour = _jour(l.get("cree_le"))
        cle = str(l["titre"]).strip()
        if cle in vues:
            cle = f"{cle} ({jour or str(l.get('suite_id') or '')[:8]})"
        vues.add(cle)
        # 15.12.2026 : ses photos — « [photo n] » dans la bulle qui la portait, ses images et la ligne ⟦Montrer⟧ sur les deux
        # entrées (DiGiSha peut citer l'une ou l'autre).
        position = {i: k for k, (i, _) in enumerate(numerotees)}
        photos = photos_lisibles(l.get("photos"), len(envoyees))
        par_bulle: dict[int, list[int]] = {}
        for n, ph in enumerate(photos, 1):
            if ph.get("bulle") in position:
                par_bulle.setdefault(position[ph["bulle"]], []).append(n)
        lignes = []
        for k, b in enumerate(bulles):
            marques = " ".join(f"[photo {n}]" for n in par_bulle.get(k, []))
            if marques and b["texte"] == MARQUE_PHOTO:
                lignes.append(ligne_de_bulle(b | {"texte": marques}))
            else:
                lignes.append(ligne_de_bulle(b) + (f" {marques}" if marques else ""))
        resume = {"cle": cle, "genre": "suite de chat — résumé validé par Patrick", "resume": str(l["resume"]).strip(),
                  "enregistree_le": jour, "app": l.get("app") or None, "bulles": len(bulles),
                  "mot_pour_mot": f"cherche « {cle} › bulles »"}
        mot_pour_mot = {"cle": f"{cle} › bulles", "genre": "suite de chat — les bulles mot pour mot", "bulles": lignes}
        if photos:
            resume["photos"] = [
                f"photo {n}" + (f" : {ph['legende']}" if ph.get("legende") else "")
                + (f" (dans la bulle {position[ph['bulle']] + 1})" if ph.get("bulle") in position else " (ajoutée par Patrick)")
                for n, ph in enumerate(photos, 1)]
            for e in (resume, mot_pour_mot):
                e["illustrations"] = [{"chemin": ph["chemin"], "media_type": ph["media_type"],
                                       "titre": ph.get("legende") or f"{cle} — photo {n}"}
                                      for n, ph in enumerate(photos, 1)]
        # 16.12.2026 (pose 2026-12-16a, carte c9242775) : ses vidéos de la Vidéothèque, choisies par Patrick — listées pour que
        # DiGiSha sache ce qu'elles portent, et rendues sous sa réponse par la même ligne ⟦Montrer⟧ que les photos.
        videos = videos_lisibles(l.get("videos"))
        if videos:
            resume["videos"] = [ligne_de_video(n, v) for n, v in enumerate(videos, 1)]
            for e in (resume, mot_pour_mot):
                e["videos_choisies"] = [dict(v) for v in videos]
        if photos or videos:
            for e in (resume, mot_pour_mot):
                e["montrer"] = f"⟦Montrer : {e['cle']}⟧"
        par_stade.setdefault(stade, []).extend([resume, mot_pour_mot])
    if not par_stade:
        return None
    return {"titre": "Suites de chat que Patrick a choisies",
            "description": "des passages de conversations avec DiGiSha que Patrick a choisis bulle par bulle et validés comme "
                           "savoir : pour chacun, le résumé validé (fait foi) et les bulles mot pour mot (« <titre> › bulles »), "
                           "avec ses photos et ses vidéos de la Vidéothèque quand il en a (« montrer » les affiche sous ta "
                           "réponse, les vidéos à l'extrait que Patrick a choisi) ; cherche par le sujet, un terme, une "
                           "mesure, ou le titre.",
            "versions": [{"nom": f"suites ST{s}", "stade": s, "app": "DiGiSha (suites de chat choisies par Patrick)",
                          "entrees": par_stade[s]} for s in sorted(par_stade)]}


async def suites(rpc_service, ttl: int = 300, force: bool = False) -> None:
    """Relit les suites au plus toutes les 5 minutes (tout de suite après un enregistrement) et met à jour le savoir vivant ;
    une panne garde le dernier."""
    if not force and time.monotonic() - _cache["t"] < ttl:
        return
    _cache["t"] = time.monotonic()
    lignes = await rpc_service("digisha_suites_savoir", {})
    if lignes is None:
        return
    savoir = savoir_des_suites(lignes)
    if savoir:
        VIVANTS[SUITES_ID] = savoir
    else:
        VIVANTS.pop(SUITES_ID, None)
