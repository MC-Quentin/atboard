"""Ce que touche un changement : les composants dont il change un fichier, ceux qui en dépendent et par quel chemin, les tests qui y passent.

On part des fichiers changés et on remonte vers ceux qui les utilisent, de proche en proche. D'abord par les liens lus seulement ; ensuite, de tout
ce qui est atteint, par les liens supposés aussi. Ce que la première passe atteint est donc sûr, et ce que la seconde ajoute se dit « supposé ».
Chaque fichier se visite une fois, par le plus court chemin.

« Touché » ne veut pas dire « cassé » : cela dit où regarder."""

from collections import Counter, deque

from atboard.impact import imports, paquets
from atboard.memoire import arbre
from atboard.pr import a_la_main
from atboard.socle import depot

AJOUTE, CHANGE, RETIRE = "ajoute", "change", "retire"
GESTES = {"A": AJOUTE, "D": RETIRE}
FICHIERS, TESTS, COMPOSANTS, EXEMPLES, MAILLONS = 200, 60, 80, 8, 12  # ce que la page reçoit au plus de chacun


def changes(base, tete):
    """{chemin: geste} de l'un à l'autre. Un fichier renommé est retiré sous un nom et ajouté sous l'autre."""
    champs = depot.brut("diff", "--name-status", "-z", "--no-renames", "--no-ext-diff", base, tete, "--").split("\0")
    return {chemin: GESTES.get(lettre[:1], CHANGE) for lettre, chemin in zip(champs[::2], champs[1::2])}


def depart(principale, tete):
    """Le commit d'où part ce changement."""
    base = depot.git("merge-base", principale, tete, check=False, timeout=20)
    if not arbre.SHA.fullmatch(base):
        raise RuntimeError("cette branche n'a rien en commun avec la principale")
    return base


def _remonter(index, departs, encore):
    """({atteint: d'où, None pour un départ}, ceux atteints par des liens lus seulement)."""
    venu, file = dict.fromkeys(departs), deque(departs)
    for surs in (True, False):
        while file:
            ici = file.popleft()
            suite = [*index.usagers(ici, True), *encore.get(ici, ())]
            for de in suite if surs else [*suite, *index.usagers(ici, False)]:
                if de not in venu:
                    venu[de] = ici
                    file.append(de)
        if surs:
            certains = set(venu)
            file.extend(venu)
    return venu, certains


def _origine(venu, noeud):
    while venu[noeud] is not None:
        noeud = venu[noeud]
    return noeud


def _chemin(index, venu, noeud):
    """Du fichier changé à celui-ci : [{chemin, genre, raison}] ; `genre` : le lien par lequel on y arrive."""
    maillons = []
    while noeud is not None:
        genre, raison = index.genre(noeud, venu[noeud]) if venu[noeud] is not None else ("", "")
        maillons.append({"chemin": noeud, "genre": genre or ("" if venu[noeud] is None else "import"), "raison": raison})
        noeud = venu[noeud]
    maillons.reverse()
    return maillons if len(maillons) <= MAILLONS else [*maillons[:MAILLONS // 2], {"chemin": "", "saute": len(maillons) - MAILLONS}, *maillons[-MAILLONS // 2:]]


def _tests(index, touches, encore):
    """({composant: combien de tests y passent}, {test: ses composants}), les plus proches d'abord. Un composant dont rien ne se lit n'y est pas."""
    combien, vus = {}, {}
    for composant, siens in touches.items():
        lisibles = [c for c in siens if not paquets.sert_aux_tests(c) and index.lisible(c)]
        if not lisibles:
            continue
        atteints = [c for c in _remonter(index, lisibles, encore)[0] if paquets.est_un_test(c)]
        combien[composant] = len(atteints)
        for rang, test in enumerate(atteints):
            vus.setdefault(test, (rang, []))[1].append(composant)
    return combien, {test: ou for test, (_, ou) in sorted(vus.items(), key=lambda x: x[1][0])}


def _a_la_main(index, touches):
    """[{cle, nom, composants}] : ce que le projet fait vérifier à la main quand l'un de ceux-là est touché ; le même geste pour deux d'entre eux n'en fait qu'un."""
    vus = {}
    for composant in touches:
        for nom in index.controles.get(composant, ()):
            vus.setdefault(a_la_main.cle_de(nom), (nom, []))[1].append(composant)
    return [{"cle": cle, "nom": nom, "composants": ou} for cle, (nom, ou) in vus.items()]


def mesurer(index, base, faits):
    """Tout ce que la page en dit. `faits` : {chemin: geste} (`changes`)."""
    touches = {}
    for chemin, geste in faits.items():
        touches.setdefault(index.composant(chemin), {})[chemin] = geste
    retires = {c for c, geste in faits.items() if geste == RETIRE}
    encore = index.encore({c for c in retires if imports.langue(c)[1] or c.endswith((".json", ".css"))})
    venu, certains = _remonter(index, faits, encore)
    par_dependance = {}
    for noeud in venu:  # dans l'ordre où on les atteint : les liens lus d'abord, les plus proches d'abord
        composant = index.composant(noeud)
        if composant not in touches and not paquets.sert_aux_tests(noeud):  # un test atteint se dit avec les tests
            par_dependance.setdefault(composant, []).append(noeud)
    combien, tests = _tests(index, touches, encore)
    non_lus = Counter(lu.langue for lu in index.lus.values() if lu.langue and not lu.lue)
    changes_non_lus = Counter(langue for c in faits if not index.lisible(c) and (langue := index.lus[c].langue if c in index.lus else imports.langue(c)[0]))
    directs = [{
        "nom": nom, "paquet": index.paquet(nom), "total": len(siens), "tests": combien.get(nom),
        "fichiers": [{"chemin": c, "geste": geste} for c, geste in sorted(siens.items())[:FICHIERS]],
    } for nom, siens in sorted(touches.items(), key=lambda x: (-len(x[1]), x[0]))]  # fmt: skip
    indirects = [{
        "nom": nom, "paquet": index.paquet(nom), "sur": siens[0] in certains, "total": len(siens), "depuis": index.composant(_origine(venu, siens[0])), "chemin": _chemin(index, venu, siens[0]), "exemples": siens[:EXEMPLES],
    } for nom, siens in par_dependance.items()]  # fmt: skip
    return {
        "commit": index.commit, "base": base, "directs": directs[:COMPOSANTS], "indirects": indirects[:COMPOSANTS],
        "resume": {"directs": len(directs), "indirects": len(indirects), "supposes": sum(not x["sur"] for x in indirects), "tests": len(tests)},
        "tests": [{"chemin": c, "composants": ou} for c, ou in list(tests.items())[:TESTS]],
        "controles": _a_la_main(index, [x["nom"] for x in (*directs, *indirects) if x.get("sur", True)]),  # un lien supposé n'en demande aucun
        "encore": [{"chemin": c, "par": par[:EXEMPLES], "total": len(par)} for c, par in sorted(encore.items())[:EXEMPLES]],
        "non_lus": [{"langue": x, "ici": changes_non_lus[x], "depot": non_lus[x]} for x in sorted({*non_lus, *changes_non_lus}, key=lambda x: (-changes_non_lus[x], -non_lus[x], x))],
        "calcules": sorted(c for c in venu if c in index.lus and index.lus[c].calcule)[:EXEMPLES], "coupe": index.coupe,
    }  # fmt: skip
