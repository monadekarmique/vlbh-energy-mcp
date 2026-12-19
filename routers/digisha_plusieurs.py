"""Un décodage DiGiSha pour plusieurs personnes à la fois (17.12.2026, carte fc3f1472).

Patrick, 17.12.2026 (fenêtre de mother bee chroma apps apple) : « sur CléElectro j'aimerais faire le traitement pour
plusieurs personnes en même temps - exemple [deux prénoms] ont le même besoiin de libérer les formes énergétiques de
particules infectieuses protéiques qui présentent une infection à prion ». Ce que chacune lit, tranché dans la fenêtre
digisha (17.12, 17h5x) : « Tronc + sa partie » — le tronc commun et SA partie seulement, jamais celle d'une autre ; la
praticienne voit toute la réponse.

Le chemin est celui du « décodage POUR elle » (/digisha/accompagnement, a_propos "decodage", 18.10.2026), avec
`fil_consultante_ids` (2 à 10) à la place de `fil_consultante_id`. DiGiSha écrit le tronc, puis une partie par personne
sous une ligne « ⟦Partie n : Prénom⟧ » ; le serveur coupe et dépose chez chacune le tronc et sa partie. Une réponse sans
aucune ligne de partie ne se dépose chez personne : rien ne dit ce qui y est propre à l'une.

Ici, seulement les règles (forme, consigne, découpe) : sans réseau, testables telles quelles. Les lectures et les dépôts
sont dans routers/digisha.py.
"""
from __future__ import annotations

import re

MIN_PERSONNES = 2
MAX_PERSONNES = 10

MOTIF_SANS_PARTIES = ("La réponse n'a pas été découpée par personne : elle n'a été déposée dans les pages d'aucune "
                      "d'elles.")
MOTIF_PARTIE_MANQUE = "Une partie manquait : une personne n'a reçu que le tronc commun dans ses pages."

_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
# Une ligne seule « ⟦Partie 2 : Prénom⟧ » (le prénom est facultatif ; seul le numéro compte).
_MARQUE = re.compile(r"^[ \t]*⟦[ \t]*Partie[ \t]+(\d+)[ \t]*(?::[^⟧\n]*)?⟧[ \t]*$", re.M | re.I)
# Le modèle imite l'historique, où chaque ligne de partie est déjà devenue « **Pour Prénom** » (texte_entier) : il écrit alors
# lui-même cet en-tête juste avant (ou juste après) la ligne ⟦Partie n⟧. Mesuré le 19.12.2026 (décodage de 17h36 pour deux
# fiches) : l'en-tête de la première restait au bout du tronc et arrivait, vide, dans les pages de la seconde. Retiré avant
# de couper.
_ENTETE_AVANT = re.compile(r"^[ \t]*\*\*Pour[ \t][^\n]*\*\*[ \t]*\n(?:[ \t]*\n)*(?=[ \t]*⟦[ \t]*Partie[ \t]+\d)", re.M | re.I)
_ENTETE_APRES = re.compile(r"(^[ \t]*⟦[ \t]*Partie[ \t]+\d+[ \t]*(?::[^⟧\n]*)?⟧[ \t]*\n)(?:[ \t]*\n)*[ \t]*\*\*Pour[ \t][^\n]*\*\*[ \t]*(?:\n|$)",
                           re.M | re.I)

# Les champs d'une fiche qui disent qui la lit (lue_par_patrick_seul).
CHAMPS_LECTEURS = ("parcours,self_praticienne_svlbh_id,accompagnante_svlbh_id,praticienne_svlbh_id,referrer_svlbh_id,"
                   "collaborating_praticienne_ids")


def est_uuid(x) -> bool:
    return isinstance(x, str) and bool(_UUID.match(x))


def est_decodage(a_propos: str | None) -> bool:
    return (a_propos or "").strip().lower() in ("decodage", "décodage")


def erreur_de_forme(ids, fil_consultante_id: str | None, a_propos: str | None) -> str | None:
    """Ce qui ne va pas dans la demande, dit en une phrase (→ 422 avant le modèle) ; None si la forme est bonne."""
    if ids is None:
        return None
    if fil_consultante_id:
        return "fil_consultante_ids ou fil_consultante_id, pas les deux"
    if not est_decodage(a_propos):
        return "plusieurs personnes : seulement pour un décodage (a_propos « decodage »)"
    if not isinstance(ids, list) or not (MIN_PERSONNES <= len(ids) <= MAX_PERSONNES):
        return f"plusieurs personnes : de {MIN_PERSONNES} à {MAX_PERSONNES}"
    if any(not isinstance(i, str) or not _UUID.match(i) for i in ids):
        return "fil_consultante_ids : des identifiants de fiche"
    if len({i.lower() for i in ids}) != len(ids):
        return "fil_consultante_ids : la même personne deux fois"
    return None


def peut_ecrire(fiche: dict | None, moi: str, proprio: bool, lisibles: set[str]) -> bool:
    """La même porte que le dépôt en base (digisha_fil_deposer, 2026-12-08b) : sa propre fiche, une fiche dont elle est
    l'accompagnante, le propriétaire, ou une fiche de fils_lisibles(). Une fiche introuvable = non."""
    if not fiche:
        return False
    fid = str(fiche.get("consultante_id") or "").lower()
    return (proprio or fid in lisibles
            or str(fiche.get("self_praticienne_svlbh_id") or "").lower() == moi
            or str(fiche.get("accompagnante_svlbh_id") or "").lower() == moi)


def _nom(n: int, prenom: str | None) -> str:
    return prenom or f"personne {n}"


def lue_par_patrick_seul(fiche: dict | None, patrick: str) -> bool:
    """Une ST0 que Patrick est seul à lire : sans titulaire, et chaque lien (accompagnante, praticienne, référente,
    collaboratrices) vide ou lui. Patrick, 19.12.2026 : « Etrier Renata et Etrier Ranata sont des ST0 qui ne sont pas
    distribués et donc je suis le seul relecteur ». Tout doute = non."""
    patrick = str(patrick or "").lower()
    if not fiche or not patrick or str(fiche.get("parcours") or "").upper() != "ST0":
        return False
    if fiche.get("self_praticienne_svlbh_id"):
        return False
    for champ in ("accompagnante_svlbh_id", "praticienne_svlbh_id", "referrer_svlbh_id"):
        lien = str(fiche.get(champ) or "").lower()
        if lien and lien != patrick:
            return False
    collab = fiche.get("collaborating_praticienne_ids")
    if collab is None:
        return True
    return isinstance(collab, list) and all(str(x or "").lower() == patrick for x in collab)


def _sans_entetes_du_modele(texte: str) -> str:
    return _ENTETE_APRES.sub(r"\1", _ENTETE_AVANT.sub("", texte or ""))


# Patrick, 19.12.2026 : « ST0 Chaud n'est pas une personne : c'est un pattern de décodage » ; plus tôt : « Etrier Renata et
# Etrier Ranata sont des ST0 qui ne sont pas distribués et donc je suis le seul relecteur ».
PATTERN = (
    "Un ST0 chaud n'est pas une personne : c'est un pattern de décodage (Patrick, 19.12.2026). Son nom (« Christiane sur "
    "Augustin », « L'étrier de Gwenael ») dit les personnes du pattern ; Patrick est seul à le lire. Tu n'écris donc jamais à "
    "un pattern : pas de « toi », pas de « ta séance », pas de « si tu as mesuré de ton côté » ; tu écris à Patrick. Nomme "
    "qui il nomme, partout, tronc compris : les personnes, leurs prénoms, ce qui les relie.\n"
)
SANS_ENTETE = ("N'écris pas toi-même d'en-tête « Pour Prénom » avant ou après une ligne de partie : la ligne ⟦Partie n⟧ "
               "en tient lieu, le serveur l'écrit.")


def cadre(personnes: list[dict], patrick_seul: bool = False) -> str:
    """La consigne du tour : pour qui, et la forme tronc + parties que le serveur découpe. `patrick_seul` : toutes ces
    fiches sont des ST0 que Patrick est seul à lire (lue_par_patrick_seul) — il nomme qui il veut, DiGiSha lui écrit à lui."""
    liste = "\n".join(f"{n}. {_nom(n, p.get('prenom'))}" for n, p in enumerate(personnes, 1))
    if patrick_seul:
        return (
            "## « À propos de » — un décodage pour plusieurs ST0 chauds à la fois, que Patrick seul lit\n"
            "Patrick décode en une fois ces ST0 chauds, qui ont la même cause :\n"
            f"{liste}\n"
            + PATTERN +
            "Accompagne ce décodage comme une séance — mesures, lignées, canal — en t'appuyant sur les séances de chaque "
            "pattern ci-dessous. Le serveur range ta réponse dans les pages de chaque pattern ; écris donc ainsi :\n"
            "1. D'abord le tronc commun : la cause commune, et tout ce qui vaut pour tous.\n"
            "2. Puis, pour chaque pattern, dans l'ordre de la liste, une ligne seule « ⟦Partie n : Nom⟧ » (n = son numéro "
            "ci-dessus), suivie de ce qui lui est propre, appuyé sur SES séances.\n"
            "Chaque pattern a sa partie, même courte. " + SANS_ENTETE
        )
    return (
        "## « À propos de » — un décodage POUR plusieurs personnes à la fois\n"
        "Celle qui te parle (sa praticienne, ou Patrick) décode en une fois pour ces personnes, qui ont le même besoin :\n"
        f"{liste}\n"
        "Accompagne ce décodage comme une séance — mesures, lignées, canal — en t'appuyant sur les séances de chacune "
        "ci-dessous. Ce que tu écris va dans LEURS pages DiGiSha et elles le liront, mais chacune ne lit que le TRONC COMMUN "
        "et SA partie, jamais la partie d'une autre. Écris donc ainsi :\n"
        "1. D'abord le tronc commun : ce qui vaut pour toutes. Aucun prénom, rien de propre à l'une d'elles (ni ses "
        "séances, ni ses mesures, ni son histoire).\n"
        "2. Puis, pour chacune, dans l'ordre de la liste, une ligne seule « ⟦Partie n : Prénom⟧ » (n = son numéro "
        "ci-dessus), suivie de ce qui la concerne, elle seule, appuyé sur SES séances. Dans sa partie, ne nomme aucune "
        "autre personne.\n"
        "Chacune a sa partie, même courte. Tout ce qui vaut pour toutes va dans le tronc, jamais après une partie. Écris "
        "pour qu'elles puissent le recevoir, sans jugement sur elles et sans rien de ce que la praticienne garde pour elle. "
        + SANS_ENTETE
    )


def titre_seances(n: int, prenom: str | None, pattern: bool = False) -> str:
    if pattern:            # un ST0 chaud que Patrick seul lit : un pattern de décodage, pas une personne (19.12.2026)
        return (f"## Pattern {n} — {_nom(n, prenom)} : ses séances DiGiSha\n"
                "Ce qui a déjà été décodé sur ce pattern : pars de là pour SA partie, ne redemande pas ce qui est déjà "
                "posé.\n\n")
    return (f"## Personne {n} — {_nom(n, prenom)} : ses séances DiGiSha\n"
            "Ce qui a déjà été décodé pour elle : pars de là pour SA partie, ne redemande pas ce qui est déjà posé.\n\n")


def decouper(texte: str, n: int) -> tuple[str, dict[int, str]] | None:
    """(tronc, {numéro: partie}) ; None quand aucune ligne de partie n'est là. Un numéro hors de la liste ou déjà vu : son
    texte ne va chez personne (il peut viser une autre)."""
    texte = _sans_entetes_du_modele(texte)
    marques = list(_MARQUE.finditer(texte or ""))
    if not marques:
        return None
    tronc = texte[:marques[0].start()].strip()
    parties: dict[int, str] = {}
    vus: set[int] = set()
    for i, m in enumerate(marques):
        k = int(m.group(1))
        fin = marques[i + 1].start() if i + 1 < len(marques) else len(texte)
        if k in vus:                       # deux parties sous le même numéro : ambigu, aucune des deux ne part
            parties.pop(k, None)
            continue
        vus.add(k)
        if 1 <= k <= n:
            parties[k] = texte[m.end():fin].strip()
    return tronc, {k: v for k, v in parties.items() if v}


def texte_pour(tronc: str, partie: str | None, n: int, prenom: str | None) -> str:
    """Ce qui va dans les pages de la personne n : le tronc, puis sa partie sous son prénom."""
    morceaux = [tronc] if tronc else []
    if partie:
        morceaux.append(f"**Pour {_nom(n, prenom)}**\n{partie}")
    return "\n\n".join(morceaux)


def texte_entier(texte: str, personnes: list[dict]) -> str:
    """La réponse entière, pour la praticienne : chaque ligne de partie devient « **Pour Prénom** »."""
    def titre(m: re.Match) -> str:
        k = int(m.group(1))
        return f"**Pour {_nom(k, personnes[k - 1].get('prenom'))}**" if 1 <= k <= len(personnes) else m.group(0)
    return _MARQUE.sub(titre, _sans_entetes_du_modele(texte))
