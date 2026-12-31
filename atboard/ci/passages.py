"""Un passage des tests ailleurs que chez GitHub : ce que l'outil en a constaté, pour UN commit et UN lieu.

    attend       il attend son tour, derrière le verrou des traitements lourds
    en_cours     il tourne
    reussi       la commande a fini par 0
    echoue       elle a fini autrement, ou la préparation d'avant elle
    delai        elle n'avait pas fini au bout du temps permis
    arrete       le propriétaire l'a arrêté
    impossible   rien n'a tourné, ou pas jusqu'au bout, sans que le code y soit pour rien : pas de commande, une machine muette, une coupure

L'issue est écrite par le programme qui a lancé la commande (ci/passer.py), d'après son code de sortie ; aucune commande ne permet de la
déclarer. Un fichier par commit, `tests/<commit>.json` dans le dossier d'état, et son journal à côté : un commit neuf n'a donc rien, et ce qu'un
lieu a dit ne vaut pas pour un autre."""

import contextlib
import glob
import os
import re
import time

from atboard.socle import commun, reglages, systeme

ATTEND, EN_COURS, REUSSI, ECHOUE, DELAI, ARRETE, IMPOSSIBLE = ETATS = ("attend", "en_cours", "reussi", "echoue", "delai", "arrete", "impossible")
VIVANTS = (ATTEND, EN_COURS)
SHA = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
GARDES = 100  # passages gardés, avec leur journal
PARTIR = 90  # secondes laissées à son unité pour s'annoncer


def dossier():
    return f"{reglages.STATE}/{reglages.A_PART}/tests"


def _fichier(sha):
    return f"{dossier()}/{sha}.json"


def journal(sha):
    return f"{dossier()}/{sha}.log"


def _coupe(vu):
    """Son programme n'est plus là, et n'a rien dit de la fin : la machine a redémarré, ou il a été tué."""
    if vu.get("pid"):
        return systeme.depart(vu["pid"]) != vu.get("depart")
    return time.time() - (vu.get("demande") or 0) > PARTIR


def lire(sha):
    """Le dernier passage de ce commit, où qu'il ait eu lieu ; vide : aucun."""
    if not SHA.fullmatch(sha or ""):
        return {}
    vu = commun.lire_json(_fichier(sha))
    if vu.get("etat") not in ETATS:
        return {}
    return {**vu, "etat": IMPOSSIBLE, "dit": "le passage a été coupé avant la fin"} if vu["etat"] in VIVANTS and _coupe(vu) else vu


def de(sha, lieu):
    """Celui de ce commit à ce lieu ; vide : aucun."""
    vu = lire(sha)
    return vu if vu.get("lieu") == lieu else {}


@contextlib.contextmanager
def _seul():
    os.makedirs(dossier(), mode=0o700, exist_ok=True)
    with commun.verrou(dossier()):
        yield


def ouvrir(sha, **faits):
    """Un nouveau passage, qui remplace le précédent de ce commit. ValueError : il y en a déjà un en route."""
    if not SHA.fullmatch(sha or ""):
        raise ValueError("commit inconnu")
    with _seul():
        if lire(sha).get("etat") in VIVANTS:
            raise ValueError("les tests de cette version tournent déjà")
        commun.ecrire_json(_fichier(sha), {"etat": ATTEND, "sha": sha, "demande": time.time(), **faits}, mode=0o600)
        with contextlib.suppress(FileNotFoundError):
            os.unlink(journal(sha))
        for vieux in sorted(glob.glob(f"{dossier()}/*.json"), key=os.path.getmtime)[:-GARDES]:
            for chemin in (vieux, f"{vieux.removesuffix('.json')}.log"):
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(chemin)


def noter(sha, **faits):
    """Ce qu'on vient d'apprendre de lui. Une issue déjà écrite ne se réécrit pas : arrêté reste arrêté."""
    with _seul():
        vu = commun.lire_json(_fichier(sha))
        if vu.get("etat") in VIVANTS:
            commun.ecrire_json(_fichier(sha), {**vu, **faits}, mode=0o600)


def lire_journal(sha, limite=200_000):
    """La fin de son journal : c'est là que se lit un échec."""
    try:
        with open(journal(sha), "rb") as f:
            taille = f.seek(0, os.SEEK_END)
            f.seek(max(0, taille - limite))
            texte = f.read().decode(errors="replace")
    except OSError:
        return ""
    return texte if taille <= limite else "[…]\n" + texte.partition("\n")[2]


def en_route():
    """Ceux qui attendent ou tournent."""
    noms = (os.path.basename(chemin).removesuffix(".json") for chemin in glob.glob(f"{dossier()}/*.json"))
    return [vu for vu in map(lire, noms) if vu.get("etat") in VIVANTS]
