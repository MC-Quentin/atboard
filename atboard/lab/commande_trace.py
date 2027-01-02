"""`atboard lab trace` : les traces entières de Chrome, qui s'ouvrent dans la page (docs/profileur.md)."""

import argparse
import json
import shutil

from atboard.lab import routes_trace, temoin, traces
from atboard.socle import commun, reglages


def _sortir(a, donnees, lignes):
    print(json.dumps(donnees, ensure_ascii=False) if a.json else "\n".join(lignes))


def _ligne(x):
    return f"{x['id']}  {x['octets'] / 1e6:>5.1f} Mo  {x['nom']}" + ("  INCOMPLÈTE : sa fin manque" if x["coupee"] else "")


def montrer(dit):
    return [_ligne(dit), f"  à ouvrir dans la page : {reglages.ORIGIN}{routes_trace.adresse(dit)}"]


def cmd_liste(a):
    vues = traces.liste()
    _sortir(a, {"traces": vues}, [_ligne(x) for x in vues] or ["Aucune trace."])


def cmd_importer(a):
    ici = traces.neuf()
    try:
        shutil.copyfile(a.fichier, ici)
        dit = traces.ranger(ici, a.nom or a.fichier.rpartition("/")[2], "import")
    except OSError as exc:
        raise RuntimeError(f"{a.fichier} ne se lit pas : {exc.strerror}") from None
    finally:
        traces.jeter(ici)
    _sortir(a, {"trace": dit}, montrer(dit))


def cmd_voir(a):
    dit = traces.trouver(a.trace)
    _sortir(a, {"trace": dit}, montrer(dit))


def cmd_temoin(a):
    dit = temoin.comparer(traces.chemin(traces.trouver(a.trace)["id"]))
    _sortir(a, dit, temoin.en_clair(dit))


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
    geste("temoin", cmd_temoin, "la page témoin : ce que le profil en dit, à côté de ce qu'elle a vraiment fait")
    geste("effacer", cmd_effacer, "retire cette trace")
    return p
