"""« SAVOIR » en majuscules : gardé comme savoir, sans geste de plus (digisha, 19.12.2026).

Patrick, 19.12.2026 (fenêtre digisha), après « je n'ai pas trouvé le ciel antérieur » de DiGiSha à 17h47 : « on va faire
autrement : chaque fois que dans la base Il y a du savoir masjuscule comme ceci : c'est conservé comme du savoir - j'ai bossé
toute la matinée pour rien sinon ». Jusque-là, un savoir n'était gardé que par la feuille Savoir (POST /digisha/suite/enregistrer) ;
ses trois « SAVOIR : » de 09h14, 09h16 et 09h17 n'y étaient jamais passés.

La règle : une bulle de Patrick, dans ses pages DiGiSha, qui commence par le mot SAVOIR en majuscules (suivi de « : » ou
d'un retour à la ligne) est gardée comme savoir — ses mots tels quels, sans le mot SAVOIR, comme résumé et comme bulle ; un
titre pris dans sa première ligne ; ST6 (Patrick seul le lit, comme ses deux savoirs d'avant) ; avec les schémas synoptiques
de chaque savoir (19.12, « produire et ajouter à chaque savoir »). Rien n'est réécrit par un modèle.

Deux chemins, le même enregistrement que la feuille Savoir (digisha_suite_savoir_enregistrer, avec le jeton de Patrick) :
  · le tour courant : un message de Patrick qui commence par SAVOIR est gardé pendant que DiGiSha répond, et la réponse le
    dit, vérifié (gardé, ou pas et pourquoi) ;
  · le rattrapage : à chaque tour de Patrick, ses pages DiGiSha des RATTRAPAGE_JOURS derniers jours sont relues et chaque
    SAVOIR pas encore gardé l'est, RATTRAPAGE_PAR_TOUR au plus par tour, en arrière-plan.
Un SAVOIR déjà gardé (même texte, espaces mis à part) ne l'est jamais deux fois.

Ici, les règles seules (lire une page, titrer, reconnaître un déjà-gardé) : sans réseau, testables telles quelles.
"""
from __future__ import annotations

import re

STADE = 6
APP = "savoir_majuscule"
RATTRAPAGE_JOURS = 7
RATTRAPAGE_PAR_TOUR = 25
TITRE_MAX = 120
RESUME_MAX = 20_000

# Le mot SAVOIR en majuscules, en tête du message (après ses pièces, « [photo] »), suivi de « : » ou d'un blanc
# (« SAVOIR \n… » à 07h34 le 19.12).
_EN_TETE = re.compile(r"^(?:[ \t]*\[(?:photo|document[^\]\n]*)\][ \t]*\n)*[ \t]*SAVOIR(?=[\s:])[ \t]*:?[ \t]*\n?", re.S)
# Dans une page DiGiSha : « **Patrick · 09h14 :** <son message> » jusqu'au tour suivant, puis la réponse de DiGiSha.
_BULLE = re.compile(r"\*\*Patrick · (\d{2}h\d{2}) :\*\*[ \t]*(.*?)(?=\n\n\*\*(?:DiGiSha|Patrick)\b|\Z)", re.S)
_REPONSE = re.compile(r"\n\n\*\*DiGiSha :\*\*(.*?)(?=\n\n\*\*Patrick · |\Z)", re.S)
# Le titre que DiGiSha propose (RANGER_SAVOIR_CADRE) : « Titre possible : **…** ».
_TITRE = re.compile(r"Titre (?:possible|proposé)[ \t]*:[ \t]*\*\*(.+?)\*\*", re.S)


def texte_du_savoir(message: str | None) -> str | None:
    """Le texte d'un message qui commence par SAVOIR (sans ce mot), ou None. « Savoir » en minuscules ne compte pas."""
    m = _EN_TETE.match(message or "")
    if not m:
        return None
    texte = (message or "")[m.end():].strip()
    return texte or None


def titre_propose(reponse: str | None) -> str | None:
    """Le titre que DiGiSha a proposé dans sa réponse, s'il y en a un."""
    m = _TITRE.search(reponse or "")
    t = re.sub(r"\s+", " ", m.group(1)).strip().rstrip(".") if m else ""
    return t[:200] or None


def savoirs_de_la_page(corps: str | None) -> list[dict]:
    """Les SAVOIR de Patrick dans le corps d'une page DiGiSha : [{heure, texte, titre?}], dans l'ordre ; `titre` : celui que
    DiGiSha a proposé juste après."""
    corps = corps or ""
    sortie = []
    for m in _BULLE.finditer(corps):
        texte = texte_du_savoir(m.group(2))
        if not texte:
            continue
        s = {"heure": m.group(1), "texte": texte}
        r = _REPONSE.match(corps, m.end())
        titre = titre_propose(r.group(1)) if r else None
        if titre:
            s["titre"] = titre
        sortie.append(s)
    return sortie


def titre_de(texte: str) -> str:
    """Sa première ligne, coupée à TITRE_MAX caractères sur un mot ; ses mots, rien d'ajouté."""
    ligne = next((l.strip() for l in texte.splitlines() if l.strip()), "").strip("*_# ")
    if len(ligne) <= TITRE_MAX:
        return ligne.rstrip(" ,;:")
    coupe = ligne[:TITRE_MAX].rsplit(" ", 1)[0]
    return coupe.rstrip(" ,;:–-") + "…"


def empreinte(texte: str | None) -> str:
    """Ce qui fait qu'un savoir est le même : le texte sans le mot SAVOIR, sans les écarts d'espaces."""
    t = texte_du_savoir(texte) or (texte or "")
    return re.sub(r"\s+", " ", t).strip()


def deja_gardes(suites) -> set[str]:
    """Les empreintes des savoirs déjà gardés : leur résumé et chacune de leurs bulles de Patrick."""
    vus = set()
    for s in suites if isinstance(suites, list) else []:
        if not isinstance(s, dict):
            continue
        if s.get("resume"):
            vus.add(empreinte(s["resume"]))
        for b in s.get("bulles") or []:
            if isinstance(b, dict) and b.get("role") == "user" and b.get("texte"):
                vus.add(empreinte(b["texte"]))
    vus.discard("")
    return vus


def corps_de_page(payload) -> str:
    """Le texte d'une page DiGiSha (session_attachment.payload) : ses sections bout à bout."""
    if not isinstance(payload, dict):
        return ""
    return "\n\n".join(str(s.get("corps") or "") for s in payload.get("sections") or [] if isinstance(s, dict))


def a_garder(pages, gardes: set[str], plafond: int = RATTRAPAGE_PAR_TOUR) -> list[dict]:
    """Les SAVOIR de ces pages pas encore gardés, sans doublon entre eux, `plafond` au plus : [{heure, texte}]."""
    sortie, vus = [], set(gardes)
    for p in pages if isinstance(pages, list) else []:
        for s in savoirs_de_la_page(corps_de_page((p or {}).get("payload") if isinstance(p, dict) else None)):
            e = empreinte(s["texte"])
            if e and e not in vus:
                vus.add(e)
                sortie.append(s)
                if len(sortie) >= plafond:
                    return sortie
    return sortie


def corps_enregistrer(s: dict) -> dict:
    """L'appel à digisha_suite_savoir_enregistrer pour un SAVOIR (sans ses schémas : le serveur les ajoute)."""
    bulle = {"role": "user", "texte": s["texte"]} | ({"heure": s["heure"]} if s.get("heure") else {})
    # La base tient un résumé de 20 000 caractères au plus ; la bulle, elle, garde tout (400 000).
    return {"p_titre": (s.get("titre") or titre_de(s["texte"]))[:200], "p_stade": STADE, "p_resume": s["texte"][:RESUME_MAX],
            "p_bulles": [bulle], "p_app": APP}


def ligne_de_reponse(resultat: dict | None) -> str:
    """Ce que la réponse de DiGiSha dit, vérifié, du SAVOIR de ce tour."""
    if not resultat:
        return ""
    if resultat.get("deja"):
        return f"\n\n— Ce savoir était déjà gardé : « {resultat['titre']} »."
    if resultat.get("suite_id"):
        schemas = resultat.get("schemas") or 0
        return (f"\n\n— Gardé comme savoir (ST{STADE}) : « {resultat['titre']} »"
                + (f", avec {schemas} schéma{'s' if schemas > 1 else ''} synoptique{'s' if schemas > 1 else ''}" if schemas else "")
                + ".")
    return f"\n\n— Ce SAVOIR n'a pas été gardé : {resultat.get('raison') or 'la base ne l’a pas pris'}."
