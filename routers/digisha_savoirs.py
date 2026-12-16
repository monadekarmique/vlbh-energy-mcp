"""Les savoirs des apps, que DiGiSha va chercher lui-même (fable, 06.11.2026).

Patrick, 06.11 : « je trouve que DiGiSha n'utilise pas encore assez les savoirs croisés de mes app » ; « comment puis-je lui
donner des instructions d'aller chercher de l'info ? » ; « oui tu construis la marque corrigé et les 5 savoirs ».
Mesuré ce jour-là : la consigne active (digisha-v2.5) ne nommait ni méridien, ni Palette, ni hDOM, ni Phantom ; DiGiSha n'a
aucun outil et ne sait que ce qu'on lui donne à chaque tour.

Les cinq savoirs les plus croisés des apps sont extraits TELS QUELS par scripts/extraire_savoirs_apps.mjs dans
data/savoirs_apps.json. DiGiSha les consulte par un outil, `chercher_savoir`, quand la question les touche ou quand on le
lui demande (« va chercher NNO dans la Rose des Vents »). Chaque version porte le stade de l'app qui la montre ; une personne
ne lit que les versions de son stade et des stades en dessous (Patrick : « ils sont le savoir au stade ST2, ST3 et ST4 »).
"""
import json
import logging
import re
import unicodedata
from pathlib import Path

log = logging.getLogger("digisha")

_FICHIER = Path(__file__).resolve().parent.parent / "data" / "savoirs_apps.json"
try:
    SAVOIRS: dict = json.loads(_FICHIER.read_text(encoding="utf-8"))["savoirs"]
except (OSError, ValueError, KeyError) as exc:          # jamais bloquant : DiGiSha répond sans l'outil
    log.error("digisha — savoirs des apps illisibles (%s) : l'outil chercher_savoir est retiré", exc)
    SAVOIRS = {}
# Savoirs d'enseignement posés à côté (data/savoir_*.json, même forme) : ils ne viennent pas des apps, l'extracteur ne les
# réécrit donc jamais. Premier : la Semaine d'accélération du 05–10.10.2026 en 36 modules (Patrick, 21.11.2026 ; validés
# à 300 % le 08.12.2026 : « les 36 Modules sont ok pour DiGiSha 300% »).
for _f in sorted(_FICHIER.parent.glob("savoir_*.json")):
    try:
        SAVOIRS.update(json.loads(_f.read_text(encoding="utf-8"))["savoirs"])
    except (OSError, ValueError, KeyError) as exc:      # jamais bloquant
        log.error("digisha — savoir %s illisible (%s) : ignoré", _f.name, exc)


def _cle_large(terme: str) -> str:
    """La clé large d'un terme, comme digisha_apprendre.cle (qui importe ce module : la fonction est recopiée, pas importée)."""
    t = unicodedata.normalize("NFD", terme or "")
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in t if unicodedata.category(c) != "Mn").lower())


# Les images d'un savoir (12.12.2026, Patrick : « il va falloir modifier DiGiSha pour que les médias y entrent aussi »).
# Une entrée qui porte « illustrations » les désigne dans le seau digisha-pieces (dossier lexique/, que toute app lit) ;
# son champ « montrer » est la ligne ⟦Montrer : <clé de l'entrée>⟧ que DiGiSha écrit pour les afficher sous sa réponse,
# comme celles du lexique. Par clé large : (stade de la version, images).
_ILLUS_SAVOIRS: dict[str, list[tuple[int, list[dict]]]] = {}
for _s in SAVOIRS.values():
    for _v in _s.get("versions", []):
        for _e in _v.get("entrees", []):
            if _e.get("illustrations") and _e.get("cle"):
                _ILLUS_SAVOIRS.setdefault(_cle_large(_e["cle"]), []).append((int(_v.get("stade") or 99), _e["illustrations"]))


def illustrations(termes, heure: str, stade: int, deja=()) -> list[dict]:
    """Les images des entrées de savoir désignées par ⟦Montrer : <clé>⟧, lisibles à ce stade seulement, dans la forme d'une
    pièce gardée (heure, genre, chemin, media_type, titre) ; `deja` : les chemins déjà rendus (le lexique passe avant)."""
    sortie, vus = [], set(deja or ())
    for t in termes or []:
        for st, pieces in _ILLUS_SAVOIRS.get(_cle_large(t), []) + _illustrations_vivantes(_cle_large(t)):
            if st > stade:
                continue
            for p in pieces:
                if p.get("chemin") and p["chemin"] not in vus:
                    vus.add(p["chemin"])
                    sortie.append({"heure": heure, "genre": "photo", "chemin": p["chemin"],
                                   "media_type": p.get("media_type"), "titre": p.get("titre") or t})
    return sortie


def videos_des_savoirs(termes, stade: int, plafond: int = 5) -> list[dict]:
    """Les vidéos que Patrick a choisies pour les entrées de savoir vivant désignées par ⟦Montrer : <clé>⟧ (16.12.2026, pose
    2026-12-16a : les suites de chat), lisibles à ce stade seulement : [{video_id, debut_s, fin_s, vibration, libelle}],
    dans l'ordre des termes puis de son choix, sans doublon (même vidéo au même extrait), `plafond` au plus."""
    sortie, vus = [], set()
    for t in termes or []:
        cle = _cle_large(t)
        for s in list(VIVANTS.values()):
            for v in s.get("versions", []) if isinstance(s, dict) else []:
                if int(v.get("stade") or 99) > stade:
                    continue
                for e in v.get("entrees", []):
                    if not e.get("videos_choisies") or not e.get("cle") or _cle_large(e["cle"]) != cle:
                        continue
                    for vid in e["videos_choisies"]:
                        k = (vid.get("video_id"), vid.get("debut_s"), vid.get("fin_s"))
                        if k in vus or len(sortie) >= plafond:
                            continue
                        vus.add(k)
                        sortie.append(dict(vid))
    return sortie


def _illustrations_vivantes(cle: str) -> list[tuple[int, list[dict]]]:
    """Les images d'une entrée d'un savoir vivant (15.12.2026 : les photos des suites de chat) — relues à chaque appel, car
    ces savoirs changent sans redémarrage ; le lexique, lui, a les siennes (digisha_apprendre)."""
    sortie = []
    for s in list(VIVANTS.values()):
        for v in s.get("versions", []) if isinstance(s, dict) else []:
            for e in v.get("entrees", []):
                if e.get("illustrations") and e.get("cle") and _cle_large(e["cle"]) == cle:
                    sortie.append((int(v.get("stade") or 99), e["illustrations"]))
    return sortie


MAX_TOURS_OUTIL = 2            # deux recherches au plus par réponse : la latence et le coût restent bornés
# Savoirs vivants (12.12.2026, carte b20c087a) : tirés de la base par leur module et relus à son rythme — aujourd'hui le
# lexique de Patrick (digisha_apprendre.lexique). L'outil les offre et les cherche comme les autres ; deja_dans_un_savoir ne
# les lit pas (le lexique a ses illustrations, et ses termes se règlent en base). 15.12.2026 : les illustrations, si — une
# suite de chat peut porter des photos (_illustrations_vivantes).
VIVANTS: dict = {}


def _tous() -> dict:
    return {**SAVOIRS, **VIVANTS}


MAX_CAR_RESULTAT = 7000        # ce que rend une recherche, au plus
MAX_RESULTATS = 6

OUTIL_NOM = "chercher_savoir"
DERNIERE_PASSE = ("(Plus de recherche possible pour cette réponse : réponds maintenant à la question, avec ce que les "
                  "recherches ont rendu, et dis ce qui manque s'il manque quelque chose.)")


def stade_de(stx: str | None, proprietaire: bool = False) -> int:
    """« ST4 » → 4 ; le propriétaire lit tout ; illisible → 0 (aucune version)."""
    if proprietaire:
        return 9
    m = re.match(r"\s*ST\s*(\d+)", stx or "", re.I)
    return int(m.group(1)) if m else 0


def _plat(t: str) -> str:
    t = unicodedata.normalize("NFD", t or "")
    return "".join(c for c in t if unicodedata.category(c) != "Mn").lower()


def _mots(requete: str) -> list[str]:
    vus, sortie = set(), []
    # 04.12.2026 : un numéro pointé reste UN mot (« 3.4 », « 12.10 », « 04.1.3 ») — découpé en « 3 » et « 4 », le programme
    # négatif 4.3 sortait autant que le 3.4. Un point suivi d'un chiffre seulement : « fin. » reste « fin ».
    for m in re.findall(r"[0-9a-z](?:[0-9a-z\-]|\.(?=[0-9]))*", _plat(requete)):
        m = m.strip("-")
        # 14.11.2026 : un chiffre seul compte (« face 8 » rendait les faces 1 et 2 : le 8 était jeté, restait « face »).
        if (len(m) >= 2 or m.isdigit()) and m not in vus and m not in _VIDES:
            vus.add(m)
            sortie.append(m)
    return sortie


_VIDES = {"le", "la", "les", "de", "des", "du", "un", "une", "et", "ou", "en", "dans", "sur", "pour", "par", "avec", "que",
          "qui", "quoi", "est", "sont", "au", "aux", "ce", "cette", "ces", "son", "sa", "ses", "mon", "ma", "mes", "the", "of"}


def versions_lisibles(savoir: dict, stade: int) -> list[dict]:
    return [v for v in savoir.get("versions", []) if int(v.get("stade") or 99) <= stade]


def outil(stade: int) -> dict | None:
    """La définition de l'outil pour ce stade — None si aucune version ne lui est lisible."""
    lisibles = {k: s for k, s in _tous().items() if versions_lisibles(s, stade)}
    if not lisibles:
        return None
    liste = "\n".join(f"- {k} : {s['titre']} — {s['description']}" for k, s in lisibles.items())
    return {
        "name": OUTIL_NOM,
        "description": (
            "Cherche dans les savoirs des apps de Patrick (tables codées dans ses apps, données telles quelles). "
            "Donne le savoir et ce que tu cherches : une direction (NNO), un type (KI-DE-03), une séphirah (Hod), un esprit "
            "(Hun), une paire (hun→shen), un point (GV4), une dimension (D8), un organe, une émotion, une teinte (#660033)… "
            "Requête vide : la liste des entrées du savoir.\n" + liste),
        "input_schema": {
            "type": "object",
            "properties": {
                "savoir": {"type": "string", "enum": list(lisibles)},
                "requete": {"type": "string", "description": "Ce que tu cherches, en quelques mots ou une clé."},
            },
            "required": ["savoir", "requete"],
        },
    }


def _familles_energies() -> tuple[int, int]:
    """Le nombre d'énergies parasitaires permanentes et temporaires du catalogue extrait du socle (le cadre suit le socle
    quand Patrick en ajoute : 15.12.2026, carte 3113f4bd)."""
    try:
        entrees = SAVOIRS["energies_parasitaires"]["versions"][0]["entrees"]
    except (KeyError, IndexError, TypeError):
        return 0, 0
    return (sum(e.get("famille") == "permanente" for e in entrees), sum(e.get("famille") == "temporaire" for e in entrees))


_PERM, _TEMP = _familles_energies()

SAVOIRS_CADRE = (
    "## Les savoirs des apps de Patrick — va les chercher\n"
    "Tu as un outil, `chercher_savoir`, qui ouvre les tables codées dans les apps de Patrick : la Rose des Vents du Hara, les "
    "types DE de la Lignée masculine, l'arbre des Séphiroth chromatique et les Tores de Lumière, les Wu Shen et la "
    "DynaPathoMu, les chakras hDOM par dimension, les portes d'entrée du Gu Zheng 蠱症 (ex-Phantom Matrix), les 120 programmes négatifs de défunts de l'onglet "
    "Libération PN et les 7 FCD (fausses croyances directrices) de son menu voisin, les pages 110 Hz de svlbh.com (chambres résonantes, ondes cérébrales, instrument duo), et les "
    f"{_PERM + _TEMP} énergies parasitaires de l'onglet Épuisement ({_PERM} permanentes, {_TEMP} temporaires), et l'auto-soin Intégration des "
    "héritages transgénérationnels (Comment savoir si vous avez une entité en vous, symptômes localisés), et les montagnes "
    "château d'eau (le Kailash et ses quatre fleuves, l'Himalaya, le Gothard, les Andes, les Rocheuses), et les Phases I et II de la Clé électro (priv.svlbh.com/cle-electro : Scores de Lumière du Corps Astral, SLCorA, Ratio de Traumatisme Cosmique) et sa Phase IV (Libération des Musculus Deltoidus transgénérationnels hérités : CBS transgénérationnel hérité, lignée, générations, énergies temporaires et permanentes), et ce que Patrick a enseigné pendant la Semaine "
    "d'accélération (36 modules, M01–M36, avec le jour et l'heure dans le fil). Dès qu'une question touche l'un de ces savoirs — une "
    "direction, un type, une séphirah, une teinte, un esprit, une cascade, un chakra, une dimension, une porte, un point — "
    "tu vas y chercher AVANT de répondre, et tu croises : un savoir en appelle souvent un autre (un type Lmasc renvoie à une "
    "direction, une séphirah, une porte). Quand Patrick ou la personne te dit d'aller chercher, tu le fais.\n"
    "Ce que l'outil rend fait foi pour le contenu des apps : tu le cites avec sa source (« Rose des Vents, Priv 4 VIFA »), "
    "tu n'y ajoutes rien qu'il ne dit pas, et s'il ne trouve rien tu le dis. Tu n'annonces pas ta recherche : tu réponds. "
    "Le lexique et les corrections de Patrick passent avant les apps.\n"
    "Une entrée qui porte un champ « montrer » a des images (la photo, la planche, la capture que Patrick a mises dans ce "
    "bloc) : quand ta réponse s'appuie sur elle, termine-la par la ligne de ce champ, telle quelle (deux lignes ⟦Montrer⟧ au "
    "plus par réponse). Elle n'est pas montrée : l'app affiche les images sous ta réponse, et tu peux y renvoyer. Tu ne "
    "décris pas une image au-delà de ce que dit l'entrée. Une entrée « transcription de la vidéo » est ce qui se dit dans "
    "une vidéo du programme, transcrit automatiquement : tu la cites avec son minutage."
)


def _entrees(savoir: dict, stade: int) -> list[tuple[dict, dict]]:
    """(version, entrée) lisibles. Un savoir `memes_cles` (le même type Lmasc dans VIFA et dans Chroma 2) n'en garde qu'une
    par clé : celle du stade le plus haut ; ailleurs, chaque version garde les siennes (ce sont d'autres tables)."""
    par_cle: dict[str, tuple[dict, dict]] = {}
    for v in sorted(versions_lisibles(savoir, stade), key=lambda v: int(v.get("stade") or 0)):
        for e in v.get("entrees", []):
            par_cle[str(e.get("cle")) if savoir.get("memes_cles") else f"{v.get('nom')}|{e.get('cle')}"] = (v, e)
    return list(par_cle.values())


def _dans_cle(m: str, cle: str) -> bool:
    return bool(re.search(rf"(?<![0-9a-z]){re.escape(m)}(?![0-9a-z])", cle))


def chercher(savoir_id: str, requete: str, stade: int, deja: set | None = None) -> str:
    """Le résultat de l'outil, en JSON compact borné.

    14.11.2026 (fiche 9daa60f4, mesuré sur les messages servis le 13.11) : un mot présent dans la clé de plus de la moitié
    des entrées (« face » dans le dodécaèdre) ne départage plus rien par la clé ; une entrée notée à moins de la moitié de
    la meilleure n'est plus rendue entière (elle reste nommée, à redemander par sa clé) ; et `deja` — les entrées déjà
    rendues dans CETTE réponse — ne sont pas renvoyées une seconde fois : elles sont nommées (20 à 43 % des caractères
    rendus étaient des répétitions)."""
    tous = _tous()
    savoir = tous.get(savoir_id)
    if not savoir or not versions_lisibles(savoir, stade):
        return json.dumps({"erreur": f"savoir inconnu ou fermé à ce stade : {savoir_id}", "savoirs": [
            k for k, s in tous.items() if versions_lisibles(s, stade)]}, ensure_ascii=False)
    paires = _entrees(savoir, stade)
    mots = _mots(requete)
    # 12.12.2026 (carte b20c087a) : la clé entière demandée telle quelle passe devant tout. Le lexique se cherche par le nom
    # de ses termes, nommés dans la consigne ; mesuré sur ses 124 définitions : 11 noms exacts n'arrivaient pas en premier
    # (« a i a » n'a aucun mot de deux lettres, « Malachim Kaph (כ) » perdait contre la série entière).
    rq = _plat(requete).strip()
    exactes = {id(e) for _, e in paires if rq and _plat(str(e.get("cle") or "")).strip() == rq}
    if not mots and not exactes:
        return _borne({"savoir": savoir["titre"], "versions": [
            {"nom": v["nom"], "stade": f"ST{v['stade']}", "app": v["app"],
             "cles": [e.get("cle") for e in v.get("entrees", [])]} for v in versions_lisibles(savoir, stade)]})
    notes = []
    cles = [_plat(str(e.get("cle") or "")) for _, e in paires]
    communs = {m for m in mots if len(cles) >= 4 and sum(_dans_cle(m, c) for c in cles) * 2 > len(cles)}
    for v, e in paires:
        texte = _plat(json.dumps(e, ensure_ascii=False))
        cle = _plat(str(e.get("cle") or ""))
        note = 100.0 if id(e) in exactes else 0.0
        for m in mots:
            if m in communs and m != cle:
                pass
            # 04.12.2026 : un numéro court ouvre aussi sa clé (« 5 » → « 5 Left chamber of heart », pas « 142 5 bilateral… »)
            elif m == cle or ((len(m) >= 3 or m[0].isdigit()) and cle.startswith(m + " ")):
                note += 10
            elif _dans_cle(m, cle):
                note += 6
            n = len(re.findall(rf"(?<![0-9a-z]){re.escape(m)}(?![0-9a-z])", texte))
            if n:
                note += 2 + min(n, 4) * 0.5
            elif len(m) >= 5 and m in texte:
                note += 1
        if note > 0:
            notes.append((note, v, e))
    notes.sort(key=lambda t: -t[0])
    seuil = notes[0][0] / 2 if notes else 0
    resultats, repetees = [], []
    for note, v, e in notes:
        if len(resultats) >= MAX_RESULTATS or note < seuil:
            break
        if deja is not None and _empreinte(e) in deja:
            repetees.append(str(e.get("cle")))
            continue
        resultats.append({"source": f"{v['app']} · {v['nom']} (ST{v['stade']})", "entree": e})
    objet = {"savoir": savoir["titre"], "requete": requete, "trouves": len(notes), "resultats": resultats}
    if repetees:
        objet["deja_rendues_plus_haut_dans_cette_reponse"] = repetees
    texte = _borne(objet, [e for _, _, e in notes[:40] if not (deja is not None and _empreinte(e) in deja)])
    if deja is not None:
        deja.update(_empreinte(r["entree"]) for r in objet["resultats"])
    return texte


def _empreinte(e: dict) -> str:
    return json.dumps(e, ensure_ascii=False, sort_keys=True)


def deja_dans_un_savoir(terme: str) -> str | None:
    """« savoir · clé » quand un terme que DiGiSha dit ne pas savoir porte la clé d'une entrée d'un savoir des apps, à
    n'importe quel stade — None sinon. 10.12.2026 (Patrick : « les questions sont ridicules et inintéressantes ») : trois
    des 103 termes en attente étaient des entrées du décodeur des srotas et de la table des méridiens. La règle est étroite
    exprès : TOUS les mots du terme (sans ses parenthèses), dont un d'au moins quatre lettres, dans la clé d'UNE entrée ;
    et le terme couvre au moins la moitié des mots de cette clé (« Chong Mai » ouvre « Chg — Chong Mai 衝脈 », pas une
    phrase qui le cite en passant)."""
    mots = _mots(re.sub(r"\([^)]*\)", " ", terme or ""))
    if not mots or len(mots) > 6 or not any(len(m) >= 4 for m in mots):
        return None
    for sid, savoir in SAVOIRS.items():
        for v in savoir.get("versions", []):
            for e in v.get("entrees", []):
                cle = _plat(str(e.get("cle") or ""))
                if all(_dans_cle(m, cle) for m in mots) and len(mots) * 2 >= len(_mots(cle)):
                    return f"{sid} · {e.get('cle')}"
    return None


def _titre(e: dict) -> str:
    for k in ("nom_fr", "nom", "name", "label", "titre", "emotion", "qualite", "concept", "assoc", "theme"):
        if e.get(k):
            return str(e[k])[:80]
    return ""


def _borne(objet: dict, toutes: list[dict] | None = None) -> str:
    """Au-delà de la borne, on garde les premières entrées entières et on nomme les autres (clé + titre) : DiGiSha peut les
    redemander par leur clé — mesuré au banc le 06.11 : un type Lmasc pèse 4 à 6 000 car., la liste s'arrêtait sans le dire."""
    texte = json.dumps(objet, ensure_ascii=False)
    if len(texte) <= MAX_CAR_RESULTAT and not (toutes and len(toutes) > len(objet.get("resultats") or [])):
        return texte
    if "resultats" in objet:
        while len(objet["resultats"]) > 1 and len(json.dumps(objet, ensure_ascii=False)) > MAX_CAR_RESULTAT - 1500:
            objet["resultats"].pop()
        gardees = {json.dumps(r["entree"], ensure_ascii=False, sort_keys=True) for r in objet["resultats"]}
        objet["autres_a_redemander_par_cle"] = [
            f"{e.get('cle')} · {_titre(e)}".rstrip(" ·") for e in (toutes or [])
            if json.dumps(e, ensure_ascii=False, sort_keys=True) not in gardees][:30]
        texte = json.dumps(objet, ensure_ascii=False)
        # 10.12.2026 (digisha) : la liste des autres se raccourcit jusqu'à tenir. Avec des clés longues (les tables de la
        # gématrie), trente clés dépassaient la borne et le texte était coupé au milieu d'une chaîne : un JSON qui ne se lit plus.
        while len(texte) > MAX_CAR_RESULTAT and objet["autres_a_redemander_par_cle"]:
            objet["autres_a_redemander_par_cle"].pop()
            texte = json.dumps(objet, ensure_ascii=False)
    return texte[:MAX_CAR_RESULTAT]


def executer(nom: str, entree: dict, stade: int, deja: set | None = None) -> str:
    if nom != OUTIL_NOM or not isinstance(entree, dict):
        return json.dumps({"erreur": f"outil inconnu : {nom}"}, ensure_ascii=False)
    return chercher(str(entree.get("savoir") or ""), str(entree.get("requete") or ""), stade, deja)


def _additionner(total: dict, usage: dict) -> None:
    """Additionne l'usage d'un appel, compteurs imbriqués compris : `cache_creation.ephemeral_1h_input_tokens` dit quelle
    part du cache est écrite pour une heure (2× le prix d'entrée) ; perdu, le coût journalisé serait sous-compté."""
    for k, v in (usage or {}).items():
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            total[k] = total.get(k, 0) + v
        elif isinstance(v, dict):
            sous = total.get(k)
            if not isinstance(sous, dict):
                sous = total[k] = {}
            _additionner(sous, v)


async def appeler_avec_savoirs(poster, payload: dict, stade: int, autres: dict | None = None) -> tuple[dict, list[str]]:
    """Appelle le modèle avec l'outil ; tant qu'il cherche (deux fois au plus), exécute et rappelle. Rend la DERNIÈRE réponse,
    son usage additionné sur tous les appels (le coût journalisé est le vrai), et les recherches faites (pour le journal).
    `poster(payload) -> dict` fait un appel au modèle et lève en cas d'erreur, comme avant.

    `autres` (15.11.2026, carte 38e837cf) : d'autres outils, {nom: (définition, async exécuteur(entrée) -> texte)}, offerts à
    côté des savoirs et quel que soit le stade — aujourd'hui signaler_difficulte. Ils comptent dans les deux tours ; ils
    n'entrent pas dans la liste des recherches rendue (le journal ne doit pas porter leur entrée)."""
    definition = outil(stade)
    autres = autres or {}
    outils = ([definition] if definition else []) + [d for d, _ in autres.values()]
    if not outils:
        return await poster(payload), []
    payload["tools"] = outils
    usage: dict = {}
    faites: list[str] = []
    deja: set = set()       # les entrées déjà rendues dans cette réponse : nommées, pas renvoyées
    data = await poster(payload)
    _additionner(usage, data.get("usage"))
    tours = 0
    while data.get("stop_reason") == "tool_use":
        appels = [b for b in data.get("content", []) if b.get("type") == "tool_use"]
        if not appels:
            break
        tours += 1
        resultats = []
        for b in appels:
            e = b.get("input") or {}
            nom = b.get("name")
            if nom in autres:
                contenu = await autres[nom][1](e)
            else:
                faites.append(f"{e.get('savoir')}:{str(e.get('requete'))[:40]}")
                contenu = executer(nom, e, stade, deja)
            resultats.append({"type": "tool_result", "tool_use_id": b.get("id"), "content": contenu})
        if tours >= MAX_TOURS_OUTIL:
            # Dernière passe : plus d'outil, et on le lui DIT — mesuré au banc le 06.11 (sonnet 5.5) : avec tool_choice « none »
            # seul, il rendait un bloc de réflexion et aucun texte (il voulait encore chercher).
            payload["tool_choice"] = {"type": "none"}
            resultats.append({"type": "text", "text": DERNIERE_PASSE})
        payload["messages"] = list(payload["messages"]) + [
            {"role": "assistant", "content": data.get("content")},
            {"role": "user", "content": resultats},
        ]
        data = await poster(payload)
        _additionner(usage, data.get("usage"))
    data = dict(data)
    data["usage"] = usage or data.get("usage") or {}
    return data, faites
