"""Les relevés : un fichier JSON chacun, dans l'état de l'installation. Leur format est dans docs/lab.md ; `v` en est le numéro."""

import contextlib
import os
import re
import secrets
import time

from atboard.lab import cibles
from atboard.socle import commun, depot, reglages

VERSION = 1
ID_RE = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{4}$")
DERNIER, REFERENCE = "dernier", "reference"


def dossier():
    """Celui du Lab, dans l'état de l'installation (0700)."""
    ici = reglages.STATE + "/lab"
    os.makedirs(ici + "/releves", exist_ok=True)
    return ici


def place():
    """{sorte: [combien de fichiers, octets]} de ce que le Lab garde. Pour le savoir seulement : rien ne s'efface d'après ce compte."""
    vus = {}
    for ou, _, fichiers in os.walk(dossier()):
        for nom in fichiers:
            with contextlib.suppress(FileNotFoundError):
                case = vus.setdefault(os.path.relpath(ou, dossier()).partition("/")[0], [0, 0])
                case[1] += os.lstat(f"{ou}/{nom}").st_size
                case[0] += 1
    return vus


def _chemin(ident):
    return f"{dossier()}/releves/{ident}.json"


def neuf(quand=None):
    return time.strftime("%Y%m%d-%H%M%S", time.gmtime(quand or time.time())) + "-" + secrets.token_hex(2)


def commit_de(arbre):
    """{commit, modifie} de ce dossier de travail ; vide s'il n'est pas dans un dépôt."""
    if not os.path.isdir(arbre):
        return {"commit": None, "modifie": False}
    tete = (depot.essayer("rev-parse", "HEAD", cwd=arbre) or "").strip()
    if not re.fullmatch(r"[0-9a-f]{40}", tete):
        return {"commit": None, "modifie": False}
    return {"commit": tete, "modifie": bool((depot.essayer("status", "--porcelain", "--untracked-files=no", cwd=arbre) or "").strip())}


def etiquette(texte):
    """Ce que le propriétaire ou l'agent dit de ce relevé, sur une ligne."""
    return "".join(c for c in " ".join(str(texte or "").split()) if c.isprintable())[:60]


def construire(cible, scenario, protocole, *, conditions, mesures, absents, quand, version=None, note="", avertissements=(), poids=(), cout=None):
    return {
        "v": VERSION, "id": neuf(quand), "t": int(quand),
        "cible": cible.nom, "genre": cible.genre, "scenario": scenario.nom, "empreinte": cible.empreinte, "etiquette": etiquette(note),
        "version": {"commit": None, "modifie": False, "vue": "", **(version or {})},
        "protocole": protocole, "conditions": conditions, "avertissements": list(avertissements),
        "mesures": mesures, "absents": absents, "poids": list(poids), "cout": cout,
    }  # fmt: skip


def ranger(releve):
    commun.ecrire_json(_chemin(releve["id"]), releve)
    gardes, tous = set(references().values()), _identifiants()
    for ancien in [x for x in tous if x not in gardes][max(1, reglages.LAB_GARDER):]:
        effacer(ancien)
    return releve


def effacer(ident):
    if ID_RE.match(ident):
        with contextlib.suppress(FileNotFoundError):
            os.unlink(_chemin(ident))


def _identifiants():
    """Les identifiants, le plus récent en tête : ils commencent par leur date."""
    return sorted((nom[:-5] for nom in os.listdir(dossier() + "/releves") if ID_RE.match(nom[:-5]) and nom.endswith(".json")), reverse=True)


def lire(ident):
    """Ce relevé, ou None : inconnu, illisible, ou d'un format que ce code ne connaît pas."""
    dit = commun.lire_json(_chemin(ident)) if ID_RE.match(ident or "") else {}
    return dit if dit.get("v") == VERSION else None


def liste(cible="", combien=0):
    """Les relevés, le plus récent en tête."""
    trouves = []
    for ident in _identifiants():
        if (r := lire(ident)) and (not cible or r["cible"] == cible):
            trouves.append(r)
            if combien and len(trouves) >= combien:
                break
    return trouves


def cle(releve):
    """Une référence vaut pour une cible, un scénario et un appareil."""
    return f"{releve['cible']}/{releve['scenario']}/{releve['conditions'].get('appareil', '')}"


def references():
    return commun.lire_json(f"{dossier()}/references.json")


def poser_reference(releve, retirer=False):
    with commun.verrou(dossier(), ".references"):
        dites = references()
        if retirer:
            dites.pop(cle(releve), None)
        else:
            dites[cle(releve)] = releve["id"]
        commun.ecrire_json(f"{dossier()}/references.json", dites)


def reference_de(releve):
    """Le relevé auquel celui-ci se compare : la référence choisie, sinon celui d'avant ; None s'il est le premier."""
    choisie = lire(references().get(cle(releve), ""))
    if choisie:
        return choisie if choisie["id"] != releve["id"] else None
    return next((r for r in liste(releve["cible"]) if r["id"] < releve["id"] and cle(r) == cle(releve)), None)


def trouver(dit, contre=None):
    """Le relevé que nomme ce mot : son identifiant (ou son début), « dernier », ou « reference » (celle de `contre`). RuntimeError sinon."""
    if dit == DERNIER:
        if vus := liste(combien=1):
            return vus[0]
        raise RuntimeError("aucun relevé pour l'instant")
    if dit == REFERENCE:
        if contre and (r := reference_de(contre)):
            return r
        raise RuntimeError("pas de relevé auquel le comparer : même cible, même scénario, même appareil")
    vus = [x for x in _identifiants() if x.startswith(dit)] if re.fullmatch(r"[0-9a-f-]{4,20}", dit or "") else []
    if len(vus) != 1 or not (r := lire(vus[0])):
        raise RuntimeError(f"relevé {'ambigu' if len(vus) > 1 else 'inconnu'} : {str(dit)[:40]!r}")
    return r


def en_clair(releve):
    """Une ligne : ce qui a été mesuré, comment, quand."""
    connues, scenarios = cibles.toutes(), cibles.scenarios()
    titre = connues[releve["cible"]].titre if releve["cible"] in connues else releve["cible"]
    scenario = scenarios[releve["scenario"]].titre if releve["scenario"] in scenarios else releve["scenario"]
    v, p = releve["version"], releve["protocole"]
    commit = f"{'aperçu ' if v['vue'] == 'apercu' else ''}{v['commit'][:12]}{' modifié' if v['modifie'] else ''}" if v["commit"] else ""
    combien = f"{p['passages']} × {p['duree']} s{f', {n} exécutions' if (n := p.get('executions')) else ''}"
    return " · ".join(x for x in (titre, scenario.lower(), str(releve["conditions"].get("nom") or ""), commit, releve["etiquette"], combien) if x)
