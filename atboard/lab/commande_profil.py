"""`atboard lab profil` : où part ce que consomme le logiciel, lu au terminal. Le classement d'abord ; `--arbre` pour les appels.

`atboard lab profil <cible>` fait un profil et le montre ; `voir`, `comparer`, `importer`, `liste` et `effacer` s'occupent de ceux qui sont faits.
Une cible qui porterait l'un de ces noms se profile par `atboard lab profil faire <cible>`. Codes de sortie : ceux de lab/commande.py."""

import argparse
import json
import resource
import sys

from atboard.lab import cibles, classer, comparer, demande, importer, profiler, profils, programme
from atboard.lab.metriques import PAGE
from atboard.lab.noms import GROUPES
from atboard.socle import commun, reglages

FAIT, MOINS_BIEN, INCOMPARABLES = 0, 5, 6
VERDICTS = {comparer.MIEUX: "a maigri", comparer.MOINS_BIEN: "a grossi", comparer.PAREIL: "pas de différence nette", comparer.SANS_AVIS: "sans avis"}
GESTES = ("faire", "voir", "comparer", "importer", "liste", "effacer")
PART_MIN = 0.005  # dans `--arbre` : plus petit, un nœud ne s'écrit pas
TITRES_TRI = {"propre": "temps propre", "total": "temps total", "appels": "nombre d'appels", "image": "coût par image"}


def _sortir(a, donnees, lignes):
    print(json.dumps(donnees, ensure_ascii=False) if a.json else "\n".join(lignes))


def _choisies(a, pistes):
    """Les pistes demandées : par leur identifiant, leur titre ou leur ressource ; toutes sinon."""
    if not a.piste:
        return pistes
    mot = a.piste.lower()
    if not (vues := [p for p in pistes if mot in (p["id"].lower(), p.get("ressource"))] or [p for p in pistes if mot in p["titre"].lower()]):
        raise RuntimeError(f"piste inconnue : {a.piste[:40]!r}. Celles de ce profil : {', '.join(p['id'] for p in pistes)}")
    return vues


# ── Un profil ──────────────────────────────────────────────────────────────────────────────────


def _classement(a, profil):
    """[{piste, titre, …, postes, reste}] : ce que la page montre d'abord."""
    dits = []
    for p in _choisies(a, profil["pistes"]):
        vus = classer.postes(profil, p, a.par, a.tri, a.chercher)
        n = len(p["durees"])
        dits.append({"piste": p["id"], "titre": p["titre"], "ressource": p["ressource"], "source": p["source"], "declare": p["declare"], "unite": p["unite"], "duree": sum(p["durees"]) / n,
                     "cumule": p["cumule"], "postes": vus[:a.nombre], "autres": max(0, len(vus) - a.nombre), "reste": classer.reste(profil, p)})  # fmt: skip
    return dits


def _arbre(profil, piste):
    """L'arbre des appels en texte, les plus gros d'abord, sans ce qui pèse moins de `PART_MIN`."""
    propre = [sum(x) for x in zip(*piste["propre"], strict=True)]
    totaux, tout, fils = classer.totaux(piste["parents"], propre), classer.base(piste), {}
    for k, parent in enumerate(piste["parents"][1:], 1):
        fils.setdefault(parent, []).append(k)
    a_dire = [(k, 0) for k in sorted(fils.get(0, ()), key=lambda k: totaux[k])]
    while a_dire:
        k, rang = a_dire.pop()
        if totaux[k] / tout < PART_MIN:
            continue
        yield f"  {classer.part(totaux[k] / tout):>9}  {'  ' * min(rang, 30)}{profils.nom_de(profil, piste['noms'][k]).nom}"
        a_dire += [(x, rang + 1) for x in sorted(fils.get(k, ()), key=lambda x: totaux[x])]


def _ou(x):
    return " · ".join(y for y in (x["famille"], f"{x['fichier']}:{x['ligne']}" if x["ligne"] and x["fichier"] else x["fichier"]) if y)


def _montrer(a, profil, classement):
    lignes = [f"Où part le temps : {profils.en_clair(profil)}"]
    for c in classement:
        piste, dire = next(p for p in profil["pistes"] if p["id"] == c["piste"]), lambda v, u=c["unite"]: classer.dire(v, u)  # noqa: E731
        quoi = "déclaré, pas mesuré" if c["declare"] else c["source"]
        sur = "" if not c["duree"] or c["unite"] != profils.TEMPS else f", sur {dire(c['duree'])} par passage"
        lignes += ["", f"{c['titre']} ({quoi}{sur})"]
        memoire = c["unite"] == profils.OCTETS
        for rang, x in enumerate(c["postes"], 1):
            valeur = f"{classer.part(x['part']):>8}{dire(x['propre']):>11}"
            if not memoire:
                valeur += f"{classer.part(x['part_total']):>10}{dire(x['total']):>11}"
            if a.tri == "image":
                valeur += f"{dire(x['image']):>11} par image"
            elif x["appels"] is not None:
                valeur += f"{round(x['appels']):>9} ×"
            lignes.append(f"  {rang:>3} {valeur}  {x['nom']}" + (f"   {ou}" if (ou := _ou(x)) else ""))
        if c["postes"] and not memoire:
            lignes.insert(-len(c["postes"]), "      " + f"{'propre':>8}{'':>9}{'total':>10}")
        lignes += [f"      {classer.part(x['part']):>8}{dire(x['propre']):>11}  {x['nom']}" for x in c["reste"]]
        if not c["postes"]:
            lignes.append("  Aucun poste de ce nom." if a.chercher else "  Rien n'y est nommé.")
        if c["autres"]:
            lignes.append(f"      et {c['autres']} autre{'s' if c['autres'] > 1 else ''} (--nombre)")
        if a.arbre:
            lignes += ["  Les appels, temps total :", *_arbre(profil, piste)]
    if not a.piste and profil["absents"]:
        lignes += ["", "Absent :", *(f"  {x['titre']} : {x['raison']}" for x in profil["absents"])]
    lignes += ["", *(f"Attention : {x}." for x in profil["avertissements"])]
    if profil["cout"]:
        lignes.append(f"Profiler a coûté {classer.metriques.dire(profil['cout']['valeur'], '', 2)} {profil['cout']['unite']}.")
    return [*lignes, "Un profil ralentit ce qu'il regarde : il dit où part le temps, pas à quelle vitesse va le logiciel.", f"Profil {profil['id']}"]


def _rendre(a, profil):
    classer.verifier(a.par, a.tri)
    classement = _classement(a, profil)
    _sortir(a, {"classement": classement, "profil": {**{k: profil[k] for k in ("id", "t", "origine", "cible", "scenario", "etiquette", "version", "protocole", "conditions", "avertissements", "cout", "absents")}}},
            _montrer(a, profil, classement))  # fmt: skip
    return FAIT


def cmd_faire(a):
    classer.verifier(a.par, a.tri)
    cible, scenario = cibles.choisir(a.cible, a.scenario)
    protocole = cibles.protocole(scenario, a.duree, a.passages)

    def suivre(etat):
        if not a.json and etat["etape"] == "passage" and etat["etat"] == "en_cours":
            commun.dire(f"passage {etat['passage']} sur {protocole['passages']}")

    if cible.genre == PAGE:
        if a.comparer:
            deux = demande.confronter(a, cible, scenario, protocole)
            return _confronter(a, *deux) if deux else demande.PROPRIETAIRE
        profil = demande.mesurer(a, cible, scenario, protocole, profil=True)
        if profil is None:
            return demande.PROPRIETAIRE
    elif a.main:
        raise RuntimeError("--main ne vaut que pour une page : un programme se profile tel qu'il tourne, une commande dans le dossier d'où tu appelles")
    else:
        try:
            with commun.sortie_reservee():
                profil = programme.mesurer(cible, scenario, protocole, a.etiquette, suivre, faire=profiler.faire)
        except programme.Arretee as exc:
            raise RuntimeError(str(exc)) from None
        if a.comparer:
            return _confronter(a, profils.trouver("precedent", profil), profil)
    return _rendre(a, profil)


def cmd_voir(a):
    return _rendre(a, profils.trouver(a.profil))


# ── Deux profils ───────────────────────────────────────────────────────────────────────────────


def _confronter(a, avant, apres):
    classer.verifier(a.par, "propre")
    dit = classer.comparaison(avant, apres, a.par)
    tete = [f"avant : {profils.en_clair(avant)}", f"après : {profils.en_clair(apres)}"]
    if not dit["comparable"]:
        _sortir(a, dit, [*tete, f"Ces deux profils ne se comparent pas : {', '.join(dit['obstacles'])}."])
        return INCOMPARABLES
    dit["pistes"], lignes = _choisies(a, dit["pistes"]), tete
    mot = a.chercher.strip().lower()
    for p in dit["pistes"]:
        dire = (lambda v: classer.dire(v, profils.OCTETS)) if p["unite"] == profils.OCTETS else classer.part
        lus = [x for x in p["lignes"] if mot in f"{x['nom']} {x['fichier']}".lower()]
        rang = {comparer.MOINS_BIEN: 0, comparer.MIEUX: 1}
        p["lignes"] = sorted(lus, key=lambda x: rang.get(x["verdict"], 2))[:a.nombre]  # le tri garde l'ordre des écarts
        lignes += ["", f"{p['titre']}{' (déclaré, pas mesuré)' if p['declare'] else ''}, " + ("octets" if p["unite"] == profils.OCTETS else "temps propre en part du temps écoulé")]
        for x in p["lignes"]:
            quoi = "nouveau, " if x["neuf"] else "disparu, " if x["disparu"] else ""
            pourquoi = f" : {x['raison']}" if x["verdict"] == comparer.SANS_AVIS else ""
            lignes.append(f"  {dire(x['avant']):>9} → {dire(x['apres']):<9}  {quoi}{VERDICTS[x['verdict']]:<24} {x['nom']}{'   ' + x['fichier'] if x['fichier'] else ''}{pourquoi}")
        if not p["lignes"]:
            lignes.append("  Aucun poste de ce nom.")
    lignes += ["", *(f"À garder en tête : {x}." for x in dit["reserves"])]
    pire = any(x["verdict"] == comparer.MOINS_BIEN for p in dit["pistes"] for x in p["lignes"])
    lignes.append("Verdict : au moins un poste a grossi." if pire else "Verdict : aucun poste n'a nettement grossi.")
    _sortir(a, {"verdict": "moins_bien" if pire else "rien_de_moins_bien", **dit}, lignes)
    return MOINS_BIEN if pire else FAIT


def cmd_comparer(a):
    apres = profils.trouver(a.apres)
    return _confronter(a, profils.trouver(a.avant, contre=apres), apres)


# ── Ce qui est gardé ───────────────────────────────────────────────────────────────────────────


def cmd_importer(a):
    if a.borne:  # lancé par la page (lab/routes_profil.py) : un fichier fait pour nuire n'emporte que ce programme
        resource.setrlimit(resource.RLIMIT_AS, (importer.MEMOIRE_MAX, importer.MEMOIRE_MAX))
    cible, scenario = cibles.choisir(a.cible, a.scenario) if a.cible else (None, None)
    try:
        profil = importer.importer(a.fichier, cible, scenario, a.etiquette)
    except MemoryError:
        raise RuntimeError("ce fichier est trop gros pour être lu : enregistre moins longtemps") from None
    return _rendre(a, profil)


def cmd_liste(a):
    vus = profils.liste(a.cible)
    _sortir(a, {"profils": vus}, [f"{p['id']}  {profils.en_clair({**p, 'conditions': {'nom': p['nom']}})}" for p in vus] or ["Aucun profil."])


def cmd_effacer(a):
    profil = profils.trouver(a.profil)
    profils.effacer(profil["id"])
    _sortir(a, {"efface": profil["id"]}, [f"Effacé : {profils.en_clair(profil)}"])


class _Analyseur(argparse.ArgumentParser):
    def parse_args(self, argv=None, namespace=None):
        """Un premier mot qui n'est pas un geste est une cible : `profil app` vaut `profil faire app`."""
        argv = list(sys.argv[1:] if argv is None else argv)
        return super().parse_args(["faire", *argv] if argv and argv[0] not in (*GESTES, "-h", "--help") else argv, namespace)


def analyser():
    p = _Analyseur(prog=commun.nommer("atboard lab profil"), description="Où part ce que consomme le logiciel : le classement des plus gros postes, puis l'arbre des appels (docs/lab.md).",
                   epilog=f"« {reglages.NOM} lab profil <cible> » fait un profil et montre son classement. Un profil se nomme par son identifiant, « dernier » ou « precedent ».")  # fmt: skip
    sous = p.add_subparsers(dest="geste", metavar="<cible> ou <geste>", parser_class=argparse.ArgumentParser)

    def geste(nom, fonction, aide, lecture=True):
        s = sous.add_parser(nom, help=aide, description=aide)
        s.add_argument("--json", action="store_true")
        s.set_defaults(faire=fonction, piste="", par="nom", tri="propre", chercher="", nombre=classer.DIX, arbre=False)
        if lecture:
            s.add_argument("--piste", help="une seule : son identifiant, son titre, ou une ressource (processeur, carte_graphique, memoire, projet)")
            s.add_argument("--par", choices=GROUPES, help="regrouper : la famille que le projet nomme, le fichier, le module (son dossier), la bibliothèque")
            s.add_argument("--chercher", help="ne garder que les postes dont le nom, la famille ou le fichier contient ce mot")
            s.add_argument("--nombre", type=int, help=f"combien de postes par piste ({classer.DIX})")
        if lecture and nom != "comparer":
            s.add_argument("--tri", choices=classer.TRIS, help=", ".join(TITRES_TRI.values()))
            s.add_argument("--arbre", action="store_true", help="aussi les appels, en retrait")
        return s

    s = geste("faire", cmd_faire, "profile une cible et montre son classement ; celle d'une page attend que le propriétaire ouvre l'app (code 3)")
    s.add_argument("cible")
    s.add_argument("--scenario", default="", help="sans lui, le premier qui vaut pour la cible")
    s.add_argument("--duree", type=int, default=0, help=f"secondes par passage, de {cibles.DUREE_MIN} à {cibles.DUREE_MAX}")
    s.add_argument("--passages", type=int, default=0, help=f"au plus {cibles.PASSAGES_MAX}")
    s.add_argument("--etiquette", default="", help="ce que tu veux retrouver : « avant », « sans le cache »")
    s.add_argument("--attendre", type=int, default=0, help="une page : combien de secondes attendre le profil")
    s.add_argument("--main", action="store_true", help=f"une page, depuis une tâche : profile {reglages.BRANCHE} au lieu du commit de la tâche")
    s.add_argument("--comparer", action="store_true", help=f"ce qui a grossi : une page, de {reglages.BRANCHE} à la tâche ; un programme, depuis le profil d'avant (codes 0, 5, 6)")
    geste("voir", cmd_voir, "un profil déjà fait").add_argument("profil", nargs="?", default="dernier")
    s = geste("comparer", cmd_comparer, "ce qui a grossi et ce qui a maigri d'un profil à l'autre (codes 0, 5, 6)")
    s.add_argument("avant", nargs="?", default="precedent")
    s.add_argument("apres", nargs="?", default="dernier")
    s = geste("importer", cmd_importer, "un profil enregistré ailleurs : Chrome (trace, .cpuprofile), Firefox Profiler, perf script, piles repliées ; compressé ou non")
    s.add_argument("fichier")
    s.add_argument("--cible", default="", help="de quoi il parle")
    s.add_argument("--scenario", default="")
    s.add_argument("--etiquette", default="")
    s.add_argument("--borne", action="store_true", help=argparse.SUPPRESS)
    geste("liste", cmd_liste, "les profils gardés, le plus récent en tête", lecture=False).add_argument("--cible", default="")
    geste("effacer", cmd_effacer, "en retire un", lecture=False).add_argument("profil")
    return p
