"""Les séances réelles du décodeur des srotas, que DiGiSha apprend (digisha, 12.12.2026, carte 68375d8e ; pose 2026-12-12c).

Patrick, 02.12.2026 : « bee srotas a créé un décodeur des srotas dont le savoir doit être incorporé à DiGiSha de manière
empirique » ; à la question, « Table + séances ». La 1re moitié (02.12) a mis la table du décodeur dans le savoir « srotas » ;
la 2e (12.12, « oui - vas-y ») garde les séances de la page cockpit /srotas en base (srotas_seance) et les donne ici, SANS leur
autrice, par digisha_srotas_seances (clé de service). On en tire le savoir vivant « srotas_cas » : chaque séance écrite dans la
nomenclature posée le 02.12 (« 01 Prāna ⟵ 31 · 18 » : le srotas, puis les numéros qui le bloquent), et, par srotas, ce qui
revient ensemble — les numéros qui bloquent, les Gu posés, la solution validée, les autres srotas touchés dans la même séance.
Le stade est celui du décodeur (ST3). Sans séance en base, pas de savoir : rien ne change.
"""
import time
from collections import Counter

from routers.digisha_savoirs import SAVOIRS, VIVANTS

SROTAS_CAS_ID = "srotas_cas"
STADE = 3
_cache: dict = {"t": 0.0}


def _table_des_numeros() -> dict[int, dict]:
    """numéro → {cle: « 31 Immunity », srotas: « 04 Rasa »}, lu dans le savoir « srotas » (la table du décodeur)."""
    table: dict[int, dict] = {}
    for v in (SAVOIRS.get("srotas") or {}).get("versions", []):
        for e in v.get("entrees", []):
            if e.get("genre") == "donnée du tableau" and isinstance(e.get("numero"), int):
                table[e["numero"]] = {"cle": str(e.get("cle")), "srotas": str(e.get("srotas") or "?")}
    return table


def _numero(x) -> int | None:
    try:
        return int(str(x).split("|")[0].strip())
    except (TypeError, ValueError):
        return None


def nomenclature(ordre, table: dict[int, dict]) -> list[str]:
    """[« 04 Rasa ⟵ 31 · 18 », …] : les srotas dans l'ordre où ils apparaissent, chacun avec ses numéros dans l'ordre."""
    par_srotas: dict[str, list[str]] = {}
    for x in ordre or []:
        n = _numero(x)
        if n is None:
            continue
        par_srotas.setdefault((table.get(n) or {}).get("srotas", "?"), []).append(str(n))
    return [f"{s} ⟵ {' · '.join(ns)}" for s, ns in par_srotas.items()]


def savoir_des_seances(lignes) -> dict | None:
    table = _table_des_numeros()
    nom = lambda n: (table.get(n) or {}).get("cle", str(n))
    seances, par_srotas = [], {}
    for i, l in enumerate(l for l in (lignes if isinstance(lignes, list) else []) if isinstance(l, dict)):
        ordre = [n for n in (_numero(x) for x in (l.get("ordre") or [])) if n is not None]
        if not ordre:
            continue
        gus = {nom(_numero(k)) if _numero(k) is not None else str(k): list(v or [])
               for k, v in (l.get("gus") or {}).items() if v}
        solution = [nom(n) for n in (_numero(x) for x in (l.get("solution") or [])) if n is not None]
        touches = list(dict.fromkeys((table.get(n) or {}).get("srotas", "?") for n in ordre))
        seances.append({"cle": f"séance du {l.get('jour') or '?'} · {i + 1}", "genre": "séance", "jour": l.get("jour"),
                        "terminee": bool(l.get("terminee")), "ce_qui_bloque": nomenclature(ordre, table),
                        "gu": gus or None, "solution": solution or None, "libere": list(l.get("verts") or []) or None})
        for s in touches:
            c = par_srotas.setdefault(s, {"seances": 0, "numeros": Counter(), "gu": Counter(), "solution": Counter(),
                                          "avec": Counter()})
            c["seances"] += 1
            c["numeros"].update(nom(n) for n in ordre if (table.get(n) or {}).get("srotas", "?") == s)
            c["gu"].update(g for n in ordre if (table.get(n) or {}).get("srotas", "?") == s for g in gus.get(nom(n), []))
            c["solution"].update(solution)
            c["avec"].update(t for t in touches if t != s)
    if not seances:
        return None
    resume = [{"cle": s, "genre": "srotas dans les séances", "seances": c["seances"],
               "numeros_qui_bloquent": dict(c["numeros"].most_common(12)), "gu_poses": dict(c["gu"].most_common(10)) or None,
               "solution_validee": dict(c["solution"].most_common(10)) or None,
               "touche_avec": dict(c["avec"].most_common(8)) or None}
              for s, c in sorted(par_srotas.items(), key=lambda kv: -kv[1]["seances"])]
    return {"titre": "Séances réelles du décodeur des srotas",
            "description": f"{len(seances)} séances gardées du décodeur /srotas, sans les noms : par srotas, ce qui revient "
                           "ensemble (numéros qui bloquent, Gu posés, solution validée, autres srotas touchés) ; chaque séance "
                           "écrite « 04 Rasa ⟵ 31 · 18 » (le srotas, puis les numéros qui le bloquent). La table elle-même est "
                           "dans le savoir « srotas ».",
            "versions": [{"nom": "séances", "stade": STADE, "app": "Décodeur des srotas (cockpit /srotas)",
                          "entrees": resume + seances}]}


async def seances_srotas(rpc_service, ttl: int = 900) -> None:
    """Relit les séances au plus tous les quarts d'heure et met à jour le savoir vivant ; une panne garde le dernier."""
    if time.monotonic() - _cache["t"] < ttl:
        return
    _cache["t"] = time.monotonic()
    lignes = await rpc_service("digisha_srotas_seances", {"p_limite": 300})
    if lignes is None:
        return
    savoir = savoir_des_seances(lignes)
    if savoir:
        VIVANTS[SROTAS_CAS_ID] = savoir
    else:
        VIVANTS.pop(SROTAS_CAS_ID, None)
