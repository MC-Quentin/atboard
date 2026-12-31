"""Ce que la production contient, et ce que main a de plus.

Un module du projet dit ses livraisons (docs/modules.md). Celle qui porte `livre`, le commit réellement en production, se compare à
main ; sans lui le contenu est inconnu, et se dit tel : jamais une liste devinée.

Une PR est livrée si son commit de main est dans `livre`, ou s'il y a été recopié. Une copie se reconnaît, dans l'ordre : à l'origine
que dit son message (`git cherry-pick -x`), au numéro de PR qui finit son titre, aux commits d'origine de la branche (une PR écrasée en
un commit ne les a pas mis dans main), au même changement ligne pour ligne. Une copie défaite ensuite en production ne compte plus."""

import hashlib
import re
import subprocess
from collections import namedtuple

from atboard.pr import regles
from atboard.socle import cache, depot, reglages

Commit = namedtuple("Commit", "sha parents date sujet corps")
ORIGINE = re.compile(r"^\(cherry picked from commit ([0-9a-f]{40})\)$", re.M)
DEFAIT = re.compile(r"^This reverts commit ([0-9a-f]{40})", re.M)
NUMERO = re.compile(r"\(#(\d+)\)$|^Merge pull request #(\d+) ")
LISTE = 1000  # commits manquants : au-delà, dire lesquels alourdirait la page pour rien, et elle dit « inconnu »
SANS_PR = "sans"  # la clé de la ligne qui réunit les commits de main sans PR


def journal(*quoi):
    """Les commits, du plus ancien au plus récent."""
    brut = depot.brut("log", "-z", "--reverse", "--topo-order", "--format=%H%x1f%P%x1f%ct%x1f%s%x1f%B", *quoi, "--")
    lus = (morceau.split("\x1f", 4) for morceau in brut.split("\0") if morceau.strip())
    return [Commit(sha.strip(), parents.split(), int(date), sujet, corps) for sha, parents, date, sujet, corps in lus]


def numero(sujet):
    m = NUMERO.search(sujet)
    return int(m[1] or m[2]) if m else None


def _empreintes(commits):
    """{sha: ce que ce commit change, quel que soit l'endroit où il est posé}."""
    out = {}
    for c in commits:
        if len(c.parents) == 1:
            diff = depot.brut("diff-tree", "-p", c.parents[0], c.sha)
            lu = subprocess.run(["git", "patch-id", "--stable"], input=diff, cwd=reglages.MAIN, capture_output=True, text=True, timeout=30).stdout.split()
            if lu:
                out[c.sha] = lu[0]
    return out


def _copies(livre, main):
    """Ce que `livre` a hors de main : (commits qui comptent, {origines dites}, commits de main défaits en production)."""
    restent, origines, annules, defaits = [], {}, set(), set()
    hors = journal(f"{main}..{livre}")
    ici = {c.sha for c in hors}
    for c in reversed(hors):  # du plus récent : ce qu'il défait ne compte déjà plus quand on y arrive
        if c.sha in annules:
            continue
        dites, vises = ORIGINE.findall(c.corps), DEFAIT.findall(c.corps)
        if not dites and vises:
            annules.update(vises)
            defaits.update(v for v in vises if v not in ici)
            continue
        origines[c.sha] = set(dites)
        restent.append(c)
    return restent[::-1], origines, defaits


def comparer(livre, main, prs):
    """(les commits de main, premier parent, que `livre` n'a pas ; ceux de `livre` qui ne viennent pas de main)."""
    manque, (copies, origines, defaits) = journal("--first-parent", f"{livre}..{main}"), _copies(livre, main)
    if defaits:  # livré avec main, puis défait en production : à livrer de nouveau
        manque = [c for c in journal("--first-parent", main) if c.sha in defaits] + manque
    dites, inexpliquees = set().union(*origines.values()), {c.sha: c for c in copies if len(c.parents) == 1}
    par_numero = {}
    for c in copies:
        par_numero.setdefault(numero(c.sujet), []).append(c.sha)
    tetes, restent = {pr["number"]: pr.get("headRefOid") for pr in prs or []}, []
    for c in manque:
        venus = [sha for sha, o in origines.items() if c.sha in o]
        n = numero(c.sujet)
        venus = venus or (par_numero.get(n) if n else None)
        if not venus and copies and depot.has_commit(tetes.get(n)) and c.parents:
            siens = {x.sha for x in journal(f"{c.parents[0]}..{tetes[n]}") if len(x.parents) == 1}
            if siens and siens <= dites | set(origines):
                venus = [sha for sha, o in origines.items() if sha in siens or o & siens]
        for sha in venus or ():
            inexpliquees.pop(sha, None)
        if not venus:
            restent.append(c)
    for sha in [s for s in inexpliquees if origines[s] and all(depot.has_commit(o) and depot.est_ancetre(o, main) for o in origines[s])]:
        del inexpliquees[sha]  # recopié d'un commit que main a, et que la production avait déjà
    if inexpliquees and restent:
        memes = {v: k for k, v in _empreintes(inexpliquees.values()).items()}
        for sha, empreinte in _empreintes(restent).items():
            if empreinte in memes:
                restent = [c for c in restent if c.sha != sha]
                inexpliquees.pop(memes[empreinte], None)
    return restent, list(inexpliquees.values())


def dernieres(livraisons):
    """{composant: sa dernière livraison}, celles qui se lisent ; `retenue` : le registre et le projet ont été croisés, c'est elle (croiser.py)."""
    out = {}
    for x in livraisons if isinstance(livraisons, list) else ():
        if isinstance(x, dict) and isinstance(x.get("composant"), str) and isinstance(x.get("date"), (int, float)):
            rang = (x.get("retenue") is True, x["date"])
            if x["composant"] not in out or (out[x["composant"]].get("retenue") is True, out[x["composant"]]["date"]) < rang:
                out[x["composant"]] = x
    return dict(sorted(out.items()))


def reel(x):
    """Le commit réellement en production, en entier ; None si la livraison ne le dit pas, ou s'il est introuvable."""
    dit = x.get("livre")
    if not isinstance(dit, str) or not reglages.SHA_RE.match(dit):
        return None

    def chercher():
        if not depot.has_commit(dit):
            depot.brut("fetch", "-q", "origin", dit, timeout=30, check=False)
        return depot.brut("rev-parse", "--verify", f"{dit}^{{commit}}", check=False).strip() if depot.has_commit(dit) else None

    return cache.cached(f"livre:{dit}", 600, chercher) or None


def sait_choisir():
    """`git merge-tree --write-tree`, qui essaie un choix sans aucun dossier de travail : git 2.38."""
    lu = re.search(r"(\d+)\.(\d+)", depot.brut("--version", check=False))
    return bool(lu) and (int(lu[1]), int(lu[2])) >= (2, 38)


def _risque(pr, commit):
    if not pr:
        return None
    fichiers = depot.brut("diff-tree", "-r", "--name-only", commit.parents[0], commit.sha).splitlines() if commit.parents else None
    return regles.risk_of(pr, fichiers)


def _elements(manques, base, prs):
    """Une ligne par PR, dans l'ordre de main, et une pour les commits sans PR. `commits` : ce qu'il faut poser sur `base` ; vide, elle
    l'a déjà (`impose` : cette ligne part de toute façon, un autre composant l'attend)."""
    de_main = {c.sha: c for liste in manques.values() for c in liste}
    rang = {sha: i for i, sha in enumerate(depot.brut("rev-list", "--first-parent", "--reverse", reglages.ORIGINE).split())} if de_main else {}
    ordre = sorted(de_main.values(), key=lambda c: rang.get(c.sha, -1))
    fusionnees = {(pr.get("mergeCommit") or {}).get("oid"): pr for pr in prs or [] if pr["state"] == "MERGED"}
    lignes, a_poser = {}, {c.sha for c in manques.get(base, [])}
    for c in ordre:
        pr = fusionnees.get(c.sha)
        n = pr["number"] if pr else numero(c.sujet) if prs is None else None  # GitHub muet : le titre fait foi
        cle = f"pr:{n}" if n else SANS_PR
        ligne = lignes.setdefault(cle, {"cle": cle, "numero": n, "titre": pr["title"] if pr else c.sujet if n else None, "url": pr["url"] if pr else None,
                                        "risque": None, "commits": [], "sujets": [], "manque": []})  # fmt: skip
        ligne["date"] = c.date
        ligne["risque"] = ligne["risque"] or _risque(pr, c)
        ligne["sujets"].append(c.sujet)
        ligne["commits"] += [c.sha] if c.sha in a_poser else []
        ligne["manque"] = [x for x, liste in manques.items() if x in ligne["manque"] or c in liste]
    for ligne in lignes.values():
        ligne["impose"] = base is not None and not ligne["commits"]
    return list(lignes.values())


def marque(main, dernier):
    """L'empreinte de ce que le propriétaire a vu : main et la production. Un accord ne vaut que pour elle."""
    vu = [main, *([c, str(x.get("version")), str(x.get("livre")), str(x.get("sha")), str(x["date"])] for c, x in dernier.items())]
    return hashlib.sha256(repr(vu).encode()).hexdigest()[:20]


def _compare(livre, main, prs):
    nb = len(prs) if prs is not None else -1
    return cache.cached(f"livraison:{livre}:{main}:{nb}", 3600, lambda: comparer(livre, main, prs))


def _arrivee(composant, livre, main, prs):
    manque = [c.sha[:12] for c in _compare(livre, main, prs)[0]] if livre else []
    connu = bool(livre) and len(manque) <= LISTE
    return {"composant": composant, "connu": connu, "manque": manque if connu else []}


def par_composant(livraisons, prs, main):
    """[{composant, connu, manque}] : pour chacun, les commits de la branche principale que sa production n'a pas. Un composant au contenu inconnu
    n'empêche pas de le dire des autres."""
    return [_arrivee(composant, reel(x), main, prs) for composant, x in dernieres(livraisons).items()]


def de_la_version(version, prs, main):
    """Le même, pour un projet qui publie des versions sans rien livrer : ce que l'étiquette de la dernière n'a pas."""
    return [_arrivee("", depot.brut("rev-parse", "--verify", "--quiet", f"refs/tags/v{version}^{{commit}}", check=False).strip(), main, prs)]


def fusionnees(prs, main):
    """{numéro de PR: son commit de la branche principale}. Sans elle : fusionnée ailleurs, ou pas encore arrivée dans le dépôt d'ici."""
    lignee = cache.cached(f"lignee:{main}", 3600, lambda: frozenset(depot.brut("rev-list", "--first-parent", main).split()))
    return {pr["number"]: oid[:12] for pr in prs or [] if pr["state"] == "MERGED" and (oid := (pr.get("mergeCommit") or {}).get("oid")) in lignee}


def etat(livraisons, prs, main):
    """Tout ce que montre la fenêtre ; None si aucun module ne dit de livraison."""
    dernier = dernieres(livraisons)
    if not dernier:
        return None
    livres = {composant: reel(x) for composant, x in dernier.items()}
    out = {"main": main, "marque": marque(main, dernier), "connu": all(livres.values()), "base": None, "partiel": False, "pourquoi": None, "elements": [], "correctifs": [],
           "production": [{"composant": c, "version": str(x.get("version") or ""), "date": x["date"], "livre": livres[c], **({"doute": x["doute"]} if x.get("doute") else {})} for c, x in dernier.items()]}  # fmt: skip
    if not out["connu"]:
        out["pourquoi"] = "contenu"
        return out
    vus = {composant: _compare(livre, main, prs) for composant, livre in livres.items()}
    # Le plus avancé des composants, s'il contient tous les autres : c'est de lui que part un choix partiel.
    base = next((c for c, sha in livres.items() if all(depot.est_ancetre(autre, sha) for autre in livres.values())), None)
    out["elements"] = _elements({c: manque for c, (manque, _) in vus.items()}, base, prs)
    out["correctifs"] = [{"sha": c.sha[:12], "sujet": c.sujet} for c in {c.sha: c for _, seuls in vus.values() for c in seuls}.values()]
    out["base"] = livres[base] if base else None
    out["pourquoi"] = "diverge" if not base else None if sait_choisir() else "git"
    out["partiel"] = out["pourquoi"] is None
    return out


def de_branche(tete, main, etat_vu, livraisons=()):
    """Ce que dit une branche `release/…` : « production » (quels composants), « passee » (une autre l'a remplacée), « preparee », ou
    None si on ne sait pas ce qui est en production ; et ce qu'elle porte en plus de main."""
    copies, _, _ = _copies(tete, main)
    prs = [n for c in copies if (n := numero(c.sujet))]
    production = [x for x in (etat_vu or {}).get("production", ()) if x["livre"]]
    ou = [x["composant"] for x in production if x["livre"].startswith(tete)]
    partie = any(isinstance(x, dict) and str(x.get("livre") or "").startswith(tete) for x in livraisons or ())
    attendent = {e["numero"] for e in (etat_vu or {}).get("elements", ())}
    if ou:
        etat_dit = "production"
    elif partie or etat_vu and etat_vu["connu"] and (prs and not attendent & set(prs) or any(depot.est_ancetre(tete, x["livre"]) for x in production)):
        etat_dit = "passee"
    else:
        etat_dit = "preparee" if etat_vu and etat_vu["connu"] else None
    return {"etat": etat_dit, "composants": ou, "prs": prs, "autres": sum(numero(c.sujet) is None and len(c.parents) == 1 for c in copies)}
