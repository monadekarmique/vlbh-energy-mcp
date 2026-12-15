"""« Approfondir » comme WhatsApp : la bulle citée par ses deux premières lignes, donnée en entier à DiGiSha (digisha, 15.12.2026).

Patrick, 15.12.2026 (fenêtre digisha) : « je veux aussi changer la forme d'approfondir comme whatsapp, je veux citer les deux
prmeières lignes de la bulle que je désire approfondir ». Jusque-là, « Approfondir » recopiait la bulle ENTIÈRE (ou le passage
copié) entre « » en tête de la saisie.

Le contrat avec les apps (le message tel qu'elles l'envoient, et tel qu'il se garde dans la page du jour) :

    ↳ DiGiSha · 10h31
    « première ligne de la bulle
    deuxième ligne… »

    la question

- 1re ligne : « ↳ », puis qui a écrit la bulle — « DiGiSha » ou « Toi » —, puis « · <heure> » quand l'app la connaît ;
- puis, entre « », les deux premières lignes non vides du TEXTE de la bulle (une ligne qui n'est qu'une marque « [photo] » ne
  compte pas), chacune coupée à 120 caractères ; « … » au bout de la seconde si la bulle continue ;
- une ligne vide, puis la question.

Le serveur retrouve la bulle dans la conversation que l'app envoie (40 tours au plus) : même auteur, mêmes débuts de lignes
(sans tenir compte des espaces ni des signes de mise en forme * _ # ` >), l'heure départage. Il la donne en entier au modèle
pour ce tour — elle peut être trop loin pour que le modèle la lise encore mot pour mot (au-delà de 20 messages, l'historique se
résume). Introuvable : rien n'est ajouté, le modèle a les deux lignes.
"""
import re

from routers.digisha_heures import normaliser
from routers.digisha_pieces import texte_de

CITATION = re.compile(
    r"^\s*↳[ \t]*(?P<qui>DiGiSha|Toi)(?:[ \t]*·[ \t]*(?P<heure>[^\n]{1,12}?))?[ \t]*\n"
    r"[ \t]*«[ \t]?(?P<cite>.+?)[ \t]?»[ \t]*(?:\n[ \t]*\n|\s*$)",
    re.S,
)
MAX_CAR_BULLE = 20_000
_MARQUE = re.compile(r"^\[(?:photo|document(?: : [^\]]*)?|illustration : [^\]]*|vidéo : [^\]]*)\]$")
_FORME = re.compile(r"[*_#`>]+")


def citation(texte: str | None) -> dict | None:
    """Le début WhatsApp d'un message → {qui, role, heure, lignes} ; None si le message ne commence pas ainsi."""
    m = CITATION.match(texte or "")
    if not m:
        return None
    lignes = [l.strip() for l in m.group("cite").split("\n") if l.strip()]
    if not lignes:
        return None
    return {"qui": m.group("qui"), "role": "assistant" if m.group("qui") == "DiGiSha" else "user",
            "heure": normaliser(m.group("heure")), "lignes": lignes[:2]}


def _plat(ligne: str) -> str:
    return " ".join(_FORME.sub(" ", ligne).split()).rstrip("…").rstrip(". ").strip()


def lignes_de_bulle(texte: str) -> list[str]:
    """Les lignes non vides du texte d'une bulle, sans les marques de pièces (« [photo] »)."""
    return [l.strip() for l in (texte or "").split("\n") if l.strip() and not _MARQUE.match(l.strip())]


def commence_par(texte: str, lignes_citees: list[str]) -> bool:
    bulle = lignes_de_bulle(texte)
    if len(bulle) < len(lignes_citees):
        return False
    for cite, ligne in zip(lignes_citees, bulle):
        c = _plat(cite)
        if not c or not _plat(ligne).startswith(c):
            return False
    return True


def bulle_citee(messages, cit: dict | None) -> dict | None:
    """La bulle que le dernier message approfondit, parmi les tours d'avant : {role, heure, texte} ; la plus récente qui
    commence par les lignes citées, celle de la même heure d'abord."""
    if not cit or not messages:
        return None
    candidates = []
    for m in reversed(list(messages)[:-1]):
        role = getattr(m, "role", None) if not isinstance(m, dict) else m.get("role")
        if role != cit["role"]:
            continue
        contenu = m.get("content") if isinstance(m, dict) else getattr(m, "content", None)
        heure = normaliser(m.get("heure") if isinstance(m, dict) else getattr(m, "heure", None))
        texte = texte_de(contenu)
        if commence_par(texte, cit["lignes"]):
            candidates.append({"role": role, "heure": heure, "texte": texte})
    if not candidates:
        return None
    meme_heure = [c for c in candidates if cit["heure"] and c["heure"] == cit["heure"]]
    return (meme_heure or candidates)[0]


def bloc(messages) -> str:
    """Le bloc du tour : la bulle approfondie, en entier ; « » si le dernier message n'en cite pas, ou si elle est introuvable."""
    if not messages:
        return ""
    dernier = list(messages)[-1]
    contenu = dernier.get("content") if isinstance(dernier, dict) else getattr(dernier, "content", None)
    cit = citation(texte_de(contenu))
    b = bulle_citee(messages, cit)
    if not b:
        return ""
    de = "ta bulle" if b["role"] == "assistant" else "sa propre bulle"
    texte = b["texte"] if len(b["texte"]) <= MAX_CAR_BULLE else b["texte"][:MAX_CAR_BULLE] + " […]"
    return ("## La bulle approfondie\n"
            f"Le dernier message commence par « ↳ » : la personne approfondit {de}"
            + (f" de {b['heure']}" if b["heure"] else "")
            + ", citée par ses deux premières lignes comme sur WhatsApp. La voici en entier ; sa question porte sur elle :\n"
            f"«\n{texte}\n»\n")
