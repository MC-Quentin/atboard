"""Une PR se voit-elle sur le site ? Ce que disent ses fichiers, puis ce que l'agent déclare, puis ce que montrent ses captures.

Lu ici seulement : la page, la fusion, le terminal et le bilan demandent à `examiner`, et pr/regles.py en tire s'il faut conseiller l'aperçu.
Le site : les fichiers que disent les réglages (`[pr] site`). Un projet qui n'en a pas n'a rien à regarder, jamais.

1. Rien du site ne change, hors commentaires, tests et documentation : rien à regarder.
2. Le code change et l'agent a déclaré que rien ne se voit (`atboard se-voit non "<raison>"`). Sa déclaration vaut pour le commit où
   il l'a faite : du code du site changé depuis l'annule, comme une capture qui montre un changement.
3. Sinon, ou si git ne répond pas : ça se voit.
"""

import re
import subprocess
import time

from atboard.captures import images
from atboard.pr import commentaires, github, regles, validation
from atboard.socle import cache, commun, depot, reglages

# {commit: {"non": la raison, "t": date}} ; "non" vide : la déclaration est reprise.
DECLARATIONS = reglages.STATE + "/rendu-declare.json"
GARDEES = 300
# {commit: date} : ceux dont le propriétaire a ouvert l'aperçu prêt (versions/apercus.py l'écrit).
OUVERTS = reglages.STATE + "/apercus-ouverts.json"
CONSEIL = "aperçu conseillé"  # en mots, là où la page ne montre pas « Voir » : Discord, les points, le relevé. Rien ne l'exige
INCONNU = "?"  # git n'a pas répondu : à la place du nom d'un fichier
ORDINAIRE = ("100644", "100755")


def _modifies(a, b):
    """[(fichier, entrée brute)] entre deux commits, ou None si git ne répond pas."""
    sortie = depot.essayer("diff-tree", "-r", "-z", "--no-renames", a, b, cwd=reglages.MAIN, texte=False)
    if sortie is None:
        return None
    champs = sortie.decode(errors="replace").split("\0")[:-1]
    return list(zip(champs[1::2], champs[::2]))


def code_change(a, b, garder):
    """Le premier fichier que `garder` retient et dont le code diffère entre ces commits, ou None."""
    modifies = _modifies(a, b) if a and b else None
    if modifies is None:
        return INCONNU
    for chemin, brut in modifies:
        if not garder(chemin):
            continue
        avant, apres, ancien, nouveau, genre = brut.lstrip(":").split()
        if genre != "M" or avant != apres or avant not in ORDINAIRE or not chemin.endswith((*commentaires.SCRIPTS, ".css", *commentaires.COMPOSANTS)):
            return chemin
        texte = depot.essayer("diff", "--no-color", "--no-ext-diff", "--no-textconv", "-U1000000", ancien, nouveau, cwd=reglages.MAIN, texte=False)
        if texte is None or commentaires.code_change(chemin, texte):
            return chemin
    return None


def depart(commit):
    """Le commit de main d'où part celui-ci."""
    return (depot.essayer("merge-base", reglages.ORIGINE, commit, cwd=reglages.MAIN) or "").strip()


def site_change(commit):
    """Le premier fichier du site dont cette version change le code par rapport à main, ou None."""
    if not regles.a_un_site():
        return None
    return cache.cached(f"site:{commit}", 300, lambda: code_change(depart(commit), commit, regles.du_site))


# ── Ce que l'agent déclare ─────────────────────────────────────────────────────────────────────


def declarer(commit, raison):
    with commun.verrou(reglages.STATE):
        dites = {**commun.lire_json(DECLARATIONS), commit: {"non": raison, "t": int(time.time())}}
        commun.ecrire_json(DECLARATIONS, dict(sorted(dites.items(), key=lambda kv: kv[1]["t"])[-GARDEES:]))


def declaration(commit):
    """(raison, valable) de la dernière déclaration faite sur cette branche, ou None."""
    dites = commun.lire_json(DECLARATIONS)
    liste = (depot.essayer("rev-list", "--max-count=1000", commit, f"^{reglages.ORIGINE}", cwd=reglages.MAIN) or "").split() if dites else []
    ici = [c for c in liste if isinstance(dites.get(c), dict)]
    if not ici:
        return None
    dernier = max(ici, key=lambda c: dites[c].get("t") or 0)  # à égalité : la plus proche de la tête
    raison = dites[dernier].get("non")
    return (str(raison), cache.cached(f"site:{dernier}:{commit}", 300, lambda: tient(dernier, commit))) if raison else None


def tient(declare, commit):
    """Aucun fichier du site que la PR touche, alors ou maintenant, n'a changé de code depuis. Les siens seulement : une fusion
    de main dans la branche apporte ceux des autres PR."""
    siens = set()
    for c in (declare, commit):
        modifies = _modifies(depart(c), c) if depart(c) else None
        if modifies is None:
            return False
        siens |= {chemin for chemin, _ in modifies if regles.du_site(chemin)}
    return declare == commit or code_change(declare, commit, siens.__contains__) is None


def montre_le_site(cible):
    """La cible d'une capture est-elle du site ? Une de ses adresses (« /page »), un de ses fichiers, ou une vue que le module du
    projet nomme d'un mot. Un fichier du dépôt qui n'est pas du site (une documentation, un autre outil) n'en dit rien ; un
    fichier hors du dépôt, on ne sait pas : il compte."""
    return cible.startswith("/") or regles.du_site(cible) or not re.search(r"[/.]", cible)


def montre(branche):
    """Les vues du SITE que les captures de cette tâche montrent changées."""
    nom = next((w["nom"] for w in depot.worktrees() if branche and w["branche"] == branche), None)
    return [vue for vue, cible in images.changements(nom) if montre_le_site(cible)] if nom else []


# ── Le verdict ─────────────────────────────────────────────────────────────────────────────────


def examiner(pr, commit):
    """{site, invisible, ecartee} : le code du site change-t-il ; la raison, valable, pour laquelle rien ne se voit ; sinon
    pourquoi une déclaration ne compte pas. `essaye`, si c'est le cas : il l'avait ouvert avant de valider la PR. `commit` : la tête de la
    PR, présente ici (None : inconnue)."""
    vu = {"site": regles.a_un_site(), "invisible": None, "ecartee": None}
    if not commit or not vu["site"]:
        return vu
    if site_change(commit) is None:
        return {**vu, "site": False}
    if essaye(pr, commit):
        vu["essaye"] = True
    dite = declaration(commit)
    if not dite:
        return vu
    raison, valable = dite
    if not valable:
        return {**vu, "ecartee": "le site a changé depuis"}
    try:
        vues = montre(None if pr.get("isCrossRepository") else pr.get("headRefName"))
    except (RuntimeError, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        commun.dire(f"captures de la PR #{pr.get('number')} : {type(exc).__name__}")
        return {**vu, "ecartee": "captures illisibles"}
    return {**vu, "ecartee": f"les captures montrent «\u00a0{vues[0]}\u00a0»"} if vues else {**vu, "invisible": raison}


def ouverts():
    return commun.lire_json(OUVERTS)


def essaye(pr, commit):
    """Le propriétaire avait ouvert l'aperçu de la version qu'il a validée, et ce qui s'en voit n'a pas changé depuis (une CI corrigée, main
    reprise dans la branche)."""
    validee = validation.de(pr.get("number"))
    return bool(validee.get("vu")) and cache.cached(f"site:{validee['sha']}:{commit}", 300, lambda: tient(validee["sha"], commit))


def a_faire(pr):
    """Ce que la fusion conseille et demande au propriétaire, en mots : Discord, le point quotidien et `atboard taches --json`. Git muet : tout."""
    try:
        commit = github.fetch_pr_head(pr)
        fichiers = github.pr_files(commit)
        vu = examiner(pr, commit)
    except (RuntimeError, OSError, subprocess.SubprocessError) as exc:
        commun.dire(f"PR #{pr.get('number')} : {type(exc).__name__}")
        fichiers = vu = None
    return en_mots(regles.merge_requirements(regles.risk_of(pr, fichiers), fichiers, vu, regles.hors_de_github(pr)), pr.get("headRefOid"))


def en_mots(need, commit):
    return [mot for mot, oui in ((CONSEIL, need["rendu"] and commit not in ouverts()), ("accord explicite", need["accord"])) if oui]
