"""Publier une version du projet : ce qui a été fusionné depuis la dernière, au geste du propriétaire.

C'est la « Mise à jour » que propose la page principale dès qu'une PR de plus est dans `main`, pour tout projet qui publie des versions et
dont aucun module ne dit les livraisons (livrer.py : celles-là se préparent autrement). Une version est une étiquette `vX.Y.Z` sur un commit
de `main`, avec ses notes : une « release » de GitHub, posée d'un seul geste. Aucun commit n'est ajouté à `main`, qui peut donc n'accepter
que des PR. Le projet de l'outil lui-même publie ainsi les versions que ses installations voient ensuite (outil/nouveaute.py).

Seul qui peut pousser dans le dépôt du projet le peut ; et un projet sans aucune version n'en montre rien : la première se pose à la main.
Ce qui part est ce que la page a montré : le numéro et le commit reviennent avec la demande, et tout est redemandé à GitHub."""

import subprocess
import time

from atboard.livraison import contenu
from atboard.outil import nouveaute
from atboard.pr import regles
from atboard.relecture import passe
from atboard.socle import depot, reglages
from atboard.versions import automatique, gardees

NIVEAUX = ("corrective", "classique", "principale")
GARDE, TESTS = 300, 30  # s entre deux demandes à GitHub ; tant que les tests de main tournent
NAITRE = 120  # s laissées à GitHub pour créer le contrôle attendu sur un commit neuf ; au-delà, la CI du projet ne passe pas sur main
_vu = {"a": None, "dit": None}
_neuf = {"commit": None, "a": 0.0}  # le dernier commit vu sans ce contrôle, et depuis quand


def suivante(numero, niveau):
    a, b, c = map(int, numero.split("."))
    return {"corrective": f"{a}.{b}.{c + 1}", "classique": f"{a}.{b + 1}.0", "principale": f"{a + 1}.0.0"}[niveau]


def _tests(ou, commit):
    """Les contrôles GitHub de ce commit : « verts » (ou aucun), « en_cours », « echec » ; None si GitHub ne répond pas.

    Un contrôle sauté est vert : la CI n'a pas rejoué ce qu'elle venait de vérifier. Un contrôle pas encore né ne se voit pas : c'est le passage
    de son workflow qui le dit, ou, avant lui, le contrôle que le projet attend (`[pr] ci_requise`), laissé absent un court moment."""
    lus = depot.gh("api", f"repos/{ou}/commits/{commit}/check-runs?per_page=100", "--jq", "[.check_runs[] | {name, status, conclusion}]")
    if not isinstance(lus, list):
        return None
    finis = [x.get("conclusion") for x in lus if x.get("status") == "completed"]
    if set(finis) - {"success", "neutral", "skipped"}:
        return "echec"
    if len(finis) < len(lus):
        return "en_cours"
    passages = depot.gh("api", f"repos/{ou}/actions/runs?head_sha={commit}&per_page=100", "--jq", "[.workflow_runs[] | {status}]")
    if any(x.get("status") != "completed" for x in passages or ()):  # None : ce compte ne lit pas les passages, les contrôles suffisent
        return "en_cours"
    if set(regles.attendus()) <= {x.get("name") for x in lus}:
        return "verts"
    if _neuf["commit"] != commit:
        _neuf.update(commit=commit, a=time.monotonic())
    return "en_cours" if time.monotonic() < _neuf["a"] + NAITRE else "verts"


def _attend():
    """(ce que la page montre, tous les titres) ; (None, []) : ce n'est pas à nous de publier, ou GitHub ne répond pas."""
    ou = depot.nom_github()
    if not nouveaute.DEPOT_RE.fullmatch(ou) or depot.gh("api", f"repos/{ou}", "--jq", ".permissions.push") is not True:
        return None, []
    publiees = nouveaute.publiees(ou)
    if not publiees:  # la toute première se pose à la main : rien ici ne dirait de quel numéro partir
        return None, []
    derniere = next(iter(publiees))
    lu = nouveaute.comparer(ou, f"v{derniere}", reglages.BRANCHE)
    if lu is None:
        return None, []
    tests = _tests(ou, lu["tete"]) if lu["nombre"] else "verts"
    if tests is None:
        return None, []
    return {"derniere": derniere, "nombre": lu["nombre"], "branches": sum(contenu.numero(x) is not None for x in lu["sujets"]), "titres": nouveaute.titres(lu["sujets"]),
            "commit": lu["tete"], "tests": tests, "choix": {n: suivante(derniere, n) for n in NIVEAUX}}, lu["sujets"]  # fmt: skip


def constater():
    """{derniere, nombre, branches, titres, commit, tests, choix: {niveau: numéro}} de ce qui attend une version, ou None. La page le montre
    en continu : GitHub n'est redemandé que de temps en temps, et à chaque geste."""
    garde = TESTS if _vu["dit"] and _vu["dit"]["tests"] == "en_cours" else GARDE
    if _vu["a"] is None or time.monotonic() > _vu["a"] + garde:
        _vu.update(dit=_attend()[0], a=time.monotonic())
    return _vu["dit"]


def oublier():
    """Une PR vient d'être fusionnée, ou une version publiée : la prochaine demande le voit."""
    _vu.update(a=None)


def publier(data):
    """(le numéro publié, None), ou (None, pourquoi pas). Dans les deux cas, ce que la page montrait se relit."""
    try:
        numero, err = _publier(data)
    finally:
        oublier()
        nouveaute.oublier()  # si c'est une version de l'outil : ses réglages la voient tout de suite
        gardees.expire_payload()
    if numero and depot.nom_github().lower() == nouveaute.chez().lower():
        automatique.reveiller()  # et elle s'installe ici sans attendre, si c'est réglé
    return numero, err


def _publier(data):
    niveau = data.get("niveau")
    if niveau not in NIVEAUX:
        return None, "une version est corrective, classique ou principale"
    vu, sujets = _attend()
    if not vu:
        return None, "GitHub ne répond pas, ou le compte GitHub de la machine n'a pas le droit de publier"
    if not vu["nombre"]:
        return None, f"rien n'a été fusionné depuis la {vu['derniere']}"
    numero = vu["choix"][niveau]
    if (data.get("version"), data.get("commit")) != (numero, vu["commit"]):
        return None, "main a changé entre-temps : relis ce que cette version emporte"
    if vu["tests"] != "verts":
        return None, f"les tests de {reglages.BRANCHE} échouent" if vu["tests"] == "echec" else f"les tests de {reglages.BRANCHE} tournent encore"
    notes = "\n".join(f"- {x}" for x in sujets) + "\n"
    try:
        passe.controler(notes)
    except RuntimeError as exc:
        return None, str(exc)
    fait = subprocess.run(["gh", "release", "create", f"v{numero}", f"--repo={depot.nom_github()}", f"--target={vu['commit']}", f"--title={reglages.PROJET} {numero}", "--notes-file=-"],
                          input=notes, cwd=reglages.MAIN, capture_output=True, text=True, timeout=90)  # fmt: skip
    if fait.returncode:
        return None, (fait.stderr or fait.stdout).strip()[-300:] or "publication refusée"
    return numero, None
