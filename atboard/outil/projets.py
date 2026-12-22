"""Les projets que montre la page : en ajouter un, en retirer un. Un projet = une installation (ses réglages, son préfixe, ses
services) montrée dans la page d'une autre (`[page] chez`, socle/voisins.py).

    atboard projet ajouter <compte/depot> [--nom N] [--dossier D]
        clone le dépôt s'il n'est pas là, écrit ses réglages (les comptes de celui-ci), puis lance l'installation de l'outil pour lui
    atboard projet retirer <préfixe>
        l'installation s'en va (installation/retirer.py) ; le dépôt, les worktrees et l'état restent

Seul un projet ajouté ainsi se retire ainsi : ses réglages portent une marque. Les autres ont un fichier que quelqu'un a écrit.
La page lance ces deux gestes dans une unité à part (versions/parametres.py), et lit ici où ils en sont. Rien n'est lu ni posé
d'un identifiant : le clone passe par `gh`, avec le compte GitHub de la machine."""

import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
import time

from atboard.socle import commun, connecteurs, depot, reglages, systeme, voisins

MARQUE = "# Ajouté depuis la page d'Atboard, qui peut aussi le retirer."
DEPOT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9._-]{0,99}")
CLONE, INSTALLATION = 900, 900  # s


class Rate(Exception):
    """Pourquoi rien n'a été fait : ce que lit le propriétaire."""


# ── Ce qui est là ─────────────────────────────────────────────────────────────────────────────


def _porte():
    """Les réglages de l'installation qui a la page."""
    return os.path.realpath(reglages.CHEZ or reglages.CONFIG) if reglages.CONFIG else ""


def _ajoute(chemin):
    return commun.lire(chemin, 200).startswith(MARQUE)


def _tous():
    """[(chemin, contenu)] de toutes les installations de la machine."""
    return list(voisins.reglages_lus())


def _de_la_page():
    porte = _porte()
    for chemin, contenu in _tous():
        chez = reglages.table(contenu, "page").get("chez")
        if chemin == porte or isinstance(chez, str) and chez and os.path.realpath(chez) == porte:
            yield chemin, contenu


def lister():
    """[{id, nom, depot, github, porte, retirable}] : celui qui a la page en tête."""
    porte, out = _porte(), []
    for chemin, contenu in _de_la_page():
        projet, prefixe = reglages.table(contenu, "projet"), reglages.prefixe_de(contenu)
        out.append({"id": prefixe, "nom": str(projet.get("nom") or prefixe), "depot": str(projet.get("depot") or ""), "github": str(projet.get("github") or ""),
                    "porte": chemin == porte, "retirable": prefixe != reglages.PREFIXE and _ajoute(chemin)})  # fmt: skip
    if not out:  # ses réglages sont ailleurs que dans le dossier commun : un essai
        out = [{"id": reglages.PREFIXE, "nom": reglages.PROJET, "depot": reglages.MAIN, "github": reglages.DEPOT_GITHUB, "porte": True, "retirable": False}]
    return sorted(out, key=lambda x: (not x["porte"], x["nom"].lower()))


def _fiche():
    return reglages.STATE + "/projets.json"


def noter(etat, projet, raison=None):
    commun.ecrire_json(_fiche(), {"etat": etat, "projet": projet, "raison": raison, "t": int(time.time())})


def _verrou():
    return reglages.STATE + "/projets.lock"


def _tenu():
    try:
        with open(_verrou()) as f:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except OSError:
        pass
    return False


def en_cours():
    """{etat: en_cours | ok | echec, projet, raison, t} du dernier geste, ou None. Un geste dont plus personne ne tient le verrou est mort."""
    vu = commun.lire_json(_fiche())
    if not vu.get("etat"):
        return None
    if vu["etat"] == "en_cours" and time.time() - (vu.get("t") or 0) > 30 and not _tenu():
        return {**vu, "etat": "echec", "raison": "le geste s'est interrompu : relance-le"}
    return vu


# ── Ajouter ───────────────────────────────────────────────────────────────────────────────────


def _toml(valeur):
    if isinstance(valeur, bool):
        return "true" if valeur else "false"
    if isinstance(valeur, int):
        return str(valeur)
    if isinstance(valeur, list):
        return f"[{', '.join(_toml(x) for x in valeur)}]"
    if isinstance(valeur, dict):
        return "{ " + ", ".join(f"{k} = {_toml(v)}" for k, v in valeur.items()) + " }"
    return json.dumps(str(valeur), ensure_ascii=False).replace("\x7f", "\\u007f")


def _table(nom, contenu):
    return f"\n[{nom}]\n" + "".join(f"{cle} = {_toml(valeur)}\n" for cle, valeur in contenu.items())


def reglages_de(prefixe, nom, dossier, github):
    """Le fichier de réglages d'un projet de plus : le sien, et ce qui est à la machine plutôt qu'au projet (les comptes, où sont
    les programmes). Aucun serveur de l'app Claude (`capacite = 0`) : il se règle ensuite, à la main."""
    ici = dict(next((contenu for chemin, contenu in _tous() if chemin == os.path.realpath(reglages.CONFIG)), {}))
    texte = f"{MARQUE}\n# Chaque réglage et sa valeur par défaut : installation/reglages.exemple.toml.\nprefixe = {_toml(prefixe)}\n"
    texte += _table("projet", {"nom": nom, "depot": dossier, "github": github})
    texte += _table("page", {"chez": _porte()})
    simples = lambda t: {k: v for k, v in t.items() if isinstance(v, (str, int, bool, list, dict)) and re.fullmatch(r"[a-z_]+", k)}  # noqa: E731
    machine = {k: v for k, v in simples(reglages.table(ici, "machine")).items() if k != "scripts"}  # ses scripts sont au projet
    if machine:
        texte += _table("machine", machine)
    texte += _table("chemins", {"verrou": reglages.VERROU})  # une machine, un seul traitement lourd à la fois
    outils = {k: v for k, v in reglages.table(ici, "outils").items() if k in ("claude", "codex", "vibe", "agy") and isinstance(v, str)}
    if outils:
        texte += _table("outils", outils)
    if reglages.table(ici, "codex"):
        texte += _table("codex", simples(ici["codex"]))
    for compte, ecrit in reglages.table(ici, "comptes").items():
        if isinstance(ecrit, dict) and connecteurs.NOM_RE.fullmatch(compte):
            texte += _table(f"comptes.{compte}", {**simples(ecrit), "capacite": 0})
    # Le compte Claude que personne n'a écrit : sans sa table, le nouveau projet se le donnerait aussi, serveur compris.
    for compte, c in reglages.COMPTES.items():
        if c.source == "fichier" and c.connecteur == connecteurs.CLAUDE and compte not in reglages.table(ici, "comptes"):
            texte += _table(f"comptes.{compte}", {"dossier": c.dossier, "capacite": 0})
    return texte


def _prefixe(github):
    """Un préfixe que n'a, et que n'a eu, aucune autre installation de la machine : l'état d'un projet retiré reste sous le sien, et ses
    demandes de relecture ne disent qu'un numéro de PR. Le même dépôt, ajouté de nouveau, reprend le sien et retrouve son histoire."""
    en_place = {reglages.prefixe_de(contenu) for _, contenu in _tous()} | {"atboard"}
    retires = [(reglages.prefixe_de(x), str(reglages.table(x, "projet").get("github") or "").lower()) for _, x in voisins.reglages_lus(f"{reglages.DOSSIER_CONFIG}/retires")]
    sien = next((p for p, depot_ in retires if depot_ == github.lower() and p not in en_place), None)
    if sien and all(depot_ == github.lower() for p, depot_ in retires if p == sien):
        return sien
    pris = en_place | {p for p, _ in retires}
    base = re.sub(r"[^a-z0-9]+", "-", github.split("/")[1].lower()).strip("-")[:24].strip("-")
    base = base if re.match(r"[a-z]", base) else f"projet-{base}".rstrip("-")
    trace = lambda p: any(os.path.lexists(x) for x in (f"{reglages.DOSSIER_CONFIG}/{p}.toml", *(x.format(p) for x in reglages.A_LUI)))  # noqa: E731
    return next(p for n in range(1, 1000) if (p := base if n == 1 else f"{base}-{n}") not in pris and not trace(p))


def _adresse(dossier):
    trouve = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?$", (depot.essayer("remote", "get-url", "origin", cwd=dossier) or "").strip())
    return trouve[1] if trouve else ""


def _verifier(github):
    if not DEPOT_RE.fullmatch(github) or github.endswith(".git") or ".." in github:
        raise Rate("un dépôt GitHub s'écrit « compte/depot »")
    if any(str(reglages.table(contenu, "projet").get("github") or "").lower() == github.lower() for _, contenu in _tous()):
        raise Rate(f"{github} est déjà un projet de cette machine")


def ajouter(github, nom="", dossier=""):
    """Rend le préfixe du projet ajouté."""
    _verifier(github)
    vu = depot.gh("repo", "view", github, "--json", "nameWithOwner,isEmpty,defaultBranchRef")
    if not vu:
        raise Rate(f"{github} est introuvable, ou le compte GitHub de la machine n'y a pas accès")
    github = vu.get("nameWithOwner") or github
    if vu.get("isEmpty"):
        raise Rate(f"{github} est vide : il lui faut un premier commit sur main")
    if (vu.get("defaultBranchRef") or {}).get("name") != "main":
        raise Rate(f"la branche principale de {github} est « {(vu.get('defaultBranchRef') or {}).get('name')} » : l'outil travaille sur « main »")
    court = github.split("/")[1]
    dossier = os.path.abspath(dossier or f"{os.path.dirname(reglages.MAIN)}/{court}")
    if os.path.lexists(dossier):
        if _adresse(dossier).lower() != github.lower():
            raise Rate(f"{dossier} existe et n'est pas un clone de {github}")
    else:
        fait = subprocess.run(["gh", "repo", "clone", github, dossier], capture_output=True, text=True, timeout=CLONE, stdin=subprocess.DEVNULL)
        if fait.returncode:
            raise Rate(f"le dépôt ne se clone pas : {(fait.stderr.strip().splitlines() or ['sans raison'])[-1][:200]}")
    prefixe = _prefixe(github)
    chemin = f"{reglages.DOSSIER_CONFIG}/{prefixe}.toml"
    commun.ecrire(chemin, reglages_de(prefixe, " ".join(nom.split())[:40] or court, dossier, github))
    try:
        _programme("installer.py", chemin)
    except BaseException:
        os.unlink(chemin)
        raise
    return prefixe


def _programme(nom, config):
    """Un programme de installation/, pour CETTE installation-là : rien de l'environnement de la nôtre ne doit le régler."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("ATBOARD_")}
    fait = subprocess.run([sys.executable, f"{reglages.OUTIL}/installation/{nom}"], capture_output=True, text=True, timeout=INSTALLATION, stdin=subprocess.DEVNULL, env={**env, "ATBOARD_CONFIG": config})
    print(fait.stdout, end="", flush=True)
    if fait.returncode:
        lignes = [x.strip() for x in (fait.stderr + "\n" + fait.stdout).splitlines() if x.strip()]
        manques = [x.removeprefix("✗ ") for x in lignes if x.startswith("✗ ") and "plus haut" not in x]
        raise Rate((manques or lignes or ["l'installation a échoué sans rien dire"])[0][:300])


# ── Retirer ───────────────────────────────────────────────────────────────────────────────────


def retirer(prefixe):
    trouve = next(((chemin, contenu) for chemin, contenu in _de_la_page() if reglages.prefixe_de(contenu) == prefixe), None)
    if not trouve:
        raise Rate("projet inconnu")
    chemin, contenu = trouve
    if prefixe == reglages.PREFIXE:
        raise Rate("un projet ne se retire pas depuis lui-même : passe d'abord sur un autre")
    if not _ajoute(chemin):
        raise Rate(f"ce projet est réglé par {chemin} : la page ne le retire pas")
    projet = reglages.table(contenu, "projet")
    worktrees = str(projet.get("worktrees") or f"{str(projet.get('depot') or '').rstrip('/')}-worktrees").rstrip("/") + "/"
    if any(dossier.startswith(worktrees) for dossier, _, _ in systeme.processes()[0]):
        raise Rate("un agent y travaille encore : ferme sa conversation d'abord")
    _programme("retirer.py", chemin)


def cmd_projet(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("atboard projet"))
    gestes = p.add_subparsers(dest="geste", required=True)
    neuf = gestes.add_parser("ajouter")
    neuf.add_argument("depot", help="« compte/depot » sur GitHub")
    neuf.add_argument("--nom", default="", help="celui que la page affiche ; sinon celui du dépôt")
    neuf.add_argument("--dossier", default="", help="où le cloner, ou le clone qui est déjà là ; sinon à côté de celui de ce projet")
    gestes.add_parser("retirer").add_argument("projet", help="son préfixe")
    a = p.parse_args(argv)
    if not reglages.CONFIG:
        commun.die("aucun fichier de réglages : cette commande ajoute un projet à une installation.")
    cible = a.depot if a.geste == "ajouter" else a.projet
    os.makedirs(reglages.STATE, mode=0o755, exist_ok=True)
    with open(_verrou(), "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            commun.die("un projet est déjà en train de s'ajouter ou de se retirer.", 1)
        noter("en_cours", cible)
        try:
            fait = ajouter(a.depot, a.nom, a.dossier) if a.geste == "ajouter" else retirer(a.projet)
        except (Rate, OSError, subprocess.SubprocessError) as exc:
            raison = str(exc) if isinstance(exc, Rate) else f"{type(exc).__name__}"
            noter("echec", cible, raison)
            commun.die(raison, 1)
        noter("ok", fait or cible)
    print(f"Projet « {fait} » ajouté." if fait else f"Projet « {a.projet} » retiré : son dépôt, ses worktrees et son état restent.")
    return 0
