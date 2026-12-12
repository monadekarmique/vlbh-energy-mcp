"""Copie les images d'un programme Priv vers le seau de DiGiSha, pour qu'il les montre sous sa réponse.

12.12.2026, Patrick (fenêtre de bee srotas) : « il va falloir modifier DiGiSha pour que les médias y entrent aussi », puis
« oui tu pousses et tu fais comme tu proposes ». Les images du programme vivent dans le seau « programme-decouverte » ; une
app ne lit, dans « digisha-pieces », que le dossier lexique/ (règle digisha_pieces_lexique_lecture) et les dossiers de ses
séances. Elles sont donc copiées sous lexique/savoir-<savoir>/<bloc>/<fichier>, à l'identique, et le savoir les désigne
par ce chemin (scripts/extraire_savoirs_apps.mjs). Recopier ne change rien (x-upsert).

    python3 scripts/copier_images_savoir.py            # copie
    python3 scripts/copier_images_savoir.py --essai    # dit ce qui serait copié, sans rien écrire
"""
import json
import os
import re
import sys
import urllib.request

BASE = "https://qodnztqsawsofimbsfhb.supabase.co/storage/v1/object"
SOURCE_SEAU = "programme-decouverte"
CIBLE_SEAU = "digisha-pieces"

# Un programme : son dossier dans programme-decouverte, le dossier de son savoir sous lexique/, et les images écartées
# (chemin relatif → raison). Le même tableau est lu par l'extraction (data/images_savoirs.json).
PROGRAMMES = json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "images_savoirs.json"), encoding="utf-8"))


def cle_service() -> str:
    texte = open(os.path.expanduser("~/.claude/vlbh-credentials.md"), encoding="utf-8").read()
    m = re.search(r"eyJ[A-Za-z0-9_.-]+", texte)
    if not m:
        sys.exit("clé de la base introuvable dans ~/.claude/vlbh-credentials.md")
    return m.group(0)


def appel(methode: str, url: str, cle: str, corps: bytes | None = None, type_: str = "application/json") -> bytes:
    entetes = {"apikey": cle, "Authorization": f"Bearer {cle}", "Content-Type": type_}
    if methode == "POST" and "/object/list/" not in url:
        entetes["x-upsert"] = "true"
    return urllib.request.urlopen(urllib.request.Request(url, data=corps, method=methode, headers=entetes), timeout=120).read()


def images_du_dossier(cle: str, dossier: str) -> list[dict]:
    corps = json.dumps({"prefix": dossier, "limit": 1000}).encode()
    objets = json.loads(appel("POST", f"{BASE}/list/{SOURCE_SEAU}", cle, corps))
    return [o for o in objets if (o.get("metadata") or {}).get("mimetype", "").startswith("image/")]


def main() -> None:
    essai = "--essai" in sys.argv
    cle = cle_service()
    for savoir, p in PROGRAMMES.items():
        for sous in p["dossiers"]:
            for o in images_du_dossier(cle, f"{p['source']}/{sous}/"):
                relatif = f"{sous}/{o['name']}"
                if relatif in p.get("ecartees", {}):
                    print(f"écartée  {relatif} — {p['ecartees'][relatif]}")
                    continue
                mime = o["metadata"]["mimetype"]
                cible = f"lexique/{p['cible']}/{relatif}"
                if essai:
                    print(f"à copier {SOURCE_SEAU}/{p['source']}/{relatif} → {CIBLE_SEAU}/{cible}")
                    continue
                donnees = appel("GET", f"{BASE}/{SOURCE_SEAU}/{p['source']}/{relatif}", cle)
                appel("POST", f"{BASE}/{CIBLE_SEAU}/{cible}", cle, donnees, mime)
                print(f"copiée   {CIBLE_SEAU}/{cible} ({len(donnees)} octets)")


if __name__ == "__main__":
    main()
