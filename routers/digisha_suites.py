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
"""
import time
from datetime import datetime

from routers.digisha_savoirs import VIVANTS

SUITES_ID = "suites_de_chat"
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


def bulles_lisibles(bulles) -> list[dict]:
    """Les bulles telles que l'app les envoie, [{role: user|assistant, texte, heure?}] → les mêmes, nettoyées ; une bulle
    vide ou d'un rôle inconnu est écartée, 200 au plus."""
    sortie = []
    for b in bulles if isinstance(bulles, list) else []:
        if not isinstance(b, dict):
            continue
        role, texte = b.get("role"), str(b.get("texte") or "").strip()
        if role not in ("user", "assistant") or not texte:
            continue
        heure = str(b.get("heure") or "").strip() or None
        sortie.append({"role": role, "texte": texte} | ({"heure": heure} if heure else {}))
    return sortie[:MAX_BULLES]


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
        bulles = bulles_lisibles(l.get("bulles"))
        jour = _jour(l.get("cree_le"))
        cle = str(l["titre"]).strip()
        if cle in vues:
            cle = f"{cle} ({jour or str(l.get('suite_id') or '')[:8]})"
        vues.add(cle)
        par_stade.setdefault(stade, []).extend([
            {"cle": cle, "genre": "suite de chat — résumé validé par Patrick", "resume": str(l["resume"]).strip(),
             "enregistree_le": jour, "app": l.get("app") or None, "bulles": len(bulles),
             "mot_pour_mot": f"cherche « {cle} › bulles »"},
            {"cle": f"{cle} › bulles", "genre": "suite de chat — les bulles mot pour mot",
             "bulles": [ligne_de_bulle(b) for b in bulles]},
        ])
    if not par_stade:
        return None
    return {"titre": "Suites de chat que Patrick a choisies",
            "description": "des passages de conversations avec DiGiSha que Patrick a choisis bulle par bulle et validés comme "
                           "savoir : pour chacun, le résumé validé (fait foi) et les bulles mot pour mot (« <titre> › bulles ») ; "
                           "cherche par le sujet, un terme, une mesure, ou le titre.",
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
