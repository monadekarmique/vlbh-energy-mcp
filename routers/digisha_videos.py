"""Les vidéos de la Vidéothèque, que DiGiSha cherche et montre sous sa réponse (fable, 13.12.2026).

Patrick, 13.12.2026 : « je souhaite donner à DigiSha un accès à toutes ces vidéos et celles qui ne sont pas de moi sont en
accès libre - ce qui compte c'est de fournir la vibration qui est en excès ou qui manque à l'apprenante. […] la sélection de
ces extraits est ce qui fait la valeur du travail. Je veux que 5 viédos au maximum soient disponible », puis « 2. des extraits
minutés et puis les vidéos entières », « 3 A et B ».

A — pendant la réponse : l'outil `chercher_video` rend au plus 5 vidéos (d'abord celles déjà choisies pour un savoir proche,
    table digisha_savoir_video, puis la recherche dans les résumés et les transcriptions de video_index), avec leurs passages
    minutés. DiGiSha en désigne au plus 5 par une ligne ⟦Vidéo : <code> | <début>-<fin> | excès|manque | <libellé>⟧, retirée
    du texte ; le serveur la rend en pièce « video » (lien temporaire de l'espace privé « videotheque »).
B — ses choix sont gardés : la pièce rejoint la page du jour (comme les illustrations) ; l'extracteur de savoirs les relie
    ensuite au savoir de cette page (digisha_savoir_video), et la recherche A les rend en premier la fois suivante.
"""
import re
import unicodedata
import urllib.parse

MAX_VIDEOS = 5
VIDEO_STADE = 1                 # comme les savoirs : dès ST1 (Patrick : « l'apprenante »)
OUTIL_NOM = "chercher_video"
SEAU = "videotheque"
DUREE_LIEN = 7 * 24 * 3600      # un lien temporaire vit 7 jours ; la page garde le chemin pour en refaire un
_MAX_RESUME = 600
_MAX_PASSAGES = 3

VIDEO_CADRE = (
    "## Montrer des vidéos de la Vidéothèque\n"
    "Patrick a réuni des vidéos (les siennes et des extraits choisis chez d'autres) pour donner à l'apprenante la vibration "
    "qui est EN EXCÈS ou qui lui MANQUE. Quand une vidéo peut la lui faire ressentir mieux qu'une explication, cherche-la "
    "avec l'outil chercher_video (le thème, l'émotion, la vibration, l'organe, la couleur…), puis termine ta réponse par une "
    "ligne par vidéo retenue, cinq au plus, telle quelle :\n"
    "⟦Vidéo : <code> | <début>-<fin> | excès ou manque | <libellé court>⟧\n"
    "Le code est celui que la recherche rend, jamais un autre. Début et fin en minutes:secondes (« 1:20-2:05 ») pour un "
    "extrait, à prendre dans les passages rendus ; laisse-les vides (« | | ») pour la vidéo entière. La ligne n'est pas "
    "montrée : l'app affiche la vidéo sous ta réponse, et tu peux y renvoyer (« regarde la vidéo sous ma réponse »). Tu ne "
    "décris d'une vidéo que ce que la recherche en dit. Aucune vidéo ne convient : pas de ligne.\n\n"
)

OUTIL = {
    "name": OUTIL_NOM,
    "description": (
        "Cherche dans la Vidéothèque de Patrick (vidéos résumées et transcrites, avec leurs passages minutés). Donne ce que "
        "tu cherches en quelques mots : une vibration, une émotion, un thème, un organe, une couleur, une personne. Rend au "
        "plus 5 vidéos : code, titre, durée, langue, résumé, et les passages où les mots apparaissent ([m:ss-m:ss])."),
    "input_schema": {
        "type": "object",
        "properties": {"requete": {"type": "string", "description": "quelques mots, en français"}},
        "required": ["requete"],
    },
}

_VIDES = {"le", "la", "les", "de", "des", "du", "un", "une", "et", "ou", "en", "dans", "sur", "pour", "par", "avec", "que",
          "qui", "est", "au", "aux", "ce", "cette", "ces", "son", "sa", "ses", "mon", "ma", "mes", "video", "videos"}


def _plat(t: str) -> str:
    t = unicodedata.normalize("NFD", t or "")
    return "".join(c for c in t if unicodedata.category(c) != "Mn").lower()


def mots(requete: str) -> list[str]:
    vus, sortie = set(), []
    for m in re.findall(r"[a-z0-9]+", _plat(requete)):
        if len(m) >= 3 and m not in _VIDES and m not in vus:
            vus.add(m)
            sortie.append(m)
    return sortie[:8]


def mots_requete(requete: str) -> list[str]:
    """Les mots tels qu'écrits (minuscules, ACCENTS GARDÉS) pour la recherche en base : la configuration « french » de
    Postgres ne retire pas les accents — mesuré le 13.12.2026, « energie | ancetres » ne trouve rien là où « énergie |
    ancêtres » trouve la vidéo (premier essai de Patrick, 15h23 : trois recherches, aucune vidéo)."""
    vus, sortie = set(), []
    for m in re.findall(r"[^\W_]+", (requete or "").lower()):
        if len(m) >= 3 and _plat(m) not in _VIDES and m not in vus:
            vus.add(m)
            sortie.append(m)
    return sortie[:8]


def mmss(s) -> str:
    s = int(float(s or 0))
    return f"{s // 60}:{s % 60:02d}"


def secondes(t: str) -> float | None:
    """« 1:20 » → 80 ; « 80 » → 80 ; « 1:02:03 » → 3723 ; illisible → None."""
    t = (t or "").strip()
    if not re.fullmatch(r"\d{1,3}(:\d{1,2}){0,2}(\.\d+)?", t):
        return None
    total = 0.0
    for p in t.split(":"):
        total = total * 60 + float(p)
    return total


def score(v: dict, ms: list[str]) -> int:
    """Le nombre de mots (racines de 5 lettres, sans accents) présents dans le titre, le résumé et la transcription minutée."""
    t = _plat((v.get("titre") or "") + " " + (v.get("resume") or "") + " "
              + " ".join(s.get("t", "") for s in (v.get("segments") or []) if isinstance(s, dict)))
    return sum(t.count(m[:5]) for m in ms)


def passages(segments, ms: list[str]) -> list[dict]:
    """Les segments où un mot apparaît (racine de 5 lettres au plus, sans accents), trois au plus."""
    racines = [m[:5] for m in ms]
    sortie = []
    for s in segments or []:
        if not isinstance(s, dict):
            continue
        texte = _plat(s.get("t"))
        if any(r in texte for r in racines):
            sortie.append(s)
            if len(sortie) >= _MAX_PASSAGES:
                break
    return sortie


def code(video_id: str) -> str:
    return str(video_id).replace("-", "")[:8]


class Recherche:
    """Les vidéos rendues pendant UNE réponse : seules elles peuvent être désignées (un code inventé est ignoré)."""

    def __init__(self, lire):
        self.lire = lire              # async (chemin REST) -> json | None, clé de service
        self.candidates: dict[str, dict] = {}
        self.requetes: list[str] = []

    async def _gardees(self, ms: list[str]) -> list[dict]:
        """`ms` : mots_requete (accents gardés)."""
        """B : les vidéos déjà choisies pour les savoirs proches de la requête (au plus 5)."""
        if not ms:
            return []
        q = urllib.parse.quote(" | ".join(ms))
        r = await self.lire("digisha_savoir?select=id,digisha_savoir_video!inner(video_id,debut_s,fin_s,vibration,libelle,rang)"
                            f"&tsv=fts(french).{q}&limit=10")
        sortie, vus = [], set()
        for s in r if isinstance(r, list) else []:
            for v in sorted(s.get("digisha_savoir_video") or [], key=lambda x: x.get("rang") or 9):
                if v.get("video_id") and v["video_id"] not in vus:
                    vus.add(v["video_id"])
                    sortie.append(v)
        return sortie[:MAX_VIDEOS]

    async def _videos(self, ids=None, ms=None) -> list[dict]:
        champs = "select=video_id,titre,nom_origine,resume,duree_s,langue_detectee,segments,chemin_video&chemin_video=not.is.null"
        if ids:
            r = await self.lire(f"video_index?{champs}&video_id=in.({','.join(ids)})")
        else:
            q = urllib.parse.quote(" | ".join(ms or []))
            r = await self.lire(f"video_index?{champs}&recherche=fts(french).{q}&limit=40")
        return r if isinstance(r, list) else []

    async def chercher(self, requete: str) -> str:
        ms = mots(requete)
        self.requetes.append(str(requete)[:60])
        if not ms:
            return "Requête vide : donne quelques mots (une vibration, une émotion, un thème)."
        mr = mots_requete(requete)
        gardees = await self._gardees(mr)
        par_id = {v["video_id"]: v for v in await self._videos(ids=[g["video_id"] for g in gardees])} if gardees else {}
        trouvees = await self._videos(ms=mr)

        liste: list[tuple[dict, dict | None]] = [(par_id[g["video_id"]], g) for g in gardees if g["video_id"] in par_id]
        deja = {v["video_id"] for v, _ in liste}
        for v in sorted(trouvees, key=lambda v: score(v, ms), reverse=True):
            if len(liste) >= MAX_VIDEOS:
                break
            if v["video_id"] not in deja:
                deja.add(v["video_id"])
                liste.append((v, None))
        if not liste:
            return f"Aucune vidéo pour « {requete} »."
        lignes = []
        for v, g in liste:
            c = code(v["video_id"])
            self.candidates[c] = v
            titre = v.get("titre") or v.get("nom_origine") or "vidéo"
            entete = f"[{c}] {titre} · {mmss(v.get('duree_s'))} · {v.get('langue_detectee') or '?'}"
            if g:
                ext = f" {mmss(g['debut_s'])}-{mmss(g['fin_s'])}" if g.get("debut_s") is not None and g.get("fin_s") else ""
                entete += f" · DÉJÀ CHOISIE pour un savoir proche ({g.get('vibration') or '—'}{ext} : {g.get('libelle') or ''})"
            resume = (v.get("resume") or "").strip()[:_MAX_RESUME]
            ps = passages(v.get("segments"), ms)
            corps = "\n".join(f"  [{mmss(p.get('d'))}-{mmss(p.get('f'))}] « {str(p.get('t'))[:220]} »" for p in ps)
            lignes.append(entete + "\n  " + resume + ("\n" + corps if corps else ""))
        return "\n\n".join(lignes)


_VIDEO = re.compile(r"\n?[ \t]*⟦\s*Vid[ée]o\s*:\s*(?P<code>[0-9a-fA-F]{8})\s*(?:\|(?P<temps>[^|⟧\n]*))?"
                    r"(?:\|(?P<vib>[^|⟧\n]*))?(?:\|(?P<lib>[^⟧\n]*))?⟧[ \t]*")


def extraire(texte: str) -> tuple[str, list[dict]]:
    """(le texte sans les lignes ⟦Vidéo : …⟧, [choix]) — cinq au plus, sans doublon de code."""
    choix, vus = [], set()
    for m in _VIDEO.finditer(texte or ""):
        c = m.group("code").lower()
        if c in vus or len(choix) >= MAX_VIDEOS:
            continue
        vus.add(c)
        debut = fin = None
        t = (m.group("temps") or "").strip()
        if "-" in t:
            a, b = t.split("-", 1)
            debut, fin = secondes(a), secondes(b)
            if debut is None or fin is None or fin <= debut:
                debut = fin = None
        vib = _plat(m.group("vib") or "").strip()
        choix.append({"code": c, "debut_s": debut, "fin_s": fin,
                      "vibration": "exces" if vib.startswith("exc") else "manque" if vib.startswith("manq") else None,
                      "libelle": (m.group("lib") or "").strip()[:120] or None})
    return _VIDEO.sub("", texte or "").rstrip(), choix


def marques(pieces) -> str:
    """Les lignes-marques du tour déposé : « [vidéo : libellé] » — l'app y rattache la vidéo à la relecture."""
    return "\n".join(f"[vidéo : {p['titre']}]" for p in pieces or [])


async def pieces(choix, recherche: Recherche, signer, heure: str) -> list[dict]:
    """Les choix résolus parmi les vidéos rendues par la recherche, en pièces « video » avec lien temporaire.
    `signer(seau, chemin, secondes) -> url | None`."""
    sortie = []
    for ch in choix or []:
        v = recherche.candidates.get(ch["code"])
        if not v or not v.get("chemin_video"):
            continue
        url = await signer(SEAU, v["chemin_video"], DUREE_LIEN)
        if not url:
            continue
        if ch.get("debut_s") is not None and v.get("duree_s") and ch["debut_s"] >= float(v["duree_s"]):
            ch = dict(ch, debut_s=None, fin_s=None)
        sortie.append({"heure": heure, "genre": "video", "seau": SEAU, "chemin": v["chemin_video"], "media_type": "video/mp4",
                       "titre": ch.get("libelle") or v.get("titre") or v.get("nom_origine") or "Vidéo", "url": url,
                       "video_id": v["video_id"], "debut_s": ch.get("debut_s"), "fin_s": ch.get("fin_s"),
                       "vibration": ch.get("vibration")})
    return sortie


# ── Les vidéos que Patrick a choisies pour un savoir fait de bulles (16.12.2026, carte c9242775 ; pose 2026-12-16a) ──────
# Patrick, 16.12 (fenêtre digisha) : « comment est ce que j'ajoute une vidéo dans DiGiSha depuis la vidéothpèque ? », puis
# « oui tu prépares la spec pour les voix qui devront implémenter cela » et « oui tu commnces ». Quand DiGiSha cite un tel
# savoir (⟦Montrer : <titre>⟧), ses vidéos partent sous la réponse, à l'extrait choisi, dans la forme des pièces ci-dessus.
# Elles passent AVANT celles que DiGiSha choisit seule (« la sélection de ces extraits est ce qui fait la valeur du
# travail », 13.12) ; le tout reste à 5 vidéos par réponse.
async def pieces_choisies(choix, recherche: Recherche, signer, heure: str) -> list[dict]:
    """`choix` : [{video_id, debut_s, fin_s, vibration, libelle}] (un savoir) → pièces « video », cinq au plus ; une vidéo
    absente de la Vidéothèque ou pas déposée est sautée. Les lignes lues rejoignent les candidates de la réponse."""
    choix = [c for c in choix or [] if isinstance(c, dict) and c.get("video_id")][:MAX_VIDEOS]
    if not choix:
        return []
    ids = list(dict.fromkeys(str(c["video_id"]) for c in choix))
    for v in await recherche._videos(ids=ids):
        recherche.candidates[code(v["video_id"])] = v
    return await pieces([dict(c, code=code(c["video_id"])) for c in choix], recherche, signer, heure)


# ── Une vidéo jointe par la personne à son message (16.12.2026, carte e812f1cb) ─────────────────────────────────────────
# Patrick, 16.12 vers 11:10 (fenêtre de mother bee chroma apps apple) : « J'aimerais moi aussi ajouter des vidéos dans
# DiGiSha depuis la viédothèque - possible ? » ; à 14:08 : « Chaque personne de DiGiSha » (dès ST3).
STADE_JOINTE = 3
MAX_CAR_JOINTE = 12_000          # ce que DiGiSha lit d'une vidéo jointe, au plus (titre, résumé, passages minutés)


def segments_de_l_extrait(segments, debut: float | None, fin: float | None) -> list[dict]:
    """Les segments minutés qui touchent l'extrait [debut, fin] (tous sans extrait)."""
    sortie = []
    for s in segments or []:
        if not isinstance(s, dict) or not str(s.get("t") or "").strip():
            continue
        d, f = s.get("d"), s.get("f")
        if debut is not None and fin is not None and isinstance(d, (int, float)) and isinstance(f, (int, float)):
            if f <= debut or d >= fin:
                continue
        sortie.append(s)
    return sortie


def texte_jointe(v: dict, debut: float | None, fin: float | None) -> str:
    """Ce que DiGiSha lit d'une vidéo jointe : son titre, sa durée, sa langue, l'extrait, le résumé, et ce qui s'y dit,
    minuté (seulement dans l'extrait quand il y en a un), borné à MAX_CAR_JOINTE."""
    titre = v.get("titre") or v.get("nom_origine") or "vidéo"
    extrait = f"extrait {mmss(debut)}–{mmss(fin)}" if debut is not None else "la vidéo entière"
    tete = (f"[Vidéo jointe à ce message, de la Vidéothèque : « {titre} » · {mmss(v.get('duree_s'))} · "
            f"{v.get('langue_detectee') or '?'} · {extrait}. La personne la voit dans sa bulle ; tu n'en dis que ce qui "
            f"est écrit ici.]")
    lignes = [tete]
    if (v.get("resume") or "").strip():
        lignes.append("Résumé : " + v["resume"].strip())
    segs = segments_de_l_extrait(v.get("segments"), debut, fin)
    if segs:
        lignes.append("Ce qui s'y dit" + (" dans l'extrait" if debut is not None else "") + " :")
        for s in segs:
            lignes.append(f"[{mmss(s.get('d'))}-{mmss(s.get('f'))}] « {str(s.get('t')).strip()} »")
    elif not (v.get("resume") or "").strip():
        lignes.append("(ni résumé ni transcription pour cette vidéo)")
    texte = "\n".join(lignes)
    return texte if len(texte) <= MAX_CAR_JOINTE else texte[:MAX_CAR_JOINTE] + "\n(… la suite de la transcription n'est pas lue ici)"


def avec_jointe(contenu, texte: str):
    """Le contenu du dernier tour (texte ou blocs) suivi du texte de la vidéo jointe."""
    if isinstance(contenu, list):
        return list(contenu) + [{"type": "text", "text": texte}]
    return (str(contenu or "").rstrip() + "\n\n" + texte).lstrip()


def fusion(d_abord: list[dict], ensuite: list[dict]) -> list[dict]:
    """Les vidéos d'un savoir (deux extraits d'une même vidéo restent deux), puis celles que DiGiSha a choisies seule et
    qui n'y sont pas déjà ; cinq au plus."""
    sortie, vus = [], set()
    for p in d_abord or []:
        cle = (p.get("video_id"), p.get("debut_s"), p.get("fin_s"))
        if cle not in vus and len(sortie) < MAX_VIDEOS:
            vus.add(cle)
            sortie.append(p)
    deja = {p.get("video_id") for p in sortie}
    for p in ensuite or []:
        if p.get("video_id") not in deja and len(sortie) < MAX_VIDEOS:
            deja.add(p.get("video_id"))
            sortie.append(p)
    return sortie
