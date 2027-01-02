"""`atboard lab trace` : les profils entiers de Chrome. Ils s'ouvrent dans la page ; ici, un agent y lit les mêmes piles (docs/profileur.md)."""

import argparse
import json
import shutil

from atboard.lab import comparer_traces, fiches, fonctions, lire_trace, routes_trace, temoin, traces
from atboard.socle import commun, reglages


def _sortir(a, donnees, lignes):
    print(json.dumps(donnees, ensure_ascii=False) if a.json else "\n".join(lignes))


def _ligne(x):
    return f"{x['id']}  {x['octets'] / 1e6:>5.1f} Mo  {x['nom']}" + ("  référence" if x["reference"] else "") + ("  INCOMPLÈTE : sa fin manque" if x["coupee"] else "")


def _conditions(x):
    return f"  {' · '.join(fiches.en_clair(x))}"


def montrer(dit):
    return [_ligne(dit), _conditions(dit), f"  à ouvrir dans la page : {reglages.ORIGIN}{routes_trace.adresse(dit)}"]


def cmd_liste(a):
    vues = traces.liste()
    _sortir(a, {"traces": vues}, [ligne for x in vues for ligne in (_ligne(x), _conditions(x))] or ["Aucune trace."])


def cmd_importer(a):
    version, ici = fiches.dite(a.version, libre=True), traces.neuf()
    try:
        shutil.copyfile(a.fichier, ici)
        dit = fiches.ranger(ici, a.nom or a.fichier.rpartition("/")[2], "import", **version)
    except OSError as exc:
        raise RuntimeError(f"{a.fichier} ne se lit pas : {exc.strerror}") from None
    finally:
        traces.jeter(ici)
    _sortir(a, {"trace": dit}, montrer(dit))


def cmd_voir(a):
    dit = traces.trouver(a.trace)
    _sortir(a, {"trace": dit}, montrer(dit))


# ── Où part le temps ───────────────────────────────────────────────────────────────────────────


def _lire(a):
    """(la fiche, la trace lue, les fils voulus)."""
    fiche = traces.trouver(a.trace)
    lu = lire_trace.lire(traces.chemin(fiche["id"]))
    return fiche, lu, fonctions.vues(lu, a.fil, a.de, a.a)


def _rendre(a, fiche, lu, donnees, lignes):
    duree = (lu["fin"] - lu["debut"]) / 1e6
    vu = {"trace": fiche["id"], "nom": fiche["nom"], "coupee": fiche["coupee"], "conditions": {k: fiche[k] for k in traces.CONDITIONS}, "duree": round(duree, 3), "de": a.de or 0, "a": round(duree, 3) if a.a is None else a.a}
    tete = f"{fiche['nom']} ({fiche['id']}), de {vu['de']:g} à {vu['a']:g} s sur {duree:.2f}. Temps en ms, estimés d'après les piles."
    _sortir(a, {**vu, **donnees}, [tete, _conditions(fiche), *(["Attention : trace INCOMPLÈTE, sa fin manque."] if fiche["coupee"] else []), *lignes])


def _du_fil(vue):
    e = vue.entete()
    return f"{e['fil']} : occupé {e['occupe']:.1f} ms sur {e['duree']:.1f}, une pile toutes les {e['pas']:g} ms"


def cmd_fonctions(a):
    fiche, lu, vues = _lire(a)
    faits, lignes = [], []
    for vue in vues:
        lot = fonctions.lourdes(vue, a.tri, a.nombre, a.chercher) if vue.total else []
        faits.append({**vue.entete(), "fonctions": lot})
        lignes += ["", _du_fil(vue), *(["    propre     total"] if lot else ["  rien ici"]), *(f"{x['propre']:>10.1f}{x['total']:>10.1f}  {x['part']:>6.1%}  {x['fonction']}" for x in lot)]
    _rendre(a, fiche, lu, {"fils": faits}, lignes)


def cmd_appels(a):
    fiche, lu, vues = _lire(a)
    nom, faits, lignes = fonctions.trouver(vues, a.fonction), [], []
    for vue in vues:
        if dit := fonctions.autour(vue, nom):
            faits.append({"fil": vue.fil.titre, **dit})
            lignes += ["", f"{vue.fil.titre} : {dit['propre']:.1f} ms en propre, {dit['total']:.1f} en tout"]
            for titre, lot in (("  Appelée par :", dit["appelants"]), ("  Son temps va à :", dit["appeles"])):
                lignes += [titre, *(f"{x['temps']:>10.1f}  {x['part']:>6.1%}  {x['fonction']}" for x in lot[:a.nombre])]
    _rendre(a, fiche, lu, {"fonction": nom, "fils": faits}, [nom, *lignes])


def cmd_nommes(a):
    fiche, lu, _ = _lire(a)
    lot = fonctions.nommes(lu, a.de, a.a, a.chercher, a.nombre)
    _rendre(a, fiche, lu, {"nommes": lot}, [f"{x['de']:>9.3f} à {x['a']:>8.3f} s  {x['duree']:>9.1f} ms  {x['nom']}" + (f"  ({x['fil']})" if x["fil"] else "") for x in lot] or ["La page n'a rien nommé (docs/modules.md, « Nommer ce qui prend du temps »)."])


def comparer(avant, apres, **options):
    """(ce qui se compte entre ces deux traces, ce qui s'en lit). `avant`, `apres` : leurs fiches."""
    if avant["id"] == apres["id"]:
        raise RuntimeError("c'est deux fois la même trace")
    lues = [lire_trace.lire(traces.chemin(x["id"])) for x in (avant, apres)]
    dit = comparer_traces.comparer(avant, lues[0], apres, lues[1], **options)
    entier = {"avant": avant, "apres": apres, "ecarts": comparer_traces.annonces(dit), **dit, "ouvrir": f"{reglages.ORIGIN}{routes_trace.adresse_de_deux(avant, apres)}"}
    return entier, [*comparer_traces.en_clair(dit, avant, apres), f"Les deux, et leur différence, dans la page : {entier['ouvrir']}"]


def cmd_comparer(a):
    _sortir(a, *comparer(traces.trouver(a.avant), traces.trouver(a.apres), fil=a.fil, tri=a.tri, combien=a.nombre, cherche=a.chercher))


def cmd_temoin(a):
    dit = temoin.comparer(traces.chemin(traces.trouver(a.trace)["id"]))
    _sortir(a, dit, temoin.en_clair(dit))


def cmd_reference(a):
    dit = traces.garder(traces.trouver(a.trace)["id"], not a.retirer)
    _sortir(a, {"trace": dit}, montrer(dit))


def cmd_effacer(a):
    traces.effacer(traces.trouver(a.trace)["id"])
    _sortir(a, {"etat": "fait"}, ["Effacée."])


def analyser():
    p = argparse.ArgumentParser(prog=commun.nommer("atboard lab trace"), description="Les traces entières de Chrome (docs/profileur.md).")
    sous = p.add_subparsers(dest="geste", metavar="<geste>")

    def geste(nom, fonction, aide, trace=True):
        s = sous.add_parser(nom, help=aide, description=aide)
        s.add_argument("--json", action="store_true")
        s.set_defaults(faire=fonction)
        if trace:
            s.add_argument("trace", nargs="?", default="dernier")
        return s

    geste("liste", cmd_liste, "celles qui sont gardées, la plus récente en tête", trace=False)
    geste("voir", cmd_voir, "une trace, et où l'ouvrir")
    s = geste("importer", cmd_importer, "une trace que l'onglet Performances de Chrome a enregistrée (.json, .json.gz)", trace=False)
    s.add_argument("fichier")
    s.add_argument("--nom", default="")
    s.add_argument("--version", default=reglages.BRANCHE, help=f"celle qui a été enregistrée : {reglages.BRANCHE} si on ne dit rien, une tâche, une PR, une branche, un commit, ou « {fiches.INCONNUE} »")
    s = geste("reference", cmd_reference, "la garde : elle ne s'effacera pas pour faire de la place, et « reference » la désigne")
    s.add_argument("--retirer", action="store_true", help="elle redevient comme les autres")

    def analyse(nom, fonction, aide, avant=()):
        s = sous.add_parser(nom, help=aide, description=aide)
        for x in avant:
            s.add_argument(x)
        s.add_argument("trace", nargs="?", default="dernier")
        s.add_argument("--json", action="store_true")
        s.add_argument("--fil", default="", help="un seul fil : « principal », « worker 2 »")
        s.add_argument("--de", type=float, metavar="S", help="à partir de cet instant, en secondes depuis le début")
        s.add_argument("--a", type=float, metavar="S", help="jusqu'à cet instant")
        s.add_argument("--nombre", type=int, default=20, help="lignes par fil")
        s.set_defaults(faire=fonction)
        return s

    s = analyse("fonctions", cmd_fonctions, "les fonctions les plus lourdes, fil par fil : temps propre, et temps total avec ce qu'elles appellent")
    s.add_argument("--tri", choices=("propre", "total"), default="propre")
    s.add_argument("--chercher", default="", help="celles dont le nom ou le fichier contient ce mot")
    analyse("appels", cmd_appels, "qui appelle cette fonction, et où va son temps", ("fonction",))
    s = analyse("nommes", cmd_nommes, "les intervalles que l'app a nommés, et quand : de quoi choisir --de et --a")
    s.add_argument("--chercher", default="", help="ceux dont le nom contient ce mot")
    s = geste("comparer", cmd_comparer, "deux traces, fonction par fonction et fil par fil : ce qui sort du bruit, et ce qui diffère dans leurs conditions", trace=False)
    for x in ("avant", "apres"):
        s.add_argument(x, help="une trace, « dernier » ou « reference »")
    s.add_argument("--fil", default="", help="un seul fil : « principal », « worker 2 »")
    s.add_argument("--tri", choices=comparer_traces.TRIS, default="propre")
    s.add_argument("--nombre", type=int, default=20, help="lignes par fil")
    s.add_argument("--chercher", default="", help="celles dont le nom ou le fichier contient ce mot")
    geste("temoin", cmd_temoin, "la page témoin : ce que le profil en dit, à côté de ce qu'elle a vraiment fait")
    geste("effacer", cmd_effacer, "retire cette trace")
    return p
