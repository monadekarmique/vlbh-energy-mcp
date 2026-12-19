"""Les schémas synoptiques d'un savoir de DiGiSha (digisha, 19.12.2026).

Patrick, 19.12.2026 (fenêtre digisha) : « j'aimerais des schémas synoptiques qui accompagnent le savoir de médecine
traditionnelle chinoise que je viens de sauvegarder - comment peux-tu m'organiser ce savoir et produire ces schémas
synoptiques ? », puis, à « où vivent-ils, et sur demande ou pour chaque SAVOIR ? » : « produire et ajouter à chaque savoir ».

Quand Patrick enregistre un savoir (POST /digisha/suite/enregistrer), le serveur lit son titre, son résumé validé et ses
bulles, et dessine :
  1. le schéma « points et méridiens » s'il y trouve des points d'acupression (codes OMS, ou leurs équivalents français
     VG, VC, VB, IG, GI, RP, MC, TR) ou des méridiens nommés (Foie, Intestin Grêle, Du Mai…) : chaque méridien avec ses
     points et, mot pour mot, ses lignes de la table des méridiens de Priv 4 VIFA (data/savoirs_apps.json, meridiens_vifa) ;
  2. le schéma « chaînes » s'il y trouve des chaînes écrites avec des flèches (A → B → C, deux flèches au moins).
Les images rejoignent les photos du savoir : la ligne ⟦Montrer : <titre>⟧ les affiche sous la réponse de DiGiSha quand
elle le cite, comme les autres photos (pose 2026-12-15b).

Rien n'est deviné : un point vient du texte du savoir, une ligne de méridien vient de la table. ST1 à ST6 sont des stades
SVLBH, sauf suivis du nom du point (ST3 Juliao). Un savoir sans point, sans méridien et sans chaîne n'a pas de schéma.
Les caractères chinois ne sont pas dessinés (la police Inter, embarquée sous data/polices, n'en a pas).
"""
import io
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from routers import digisha_savoirs

LEGENDE_MERIDIENS = "Schéma synoptique — points et méridiens"
LEGENDE_CHAINES = "Schéma synoptique — chaînes"
_POLICES = Path(__file__).resolve().parent.parent / "data" / "polices"

# Les codes OMS des méridiens → l'identifiant de la table VIFA, et le dernier point de chacun (OMS 2008).
OMS = {"LU": ("LU", 11), "LI": ("LI", 20), "ST": ("ST", 45), "SP": ("SP", 21), "HT": ("HT", 9), "SI": ("SI", 19),
       "BL": ("BL", 67), "KI": ("KI", 27), "PC": ("PC", 9), "TE": ("TE", 23), "GB": ("GB", 44), "LR": ("LR", 14),
       "GV": ("Du", 29), "CV": ("Ren", 24)}
# Les autres écritures d'un code → le code OMS (Patrick, 19.12 07h35 : « utilise la nomenclature de l'OMS »).
# « Du » et « Ren » n'en sont pas : « Du 12 au 15 décembre » n'est pas GV12.
ALIAS = {"VG": "GV", "VC": "CV", "VB": "GB", "IG": "SI", "GI": "LI",
         "RP": "SP", "MC": "PC", "TR": "TE", "SJ": "TE", "TW": "TE", "LIV": "LR", "LV": "LR", "UB": "BL", "HE": "HT"}
_CODE = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(sorted(list(OMS) + list(ALIAS), key=len, reverse=True))
                   + r")[ -]?(\d{1,2})(?![0-9])")
# ST1 à ST6 sont d'abord les stades SVLBH : un point de l'Estomac seulement suivi de son nom.
_ESTOMAC_1_6 = {1: "chengqi", 2: "sibai", 3: "juliao", 4: "dicang", 5: "daying", 6: "jiache"}
# Un méridien nommé en toutes lettres → l'identifiant de la table VIFA. Rate et Cœur seulement avec la majuscule.
NOMMES = [
    ("PC", re.compile(r"\bPéricarde\b|\bMaître du C(?:œ|oe)ur\b", re.I)),
    ("HT", re.compile(r"(?<!Maître du )\bC(?:œ|oe)ur\b")),
    ("LU", re.compile(r"\bPoumons?\b", re.I)),
    ("LI", re.compile(r"\bGros[- ]Intestin\b", re.I)),
    ("ST", re.compile(r"\bEstomac\b", re.I)),
    ("SP", re.compile(r"\bRate\b")),
    ("KI", re.compile(r"\bReins?\b", re.I)),
    ("LR", re.compile(r"\bFoie\b", re.I)),
    ("GB", re.compile(r"\bVésicule[- ]Biliaire\b", re.I)),
    ("SI", re.compile(r"\bIntestin[- ]Grêle\b", re.I)),
    ("BL", re.compile(r"\bVessie\b", re.I)),
    ("TE", re.compile(r"\bTriple[- ]Réchauffeur\b|\bSan[- ]Jiao\b", re.I)),
    ("Ren", re.compile(r"\bRen[- ]Mai\b|\bVaisseau Conception\b", re.I)),
    ("Du", re.compile(r"\bDu[- ]Mai\b|\bVaisseau Gouverneur\b", re.I)),
    ("Chg", re.compile(r"\bChong[- ]Mai\b", re.I)),
    ("Dai", re.compile(r"\bDai[- ]Mai\b", re.I)),
    ("YiW", re.compile(r"\bYin[- ]Wei(?:[- ]Mai)?\b", re.I)),
    ("YaW", re.compile(r"\bYang[- ]Wei(?:[- ]Mai)?\b", re.I)),
    ("YiQ", re.compile(r"\bYin[- ]Qiao(?:[- ]Mai)?\b", re.I)),
    ("YaQ", re.compile(r"\bYang[- ]Qiao(?:[- ]Mai)?\b", re.I)),
]
_MOTS_PAS_NOMS = {"Le", "La", "Les", "Point", "Il", "Elle", "Pour", "Et", "Sur", "Dans", "Au", "En", "Du", "De", "Des",
                  "Un", "Une", "Ce", "Cet", "Cette", "Avec", "Puis", "Ou", "Je", "Tu", "Chez", "Son", "Sa", "Ses"}
_NOM_APRES = re.compile(r"\s*\**\s*([A-Z][a-zāáǎàēéěèīíǐìōóǒòūúǔùüǖǘǚǜ]+(?: [A-Z][a-zāáǎàēéěèīíǐìōóǒòūúǔùüǖǘǚǜ]+)?)")
_NOM_AVANT = re.compile(r"([A-Z][a-zāáǎàēéěèīíǐìōóǒòūúǔùüǖǘǚǜ]+(?: [A-Z][a-zāáǎàēéěèīíǐìōóǒòūúǔùüǖǘǚǜ]+)?)\s*\(\s*$")
_FLECHE = re.compile(r"\s*(?:→|->|⟶|➜)\s*")
_HAN = re.compile(r"[\u2E80-\u9FFF\uF900-\uFAFF]+")

COULEURS = {"Bois": (63, 143, 79), "Feu": (196, 71, 58), "Feu min.": (214, 104, 60), "Terre": (183, 121, 31),
            "Métal": (107, 114, 128), "Eau": (43, 94, 167)}
VAISSEAU = (138, 109, 31)
CHAINE = (124, 58, 237)
ENCRE, GRIS, FOND, BLANC = (31, 36, 48), (107, 114, 128), (251, 250, 247), (255, 255, 255)
LARGEUR, MARGE = 1600, 48
# Les points de la table, dans l'ordre où l'app les montre : (champ du point, champ de son action, libellé).
POINTS_TABLE = [("yuanPoint", "yuanAction", "Yuan (source)"), ("tonifPoint", "tonifAction", "Tonification"),
                ("luoPoint", "luoAction", "Luo"), ("humiPoint", "humiAction", "Humidité"),
                ("moxaPoint", "moxaAction", "Moxa"), ("shuPoint", "shuAction", "Shu du dos")]


# ───────────────────────────── la table des méridiens ─────────────────────────────

def table_vifa() -> tuple[dict, str]:
    """({id: entrée}, source lisible) de la table des méridiens de Priv 4 VIFA ; ({}, "") sans le catalogue."""
    s = digisha_savoirs.SAVOIRS.get("meridiens_vifa") or {}
    for v in s.get("versions") or []:
        if v.get("entrees"):
            source = " · ".join(x for x in (v.get("app"), (v.get("source") or "").rsplit("/", 1)[-1],
                                             f"commit {v['commit']}" if v.get("commit") else "") if x)
            return {e["id"]: e for e in v["entrees"] if isinstance(e, dict) and e.get("id")}, source
    return {}, ""


def _noms_de_la_table(table: dict) -> dict:
    """{code OMS: nom} des points que la table écrit « CODE Nom » (« SI4 Wangu »)."""
    noms = {}
    for e in table.values():
        for champ, _, _ in POINTS_TABLE:
            m = re.match(r"^([A-Z]{2})(\d{1,2}) ([A-Z][a-z]+)", str(e.get(champ) or ""))
            if m:
                noms.setdefault(f"{m.group(1)}{int(m.group(2))}", m.group(3))
    return noms


# ───────────────────────────── ce que dit le texte ─────────────────────────────

def _texte(bulles, role: str | None = None) -> str:
    """Le texte des bulles, toutes ou d'un seul rôle (« user » : les mots de Patrick)."""
    return "\n".join(str((b.get("texte") if isinstance(b, dict) else b) or "") for b in (bulles or [])
                     if role is None or (isinstance(b, dict) and b.get("role") == role))


def _nom_valable(nom: str | None) -> str | None:
    if not nom:
        return None
    premier = nom.split()[0]
    return None if premier in _MOTS_PAS_NOMS else (premier if nom.split()[-1] in _MOTS_PAS_NOMS else nom)


def points(texte: str) -> list[dict]:
    """[{code, meridien, nom?}] dans l'ordre où le texte les écrit, une fois chacun ; le code toujours en OMS."""
    vus, sortie = set(), []
    for m in _CODE.finditer(texte or ""):
        brut, n = m.group(1), int(m.group(2))
        code = ALIAS.get(brut, brut)
        meridien, dernier = OMS[code]
        if not 1 <= n <= dernier:
            continue
        apres = texte[m.end():m.end() + 40]
        if code == "ST" and n <= 6 and _ESTOMAC_1_6[n] not in apres.lower():
            continue                                                    # un stade, pas un point
        cle = f"{code}{n}"
        nom = _nom_valable((_NOM_APRES.match(apres) or [None, None])[1])
        if not nom:
            avant = texte[max(0, m.start() - 40):m.start()]
            nom = _nom_valable((_NOM_AVANT.search(avant) or [None, None])[1])
        if cle in vus:
            continue
        vus.add(cle)
        if nom:                                                         # « Bai Hui » → Baihui, comme l'écrit l'OMS
            nom = nom.replace(" ", "")
            nom = nom[0] + nom[1:].lower()
        sortie.append({"code": cle, "meridien": meridien} | ({"nom": nom} if nom else {}))
    return sortie


def _propre(ligne: str) -> str:
    ligne = re.sub(r"\*\*|__|`", "", ligne)
    ligne = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", ligne)
    return re.sub(r"\s+", " ", ligne).strip()


def description(code: str, textes: list[str]) -> str | None:
    """Ce que le texte dit du point : la ligne qui le porte, après son code et son nom (« : … »). Le résumé d'abord."""
    lettres, n = re.match(r"([A-Z]+)(\d+)", code).groups()
    ecritures = [lettres] + [a for a, c in ALIAS.items() if c == lettres]
    motif = re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(ecritures) + rf")[ -]?0?{n}(?![0-9])")
    for texte in textes:
        for ligne in (texte or "").splitlines():
            m = motif.search(ligne)
            if not m:
                continue
            reste = _propre(ligne[m.end():])
            reste = re.sub(r"^\)?\s*[A-Z][a-zāáǎàēéěèīíǐìōóǒòūúǔùü]+(?: [A-Z][a-zāáǎàēéěèīíǐìōóǒòūúǔùü]+)?\s*", "", reste) \
                if not reste.startswith(":") else reste
            reste = re.sub(r"^[\s):·—–-]+", "", reste).strip()
            if len(reste) >= 12:
                return reste
    return None


def meridiens_nommes(texte: str) -> list[str]:
    """Les identifiants VIFA des méridiens nommés en toutes lettres, dans l'ordre du texte."""
    trouves = []
    for ident, motif in NOMMES:
        m = motif.search(texte or "")
        if m:
            trouves.append((m.start(), ident))
    return [i for _, i in sorted(trouves)]


def chaines(textes: list[str]) -> list[dict]:
    """[{maillons, titre?}] : les chaînes écrites avec deux flèches au moins, une fois chacune, le résumé d'abord ; quatre
    au plus. Ce qui précède « : » dans le premier maillon est le nom de la chaîne (« Schéma … : Mésenchyme → … »)."""
    vues, sortie = set(), []
    for texte in textes:
        for ligne in (texte or "").splitlines():
            ligne = _propre(ligne)
            maillons = [re.sub(r"[.;]$", "", x).strip() for x in _FLECHE.split(ligne)]
            maillons = [x for x in maillons if x]
            if len(maillons) < 3:
                continue
            titre = None
            if " : " in maillons[0] or maillons[0].endswith(":"):
                titre, maillons[0] = (x.strip() for x in maillons[0].rsplit(":", 1))
                if not maillons[0]:
                    maillons = maillons[1:]
            cle = "→".join(_HAN.sub("", x).lower() for x in maillons)
            if len(maillons) < 3 or cle in vues:
                continue
            vues.add(cle)
            sortie.append({"maillons": maillons[:8]} | ({"titre": titre} if titre else {}))
    return sortie[:4]


# ───────────────────────────── le dessin ─────────────────────────────

@lru_cache(maxsize=16)
def _police(taille: int, gras: bool = False):
    try:
        return ImageFont.truetype(str(_POLICES / ("Inter-Bold.ttf" if gras else "Inter-Regular.ttf")), taille)
    except OSError:                                                     # jamais bloquant : la police de Pillow
        return ImageFont.load_default(size=taille)


def _sans_han(t: str) -> str:
    return re.sub(r"\s{2,}", " ", _HAN.sub("", t or "")).strip()


def _lignes(texte: str, police, largeur: int, max_lignes: int | None = None) -> list[str]:
    lignes, cur = [], ""
    for mot in _sans_han(texte).split():
        essai = f"{cur} {mot}".strip()
        if not cur or police.getlength(essai) <= largeur:
            cur = essai
        else:
            lignes.append(cur)
            cur = mot
    if cur:
        lignes.append(cur)
    if max_lignes and len(lignes) > max_lignes:
        lignes = lignes[:max_lignes]
        while lignes[-1] and police.getlength(lignes[-1] + " …") > largeur:
            lignes[-1] = lignes[-1].rsplit(" ", 1)[0] if " " in lignes[-1] else lignes[-1][:-1]
        lignes[-1] += " …"
    return lignes


class _Toile:
    """Une toile haute qu'on remplit de haut en bas, puis qu'on coupe à ce qui a été dessiné."""

    def __init__(self, hauteur: int = 9000):
        self.img = Image.new("RGB", (LARGEUR, hauteur), FOND)
        self.d = ImageDraw.Draw(self.img)
        self.y = MARGE

    def texte(self, x, y, lignes, police, couleur=ENCRE, interligne=1.32) -> int:
        h = int(police.size * interligne)
        for i, l in enumerate(lignes):
            self.d.text((x, y + i * h), l, font=police, fill=couleur)
        return len(lignes) * h

    def tete(self, titre: str, sous_titre: str):
        self.y += self.texte(MARGE, self.y, [sous_titre], _police(22), GRIS) + 4
        self.y += self.texte(MARGE, self.y, _lignes(titre, _police(36, True), LARGEUR - 2 * MARGE, 3), _police(36, True))
        self.y += 18
        self.d.line((MARGE, self.y, LARGEUR - MARGE, self.y), fill=(229, 226, 218), width=2)
        self.y += 26

    def pied(self, lignes: list[str]):
        self.y += 10
        self.d.line((MARGE, self.y, LARGEUR - MARGE, self.y), fill=(229, 226, 218), width=2)
        self.y += 14
        for l in lignes:
            self.y += self.texte(MARGE, self.y, _lignes(l, _police(18), LARGEUR - 2 * MARGE), _police(18), GRIS)
        self.y += MARGE // 2

    def fleche(self, x0, x1, y, couleur=GRIS):
        self.d.line((x0, y, x1 - 10, y), fill=couleur, width=3)
        self.d.polygon([(x1, y), (x1 - 14, y - 8), (x1 - 14, y + 8)], fill=couleur)

    def png(self) -> bytes:
        tampon = io.BytesIO()
        self.img.crop((0, 0, LARGEUR, min(self.y, self.img.height))).save(tampon, "PNG", optimize=True)
        return tampon.getvalue()


def _ligne_couleurs(e: dict) -> tuple[int, int, int]:
    return COULEURS.get(e.get("element"), VAISSEAU)


def _carte(e: dict, pts: list[dict]) -> list[tuple[str, str]]:
    """Les lignes de la table pour ce méridien, mot pour mot ; les « — » ne s'écrivent pas."""
    def j(*v):
        return " · ".join(x for x in v if x and x != "—")
    lignes = [("Élément · yin-yang · horaire", j(e.get("element"), e.get("yinYang"), e.get("horaire"))),
              ("Émotion · esprit", j(e.get("emotion"), e.get("shenSpirit"))),
              ("Fragment transgénérationnel", f"« {e['fragmentNote']} »" if e.get("fragmentNote") else ""),
              ("Risque Gu", f"« {e['guRisk']} »" if e.get("guRisk") else ""),
              ("Pierre", e.get("pierreAssoc") or "")]
    codes = {p["code"] for p in pts}
    for champ, action, libelle in POINTS_TABLE:
        valeur = str(e.get(champ) or "")
        m = re.match(r"^([A-Z]{2})(\d{1,2})", valeur)
        if m and f"{m.group(1)}{int(m.group(2))}" in codes and e.get(action):
            lignes.append((f"{m.group(1)}{int(m.group(2))} dans la table", f"{libelle} — « {e[action]} »"))
    table = " · ".join(f"{libelle} {e[champ]}" for champ, _, libelle in POINTS_TABLE
                       if e.get(champ) and e[champ] != "—")
    lignes.append(("Points de la table", table))
    return [(l, v) for l, v in lignes if v]


def dessiner_meridiens(titre: str, groupes: list[tuple[dict, list[dict]]], source: str, quand: str) -> bytes:
    t = _Toile()
    t.tete(titre, "Schéma synoptique · points et méridiens")
    x_pts, l_pts, x_carte = MARGE, 400, MARGE + 400 + 70
    l_carte = LARGEUR - MARGE - x_carte
    l_lib = 300
    for e, pts in groupes:
        couleur = _ligne_couleurs(e)
        haut = t.y
        # les points du savoir
        y = haut + 18
        if pts:
            for p in pts:
                y += t.texte(x_pts + 18, y, [f"{p['code']} {p.get('nom') or ''}".strip()], _police(26, True), couleur)
                if p.get("description"):
                    y += t.texte(x_pts + 18, y, _lignes(p["description"], _police(20), l_pts - 36), _police(20), GRIS)
                y += 12
        else:
            y += t.texte(x_pts + 18, y, _lignes("nommé dans le savoir, sans point", _police(20), l_pts - 36), _police(20),
                         GRIS) + 12
        bas_pts = y + 6
        # la carte du méridien, mot pour mot
        y = haut + 18
        fr = _sans_han(e.get("fr") or "")
        entete = fr if (e.get("abbr") or "") in fr.split() else " — ".join(x for x in (e.get("abbr"), fr) if x)
        y += t.texte(x_carte + 22, y, [entete], _police(28, True), couleur)
        y += t.texte(x_carte + 22, y, [e.get("genre") or ""], _police(18), GRIS) + 8
        for libelle, valeur in _carte(e, pts):
            lv = _lignes(valeur, _police(20), l_carte - 44 - l_lib)
            t.texte(x_carte + 22, y, _lignes(libelle, _police(18), l_lib - 12), _police(18), GRIS)
            y += max(t.texte(x_carte + 22 + l_lib, y, lv, _police(20)), 26) + 6
        bas_carte = y + 12
        bas = max(bas_pts, bas_carte)
        t.d.rounded_rectangle((x_pts, haut, x_pts + l_pts, bas), radius=14, outline=couleur, width=3)
        t.d.rounded_rectangle((x_carte, haut, x_carte + l_carte, bas), radius=14, outline=couleur, width=3)
        t.fleche(x_pts + l_pts + 12, x_carte - 12, haut + 40, couleur)
        t.y = bas + 26
    t.pied([f"Les points : le texte du savoir, tel qu'il est enregistré (codes en nomenclature OMS). Les méridiens : la "
            f"table des méridiens de {source or 'Priv 4 VIFA'}, mot pour mot. Dessiné par le serveur de DiGiSha le {quand}."])
    return t.png()


def dessiner_chaines(titre: str, liste: list[dict], quand: str) -> bytes:
    t = _Toile()
    t.tete(titre, "Schéma synoptique · chaînes écrites dans le savoir")
    police, l_max, fl = _police(24, True), 300, 56
    for chaine in liste:
        maillons = chaine["maillons"]
        if chaine.get("titre"):
            t.y += t.texte(MARGE, t.y, _lignes(chaine["titre"], _police(22, True), LARGEUR - 2 * MARGE), _police(22, True),
                           GRIS) + 8
        x, y_ligne, h_ligne = MARGE, t.y, 0
        for i, m in enumerate(maillons):
            lignes = _lignes(m, police, l_max - 28, 4)
            l = int(max(police.getlength(x_) for x_ in lignes)) + 28
            h = len(lignes) * int(police.size * 1.32) + 24
            if x + l > LARGEUR - MARGE and x > MARGE:                   # à la ligne
                x, y_ligne, h_ligne = MARGE, y_ligne + h_ligne + 22, 0
            t.d.rounded_rectangle((x, y_ligne, x + l, y_ligne + h), radius=12, outline=CHAINE, width=3, fill=BLANC)
            t.texte(x + 14, y_ligne + 12, lignes, police)
            h_ligne = max(h_ligne, h)
            x += l
            if i < len(maillons) - 1:
                t.fleche(x + 8, x + fl - 8, y_ligne + 28, CHAINE)
                x += fl
        t.y = y_ligne + h_ligne + 34
    t.pied([f"Les chaînes : le texte du savoir, tel qu'il est enregistré, maillon par maillon. Dessiné par le serveur de "
            f"DiGiSha le {quand}."])
    return t.png()


# ───────────────────────────── l'entrée ─────────────────────────────

def schemas(titre: str, resume: str, bulles, quand: str | None = None) -> list[dict]:
    """→ [{octets, media_type, legende}] : le schéma points et méridiens, puis celui des chaînes ; [] s'il n'y a rien."""
    quand = quand or datetime.now().strftime("%d.%m.%Y")
    # Les points et les méridiens : le titre, le résumé que Patrick a validé et ses propres bulles. Les bulles de DiGiSha
    # citent souvent la table (« Shu du dos : BL27 ») : elles décrivent un point, elles n'en ajoutent pas.
    valide = "\n".join([titre or "", resume or "", _texte(bulles, "user")])
    table, source = table_vifa()
    noms_table = _noms_de_la_table(table)
    sortie = []
    pts = points(valide)
    for p in pts:
        if not p.get("nom") and noms_table.get(p["code"]):
            p["nom"] = noms_table[p["code"]]
        d = description(p["code"], [resume or "", _texte(bulles)])
        if d:
            p["description"] = d
    ordre = list(dict.fromkeys([p["meridien"] for p in pts] + meridiens_nommes(valide)))
    groupes = [(table[m], [p for p in pts if p["meridien"] == m]) for m in ordre if m in table]
    if groupes:
        sortie.append({"octets": dessiner_meridiens(titre, groupes, source, quand), "media_type": "image/png",
                       "legende": LEGENDE_MERIDIENS})
    liste = chaines([resume or "", _texte(bulles)])
    if liste:
        sortie.append({"octets": dessiner_chaines(titre, liste, quand), "media_type": "image/png",
                       "legende": LEGENDE_CHAINES})
    return sortie

