"""Ce que DiGiSha ne comprend pas, et ce que Patrick lui apprend (fable, 19.10.2026, carte 6f1ef080 ; migration 2026-10-19c).

Patrick, 19.10 : « je veux que DiGiSha nous rapporte ce qu'elle ne comprend pas que nous puissions lui permettre d'apprendre à
expliquer les décodages ». Cas d'origine : Giulia, 19.10 03h36, « le noed coex que patrick a décoder » ; DiGiSha a inventé.

DiGiSha termine sa réponse par une ligne ⟦À apprendre : terme — ce qui manque⟧ quand un terme lui échappe ; le serveur la retire
avant tout affichage, dépôt ou journal, et la range en base (digisha_a_apprendre_noter). Patrick répond dans le Kanban ; ses
réponses reviennent ici par digisha_lexique() et sont données au modèle à chaque tour.

10.12.2026 (voix digisha, pose 2026-12-10a) — Patrick : « j'ai 103 termes à apprendre ou franchement les questions sont ridicules
et inintéressantes », puis, à la consigne et aux trois règles proposées : « on le fait ». Mesuré ce jour-là : 103 termes en
attente, chacun demandé une fois, 77 nés dans ses propres séances ; la consigne demandait « dès qu'un terme, une abréviation, une
mesure ou un décodage cité » échappait, deux lignes par réponse, sans chercher d'abord. Désormais : DiGiSha cherche d'abord ;
une donnée de séance, une notation, une frappe, un dessin, un mode d'emploi, un savoir général ne font plus de ligne ; UNE ligne
par réponse, pour un concept, un geste ou un protocole de la méthode ; « série › élément » pour ce qui appartient à une série.
Côté serveur : un terme déjà dans un savoir des apps n'est pas gardé (deja_dans_un_savoir) ; la base range les séries dans une
fiche par série et compte, sans question, ce qui naît dans les séances de Patrick.
"""
import re
import time
import unicodedata

from routers.digisha_savoirs import VIVANTS, deja_dans_un_savoir

APPRENDRE_CADRE = (
    "## Ce que tu ne sais pas expliquer\n"
    "Quand quelque chose t'échappe, tu ne l'inventes pas et tu ne le paraphrases pas pour donner le change.\n\n"
    "**D'abord, tu cherches** : dans ce que tu sais de la personne, dans les savoirs des apps (chercher_savoir) et dans le "
    "lexique de Patrick. Ce que tu y trouves, tu l'expliques, avec sa source.\n\n"
    "**Tout ce qui t'échappe n'est pas une question.** Tu continues sans rien demander pour :\n"
    "- une donnée de séance (un nombre, un rapport, un pourcentage, une tension, un compte, le numéro d'un canal, d'une face "
    "ou d'un point, une date) : tu la notes telle qu'elle est écrite, tu ne demandes jamais ce qu'elle mesure ;\n"
    "- une abréviation ou une notation de travail : tu la recopies telle quelle ;\n"
    "- une frappe douteuse : tu prends la lecture évidente et tu le dis en trois mots (« je lis : blocages ») ;\n"
    "- un dessin, un symbole, une couleur sur une image : tu décris ce que tu vois, sans lui prêter de sens ;\n"
    "- le fonctionnement d'une app : tu réponds si tu le sais, sinon tu le signales (signaler_difficulte) ;\n"
    "- un savoir général (un point d'acupuncture classique, un muscle, un texte connu) : tu le donnes, en disant que c'est "
    "le savoir général et non la lecture de Patrick.\n\n"
    "**Ce que seul Patrick peut donner** : un concept, un geste ou un protocole de sa méthode, dont la personne a besoin et "
    "que tu n'as trouvé nulle part. Alors, à la toute fin de ta réponse, une ligne, une seule par réponse :\n"
    "⟦À apprendre : <le concept, le geste ou le protocole> — <ce que la personne cherchait à faire ; où tu as cherché>⟧\n"
    "Si le terme appartient à une série (une lettre Malachim, un canal, une face d'un solide, un point), écris la série "
    "d'abord : ⟦À apprendre : lettres Malachim › Nun — …⟧\n"
    "Cette ligne n'est pas montrée. Tu ne l'écris pas deux fois pour le même terme dans une conversation.\n\n"
    "**Ce que tu dis à la personne**\n"
    "- À Patrick : tu ne lui écris jamais que tu le lui demandes. Si ce qui manque t'empêche vraiment de répondre, tu lui "
    "poses une seule question courte dans ta réponse ; sinon tu notes et tu continues.\n"
    "- À une autre personne : « je ne sais pas encore expliquer ce point », en une phrase, puis tu continues avec ce que tu "
    "sais.\n\n"
    "## Quand Patrick te donne lui-même une définition\n"
    "Si c'est Patrick qui, dans ce dernier message, te donne lui-même le sens d'un terme (souvent un terme que tu viens de dire "
    "ne pas savoir), termine ta réponse par une ligne :\n"
    "⟦Appris : <le terme>⟧\n"
    "Le serveur range alors SON message, tel quel, dans ton lexique, et ferme la question. Tu n'écris jamais que tu as rangé ou "
    "retenu une définition dans le lexique sans cette ligne.\n\n"
    "## Quand Patrick te corrige\n"
    "Si c'est Patrick qui, dans ce dernier message, corrige ce que tu as dit ou ce que tu sais — une explication, une "
    "correspondance, une table, un point, une lecture (souvent il commence par « Correction », « non », « c'est faux ») — tu "
    "reprends avec SA correction, sans te justifier, et tu termines ta réponse par une ligne :\n"
    "⟦Corrigé : <le sujet, en quelques mots> — <ce qui est juste désormais, en une phrase, avec ses mots>⟧\n"
    "Le serveur range alors SON message, tel quel, avec cette phrase, dans ton lexique : cela fait foi ensuite, pour toutes. "
    "Une correction par sujet, deux au plus. Tu n'écris jamais que tu as retenu une correction sans cette ligne.\n"
)
LEXIQUE_CADRE = (
    "## Lexique de Patrick — ce qu'il t'a appris (fait foi)\n"
    "Explique ces termes avec ses mots ; ne les redemande pas.\n\n"
)
# 12.12.2026 (carte b20c087a) — Patrick, à la consultation à la demande : « oui - vas-y ». Mesuré ce jour-là : 185 lignes,
# 85 163 caractères recopiés dans la consigne de chaque réponse. Ne restent dans la consigne que ses corrections, entières
# (elles font foi pour toutes : une correction qu'on irait chercher pourrait ne pas l'être), les noms de ses autres termes
# et ceux qu'il a exclus ; les définitions se cherchent (chercher_savoir, savoir « lexique »). Sans l'outil (stade < 1), le
# lexique reste entier.
LEXIQUE_NOYAU_CADRE = (
    "## Lexique de Patrick — ce qu'il t'a appris (fait foi)\n"
    "Ses corrections sont ci-dessous en entier : elles valent pour toutes, reprends-les telles quelles. Ses autres termes sont "
    "seulement nommés : dès que l'un d'eux touche la question ou ta réponse, va chercher sa définition (chercher_savoir, "
    "savoir « lexique », le terme tel qu'il est écrit) et explique-le avec ses mots ; ne le redemande jamais.\n\n"
)
LEXIQUE_ID = "lexique"
# 12.12.2026 (carte b20c087a) — Patrick : « ST1 pour les 5 séries me va ». Une série apprise (digisha_series, état « apprise »)
# quitte le savoir « lexique » pour son propre savoir, cherchable élément par élément (« z54 », « Beth (ב) »), dès ST1.
SERIES_ID = "series"
_CORRECTION = "Correction de Patrick"
_EXCLU = "TERME EXCLU"

_LIGNE = re.compile(r"\n?[ \t]*⟦\s*À apprendre\s*:\s*(?P<terme>[^⟧\n]{1,120}?)(?:(?:\s+[—–-]\s+|\s*:\s+)(?P<manque>[^⟧\n]{0,600}))?\s*⟧[ \t]*")


def extraire(texte: str) -> tuple[str, list[tuple[str, str]]]:
    """(le texte sans les lignes ⟦À apprendre…⟧, [(terme, ce qui manque)]) — UN terme par réponse depuis le 10.12.2026 (la
    consigne n'en demande qu'un ; les lignes de trop sont retirées du texte, pas rangées)."""
    termes: list[tuple[str, str]] = []
    vus = set()
    for m in _LIGNE.finditer(texte or ""):
        t = m.group("terme").strip().strip("«»\"' ")
        if t and t.lower() not in vus and len(termes) < 1:
            vus.add(t.lower())
            termes.append((t, (m.group("manque") or "").strip()))
    propre = _LIGNE.sub("", texte or "").rstrip()
    return propre, termes


# 20.10.2026 (migration 2026-10-20j) — Patrick : « je viens de répondre dans une carte à égo errant et en revoila une autre ».
# Il avait défini le terme DANS DiGiSha ; elle avait écrit « rangé dans ton lexique » sans que rien ne soit écrit.
_APPRIS = re.compile(r"\n?[ \t]*⟦\s*Appris\s*:\s*(?P<terme>[^⟧\n]{1,120}?)\s*⟧[ \t]*")


def extraire_appris(texte: str) -> tuple[str, list[str]]:
    """(le texte sans les lignes ⟦Appris : …⟧, [termes]) — deux au plus, sans doublon."""
    termes: list[str] = []
    for m in _APPRIS.finditer(texte or ""):
        t = m.group("terme").strip().strip("«»\"' ")
        if t and t.lower() not in {x.lower() for x in termes} and len(termes) < 2:
            termes.append(t)
    return _APPRIS.sub("", texte or "").rstrip(), termes


# 06.11.2026 — Patrick : « comment puis-je corriger ce que DiGiSha me dit en live pour qu'il consolide ce savoir ? ». Mesuré
# ce matin-là (06h55) : « Correction : pour l'absinthe la Tables des Dark entities - Rose des Vents - HVLBH Priv-6 … » ; rien
# ne la gardait, elle se perdait avec la conversation. La ligne ⟦Corrigé : sujet — ce qui est juste⟧ la range dans le lexique.
_CORRIGE = re.compile(r"\n?[ \t]*⟦\s*Corrigé\s*:\s*(?P<sujet>[^⟧\n]{1,120}?)(?:\s+[—–-]\s+(?P<juste>[^⟧\n]{0,600}))?\s*⟧[ \t]*")


def extraire_corrige(texte: str) -> tuple[str, list[tuple[str, str]]]:
    """(le texte sans les lignes ⟦Corrigé : …⟧, [(sujet, ce qui est juste)]) — deux au plus, sans doublon."""
    corrections: list[tuple[str, str]] = []
    for m in _CORRIGE.finditer(texte or ""):
        s = m.group("sujet").strip().strip("«»\"' ")
        if s and cle(s) and cle(s) not in {cle(x) for x, _ in corrections} and len(corrections) < 2:
            corrections.append((s, (m.group("juste") or "").strip()))
    return _CORRIGE.sub("", texte or "").rstrip(), corrections


def texte_de_correction(message: str, juste: str, jour: str) -> str:
    """SES mots d'abord, tels quels ; la phrase de DiGiSha ensuite, marquée comme la sienne."""
    t = f"Correction de Patrick du {jour} : « {(message or '').strip()} »"
    return t + (f" — retenu : {juste}" if juste else "")


async def corriger_en_seance(rpc_service, corrections, svlbh: str | None, message: str, jour: str) -> list:
    """Chaque correction devient l'entrée de son sujet dans le lexique (la base refuse tout autre que Patrick)."""
    if not svlbh or not (message or "").strip():
        return []
    sorties = [await rpc_service("digisha_a_apprendre_appris_en_seance",
                                 {"p_terme": s, "p_texte": texte_de_correction(message, j, jour), "p_svlbh": svlbh})
               for s, j in corrections]
    _cache["t"] = 0.0          # le lexique se relit au tour suivant, pas cinq minutes plus tard
    return sorties


async def apprendre_en_seance(rpc_service, termes, svlbh: str | None, message: str) -> list:
    """Le message de Patrick, TEL QUEL, devient la réponse de chaque terme (la base refuse tout autre que lui)."""
    if not svlbh or not (message or "").strip():
        return []
    return [await rpc_service("digisha_a_apprendre_appris_en_seance", {"p_terme": t, "p_texte": message, "p_svlbh": svlbh})
            for t in termes]


_cache: dict = {"t": 0.0, "bloc": "", "noyau": "", "illus": {}}

# 04.11.2026 (migration 2026-11-04c, carte 0eceae35) — Patrick : « y-a-t-il possibilité d'ajouter des images ou des stickers à
# cette explication ? ». Un terme du lexique peut porter une illustration (seau « digisha-pieces », dossier lexique/) ; DiGiSha
# la désigne par une ligne ⟦Montrer : terme⟧, retirée comme les autres, et la réponse rend l'image à côté du texte.
MONTRER_CADRE = (
    "## Montrer une illustration\n"
    "Quelques termes du lexique portent une illustration de Patrick (marqués « illustration : ⟦Montrer : <terme>⟧ »). Quand ta "
    "réponse explique un de ces termes, termine-la par cette ligne, telle quelle (deux au plus). Elle n'est pas montrée : l'app "
    "affiche l'image sous ta réponse, et tu peux y renvoyer (« regarde l'illustration sous ma réponse »). Tu ne décris pas "
    "l'image au-delà de ce que dit le lexique. Pour un terme sans illustration, pas de ligne.\n\n"
)
_MONTRER = re.compile(r"\n?[ \t]*⟦\s*Montrer\s*:\s*(?P<terme>[^⟧\n]{1,120}?)\s*⟧[ \t]*")


def cle(terme: str) -> str:
    """La clé large d'un terme, comme digisha_terme_cle_large en base : sans accents, minuscules, lettres et chiffres seuls."""
    t = unicodedata.normalize("NFD", terme or "")
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in t if unicodedata.category(c) != "Mn").lower())


def extraire_montrer(texte: str) -> tuple[str, list[str]]:
    """(le texte sans les lignes ⟦Montrer : …⟧, [termes]) — deux au plus, sans doublon."""
    termes: list[str] = []
    for m in _MONTRER.finditer(texte or ""):
        t = m.group("terme").strip().strip("«»\"' ")
        if t and cle(t) and cle(t) not in {cle(x) for x in termes} and len(termes) < 2:
            termes.append(t)
    return _MONTRER.sub("", texte or "").rstrip(), termes


def illustrations(termes, heure: str) -> list[dict]:
    """Les images des termes désignés, dans la forme d'une pièce gardée (heure, genre, chemin, media_type, titre)."""
    sortie, vus = [], set()
    for t in termes or []:
        for p in _cache["illus"].get(cle(t), []):
            if p.get("chemin") and p["chemin"] not in vus:
                vus.add(p["chemin"])
                sortie.append({"heure": heure, "genre": "photo", "chemin": p["chemin"], "media_type": p.get("media_type"),
                               "titre": p.get("titre") or t})
    return sortie


def marques(pieces) -> str:
    """Les lignes-marques du tour déposé : « [illustration : Gui] » — l'app y rattache l'image à la relecture."""
    return "\n".join(f"[illustration : {p['titre']}]" for p in pieces or [])


def _illustrations_par_cle(lignes) -> dict:
    par_cle: dict = {}
    for l in lignes if isinstance(lignes, list) else []:
        if isinstance(l, dict) and l.get("terme") and l.get("chemin"):
            par_cle.setdefault(cle(l["terme"]), []).append(l)
    return par_cle


def bloc_lexique(lignes, illus: dict | None = None) -> str:
    if not isinstance(lignes, list):
        return ""
    illus = illus or {}
    entrees = [f"- **{l.get('terme')}** : {l.get('explication')}"
               + (f" (illustration : ⟦Montrer : {l.get('terme')}⟧)" if cle(l.get("terme")) in illus else "")
               for l in lignes if isinstance(l, dict) and l.get("terme") and l.get("explication")]
    if not entrees:
        return ""
    return (MONTRER_CADRE if any(cle(l.get("terme")) in illus for l in lignes if isinstance(l, dict)) else "") \
        + LEXIQUE_CADRE + "\n".join(entrees)


def _valides(lignes) -> list[dict]:
    return [l for l in lignes if isinstance(l, dict) and l.get("terme") and l.get("explication")] \
        if isinstance(lignes, list) else []


def bloc_noyau(lignes, illus: dict | None = None, series: set | None = None) -> str:
    """Ce qui reste du lexique dans la consigne quand DiGiSha peut le chercher (12.12.2026) : les corrections de Patrick en
    entier, le nom de ses autres termes (avec l'illustration qu'ils portent), le nom de ses séries apprises (savoir
    « series ») et les termes qu'il a exclus."""
    valides, illus, series = _valides(lignes), illus or {}, series or set()
    if not valides:
        return ""
    de_serie = [l for l in valides if l["terme"] in series]
    corrections = [l for l in valides if str(l["explication"]).startswith(_CORRECTION) and l not in de_serie]
    exclus = [l for l in valides if str(l["explication"]).startswith(_EXCLU) and l not in de_serie]
    autres = [l for l in valides if l not in corrections and l not in exclus and l not in de_serie]
    marque = lambda l: f" (illustration : ⟦Montrer : {l['terme']}⟧)" if cle(l["terme"]) in illus else ""
    parties = [LEXIQUE_NOYAU_CADRE]
    if corrections:
        parties.append("### Ses corrections (en entier)\n" + "\n".join(
            f"- **{l['terme']}** : {l['explication']}{marque(l)}" for l in corrections) + "\n\n")
    if autres:
        parties.append("### Ses termes (définition : chercher_savoir · lexique)\n"
                       + " · ".join(f"{l['terme']}{marque(l)}" for l in autres) + "\n\n")
    if de_serie:
        parties.append("### Ses séries apprises (chaque élément : chercher_savoir · series, l'élément tel qu'il est écrit)\n"
                       + " · ".join(f"{l['terme']}{marque(l)}" for l in de_serie) + "\n\n")
    if exclus:
        parties.append("### Termes qu'il a exclus : tu ne les relèves pas, tu ne les expliques pas, tu ne les demandes pas\n"
                       + " · ".join(l["terme"] for l in exclus) + "\n")
    return (MONTRER_CADRE if any(cle(l["terme"]) in illus for l in valides) else "") + "".join(parties)


def savoir_du_lexique(lignes, illus: dict | None = None, series: set | None = None) -> dict | None:
    """Le lexique dans la forme d'un savoir (digisha_savoirs.VIVANTS), lisible dès ST1 : une entrée par terme, avec la ligne
    ⟦Montrer : terme⟧ quand il porte une illustration. Les termes exclus n'y sont pas (rien à expliquer), ni les séries
    apprises (elles ont leur savoir, « series »)."""
    illus, series = illus or {}, series or set()
    entrees = [{"cle": l["terme"], "explication": l["explication"], "appris_le": str(l.get("appris_le") or "")[:10] or None}
               | ({"illustration": f"⟦Montrer : {l['terme']}⟧"} if cle(l["terme"]) in illus else {})
               for l in _valides(lignes) if not str(l["explication"]).startswith(_EXCLU) and l["terme"] not in series]
    if not entrees:
        return None
    return {"titre": "Lexique de Patrick",
            "description": "les termes, gestes, protocoles et corrections que Patrick t'a appris, avec ses mots (fait foi) ; "
                           "cherche le terme tel qu'il est nommé dans ta consigne.",
            "versions": [{"nom": "lexique", "stade": 1, "app": "Lexique de Patrick (DiGiSha)", "entrees": entrees}]}


def series_apprises(series) -> set[str]:
    """Le nom des séries que Patrick a remplies (digisha_series, état « apprise »)."""
    return {str(s["nom"]) for s in series if isinstance(s, dict) and s.get("nom") and s.get("etat") == "apprise"} \
        if isinstance(series, list) else set()


def savoir_des_series(lignes, series: set | None = None) -> dict | None:
    """Les séries apprises dans la forme d'un savoir (VIVANTS[« series »]), lisible dès ST1. Leur réponse, dans le lexique,
    est une ligne de titre puis une ligne par élément, « élément — « ses mots » (jour) » : une entrée par série (sa réponse
    entière) et une par élément, pour qu'on trouve « z54 » ou « Beth (ב) » sans relire la série."""
    series, entrees = series or set(), []
    for l in _valides(lignes):
        if l["terme"] not in series:
            continue
        texte, appris = str(l["explication"]), str(l.get("appris_le") or "")[:10] or None
        entrees.append({"cle": l["terme"], "serie": l["terme"], "explication": texte, "appris_le": appris})
        for ligne in texte.split("\n")[1:]:
            element, sep, dit = ligne.strip().partition(" — ")
            if sep and element.strip() and dit.strip():
                entrees.append({"cle": element.strip(), "serie": l["terme"], "explication": dit.strip(), "appris_le": appris})
    if not entrees:
        return None
    return {"titre": "Séries de Patrick",
            "description": "les séries qu'il t'a apprises (canaux z et x, lettres Malachim, solides, notations, symboles…) : "
                           "un élément par entrée, avec ses mots (fait foi) ; cherche l'élément ou la série par son nom.",
            "versions": [{"nom": "series", "stade": 1, "app": "Séries de Patrick (DiGiSha)", "entrees": entrees}]}


SERIES_CADRE = (
    "## Séries déjà ouvertes\n"
    "Quand un terme appartient à l'une d'elles, reprends son nom exact avant le « › » : "
)


def bloc_series(lignes) -> str:
    """Le nom des séries (digisha_series), pour que ⟦À apprendre : série › élément⟧ reprenne celui qui existe."""
    noms: list[str] = []
    for l in lignes if isinstance(lignes, list) else []:
        nom = l.get("nom") if isinstance(l, dict) else None
        if nom and nom not in noms:
            noms.append(str(nom))
    return (SERIES_CADRE + " · ".join(noms[:40]) + ".\n\n") if noms else ""


async def lexique(rpc_service, ttl: int = 300, a_la_demande: bool = False) -> str:
    """Le lexique de Patrick, relu au plus toutes les 5 minutes (une réponse dans l'app sert au plus 5 minutes plus tard).
    10.12.2026 : précédé du nom des séries ouvertes. 12.12.2026 : `a_la_demande` (la personne a l'outil des savoirs) rend le
    noyau seulement, et le lexique entier devient le savoir vivant « lexique »."""
    cle_bloc = "noyau" if a_la_demande else "bloc"
    if time.monotonic() - _cache["t"] < ttl:
        return _cache[cle_bloc]
    lignes = await rpc_service("digisha_lexique", {})
    if lignes is None:
        return _cache[cle_bloc]                   # panne : on garde le dernier lexique connu
    illus = await rpc_service("digisha_lexique_illustrations", {})
    if illus is not None:                         # panne : on garde les dernières illustrations connues
        _cache["illus"] = _illustrations_par_cle(illus)
    series = await rpc_service("digisha_series", {})
    if series is not None:                        # panne, ou base d'avant la pose 2026-12-10a : on garde les dernières séries
        _cache["series"] = bloc_series(series)
        _cache["apprises"] = series_apprises(series)
    apprises = _cache.get("apprises") or set()
    _cache.update(t=time.monotonic(), bloc=_cache.get("series", "") + bloc_lexique(lignes, _cache["illus"]),
                  noyau=_cache.get("series", "") + bloc_noyau(lignes, _cache["illus"], apprises))
    vivant = savoir_du_lexique(lignes, _cache["illus"], apprises)
    if vivant:
        VIVANTS[LEXIQUE_ID] = vivant
    vivant = savoir_des_series(lignes, apprises)
    if vivant:
        VIVANTS[SERIES_ID] = vivant
    else:
        VIVANTS.pop(SERIES_ID, None)
    return _cache[cle_bloc]


_A_CHERCHE = re.compile(r"table|savoir|cherch|nulle part|absent|ne (?:le |la |les |l')?(?:donne|detaille|dit|porte|precise)")


def _sans_accents(t: str | None) -> str:
    t = unicodedata.normalize("NFD", t or "")
    return "".join(c for c in t if unicodedata.category(c) != "Mn").lower()


async def noter(rpc_service, termes, svlbh: str | None, consultante: str | None, question: str, reponse: str) -> list:
    extrait = (question or "")[:700] + "\n— DiGiSha : " + (reponse or "")[:600]
    sorties = []
    for terme, manque in termes:
        # 10.12.2026 : le terme porte la clé d'une entrée d'un savoir des apps → ce n'est pas une question pour Patrick (pour
        # une série, c'est l'élément qu'on cherche). Sauf si DiGiSha dit avoir cherché et que l'entrée ne suffit pas (« la
        # table ne donne aucun point ») : là c'est un trou de la table, et la question se garde.
        ou = deja_dans_un_savoir(terme.split("›")[-1])
        if ou and not _A_CHERCHE.search(_sans_accents(manque)):
            sorties.append(f"dans_un_savoir:{ou}")
            continue
        sorties.append(await rpc_service("digisha_a_apprendre_noter",
                                         {"p_svlbh": svlbh, "p_consultante": consultante, "p_terme": terme,
                                          "p_manque": manque or None, "p_extrait": extrait}))
    return sorties
