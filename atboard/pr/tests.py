"""Les tests d'une PR là où le propriétaire les fait passer, quand ce n'est pas chez GitHub : les lancer, les arrêter, les tenir à jour.

Une PR prête dont le lieu n'est pas GitHub les lance seule : quand il la valide, quand son agent attend sa CI, sinon au tour du suivi
(pr/suivi.py). Une fois par commit : ce qui n'a pas pu tourner se relance d'un geste. Jamais pour la PR d'un fork, vérifié ici et de nouveau dans
l'unité, sur ce que GitHub dit à l'instant ; et toujours pour la tête exacte de la PR, pas pour sa fusion avec main.

    atboard tests <N° de PR>               où passent ses tests, et ce qu'ils ont dit de sa version
    atboard tests <N° de PR> --lancer      les lance (de nouveau) là où le propriétaire a choisi
    atboard tests <N° de PR> --arreter     arrête ceux qui tournent
    atboard tests <N° de PR> --journal     ce que la commande a écrit"""

import contextlib
import datetime
import os
import signal
import subprocess
import sys
import time
import zoneinfo

from atboard.ci import commande, lieux, machines, passages, passer
from atboard.pr import github
from atboard.socle import commun, depot, reglages, systeme

CHAMPS = "number,state,isDraft,headRefOid,headRefName,baseRefName,isCrossRepository,title,url"
SANS_COMMANDE = "le projet ne dit pas quelle commande lance ses tests"


def etat(pr):
    """Le passage de cette version là où ses tests doivent passer ; vide : aucun, ou c'est chez GitHub."""
    lieu = lieux.de(pr)
    return {} if lieu == lieux.GITHUB else passages.de(pr.get("headRefOid"), lieu)


def nom(pr):
    """Le contrôle que c'est, sous un nom qui n'est celui d'aucun contrôle de GitHub : « Tests, cette machine »."""
    return f"Tests, {lieux.nom(lieux.de(pr))}"


def _quand(t):
    zone = None
    with contextlib.suppress(ValueError, OSError, KeyError):  # le fuseau réglé, sinon l'heure de la machine
        zone = zoneinfo.ZoneInfo(reglages.FUSEAU) if reglages.FUSEAU else None
    return datetime.datetime.fromtimestamp(t, zone).strftime("%d/%m à %H:%M")


def detail(pr):
    """Où, quand et avec quelle commande ils ont tourné, et ce qu'ils en ont dit ; vide : aucun passage de cette version."""
    vu = etat(pr)
    if not vu:
        return ""
    quand = _quand(vu.get("fin") or vu.get("debut") or vu["demande"])
    return " ; ".join(x for x in (f"{MOTS[vu['etat']]} sur {lieux.nom(vu['lieu'])}, le {quand}", vu.get("dit"), vu.get("commande") and f"commande : {vu['commande']}") if x)


def a_corriger(pr):
    """Ce que doit en savoir l'agent qui les corrigera : son terminal n'a pas de page à ouvrir."""
    return f"{detail(pr)} ; journal : `{commun.commande()} tests {pr['number']} --journal`"


def refus(pr):
    """Pourquoi ces tests ne se lancent pas hors de GitHub, ou None."""
    if pr.get("isCrossRepository"):
        return "cette PR vient d'un fork : son code ne tourne sur aucune de tes machines"
    if pr.get("state") != "OPEN":
        return "cette PR n'est plus ouverte"
    return "ses tests passent chez GitHub" if lieux.de(pr) == lieux.GITHUB else None


def lancer(pr):
    """Lance ceux de la tête de cette PR. ValueError : pourquoi pas ; ce qui manque au projet se note aussi, pour que sa carte le dise."""
    if reglages.ESSAI:
        raise ValueError("cette page est à l'essai : les tests se lancent depuis celle qui est installée")
    if non := refus(pr):
        raise ValueError(non)
    sha, lieu = pr["headRefOid"], lieux.de(pr)
    passages.ouvrir(sha, pr=pr["number"], lieu=lieu)
    try:
        if not commande.connue():
            raise ValueError(SANS_COMMANDE)
        passer.demarrer(sha, "tests-passer", str(pr["number"]), sha)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        passages.noter(sha, etat=passages.IMPOSSIBLE, dit=str(exc)[-300:], fin=time.time())
        raise ValueError(str(exc)[-300:]) from None


def arreter(sha, dit="arrêtés par le propriétaire"):
    """Vrai s'il y avait quelque chose à arrêter. L'issue d'abord : ce que l'unité dirait de sa propre fin ne compte plus."""
    if passages.lire(sha).get("etat") not in passages.VIVANTS:
        return False
    passages.noter(sha, etat=passages.ARRETE, dit=dit, fin=time.time())
    passer.couper(sha)
    return True


def tenir(prs, lues=None):
    """Un tour : ceux d'une version dépassée s'arrêtent, ceux d'une PR prête qui n'en a pas partent. `lues` : quand ces PR ont été demandées à
    GitHub ; un passage parti depuis porte peut-être sur une version qu'elles ne connaissent pas. Rend les n° des PR lancées."""
    lues = lues or time.time()
    ouvertes = {pr["number"]: pr for pr in prs if pr["state"] == "OPEN"}
    for vu in passages.en_route():
        pr = ouvertes.get(vu.get("pr"))
        if pr and pr["headRefOid"] != vu["sha"] and vu["demande"] < lues:
            arreter(vu["sha"], "une version plus récente est arrivée")
    lancees = []
    for n, pr in ouvertes.items():
        if not pr["isDraft"] and not refus(pr) and not etat(pr):
            with contextlib.suppress(ValueError):  # noté : la carte le dit
                lancer(pr)
                lancees.append(n)
    return lancees


def relire(numero):
    """La PR telle que GitHub la connaît à l'instant ; ValueError s'il ne répond pas."""
    pr = depot.gh("pr", "view", str(numero), *depot.depot_gh(), "--json", CHAMPS, timeout=40)
    if not isinstance(pr, dict):
        raise ValueError("GitHub ne répond pas : rien ne dit que c'est toujours la version de cette PR")
    return pr


def _faire(numero, sha, lieu):
    """Ce que rend le passage de cette version ; ValueError : pourquoi rien n'a tourné."""
    pr = relire(numero)
    if non := refus(pr):
        raise ValueError(non)
    if pr["headRefOid"] != sha or not github.fetch_pr_head(pr):
        raise ValueError("une version plus récente est arrivée" if pr["headRefOid"] != sha else "cette version n'est pas dans le dépôt de la machine")
    voulue = commande.pour(sha, github.pr_files(sha))
    if not voulue.commande:
        raise ValueError(SANS_COMMANDE)
    passages.noter(sha, commande=commande.en_mots(voulue.commande), preparer=commande.en_mots(voulue.preparer))
    if lieu.startswith(lieux.JUMELEE):  # sinon ils tourneraient ici, où le propriétaire n'a pas dit de les faire passer
        raise ValueError("rien ne s'exécute encore sur une machine jumelée")
    if lieu.startswith(lieux.MACHINE):
        return machines.passer_sur(lieu.removeprefix(lieux.MACHINE), sha, voulue)
    return passer.ici(sha, voulue, f"tests : PR #{int(numero)}")


def cmd_tests_passer(argv):
    """L'unité d'un passage : `atboard tests-passer <n° de PR> <commit>`. Ne fait que celui que `lancer` a ouvert, une fois."""
    if len(argv) != 2 or not argv[0].isdigit() or not passages.SHA.fullmatch(argv[1]):
        commun.die("usage : atboard tests-passer <N° de PR> <commit>")
    numero, sha = argv
    vu = passages.lire(sha)
    if vu.get("etat") != passages.ATTEND or vu.get("pid"):
        commun.die("aucun passage n'attend pour cette version", 1)
    passages.noter(sha, pid=os.getpid(), depart=systeme.depart(os.getpid()))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        rendu = _faire(numero, sha, vu["lieu"])
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        rendu = {"etat": passages.IMPOSSIBLE, "dit": (str(exc) or type(exc).__name__)[-300:], "fin": time.time()}
    except SystemExit:
        passages.noter(sha, etat=passages.IMPOSSIBLE, dit="coupés avant la fin", fin=time.time())
        raise
    passages.noter(sha, **rendu)
    return 0


MOTS = {passages.ATTEND: "attendent leur tour", passages.EN_COURS: "tournent", passages.REUSSI: "ont réussi", passages.ECHOUE: "ont échoué",
        passages.DELAI: "ont été arrêtés", passages.ARRETE: "ont été arrêtés", passages.IMPOSSIBLE: "n'ont pas tourné"}  # fmt: skip


def montrer(pr):
    """Ce que la page en montre : le lieu, s'il est à cette PR seule, et le passage de sa version."""
    vu = etat(pr)
    return {"lieu": lieux.de(pr), "propre": lieux.propre(pr["number"]), **{k: vu[k] for k in ("etat", "dit", "demande", "debut", "fin", "phase", "commande", "code") if k in vu}}


def en_mots(pr):
    """Une phrase sur les tests de cette version, là où ils passent."""
    lieu, vu = lieux.de(pr), etat(pr)
    if lieu == lieux.GITHUB:
        return "ses tests passent chez GitHub"
    ou = f"sur {lieux.nom(lieu)}"
    if not vu:
        return f"ses tests passent {ou} ; aucun n'a encore tourné sur cette version"
    return f"les tests de cette version {MOTS[vu['etat']]} {ou}" + (f" : {vu['dit']}" if vu.get("dit") else "") + (f" (`{vu['commande']}`)" if vu.get("commande") else "")


def cmd_tests(argv):
    numero, geste = argv[0].lstrip("#") if argv else "", argv[1] if len(argv) > 1 else ""
    if not numero.isdigit() or len(argv) > 2 or geste not in ("", "--lancer", "--arreter", "--journal"):
        commun.die(f"usage : {commun.commande()} tests <N° de PR> [--lancer | --arreter | --journal]")
    try:
        pr = relire(int(numero))
        if geste == "--lancer":
            lancer(pr)
            print(f"PR #{numero} : les tests partent sur {lieux.nom(lieux.de(pr))}.")
            return 0
    except ValueError as exc:
        commun.die(f"PR #{numero} : {exc}", 1)
    if geste == "--arreter":
        print(f"PR #{numero} : {'tests arrêtés' if arreter(pr['headRefOid']) else 'rien ne tournait'}.")
        return 0
    if geste == "--journal":
        sys.stdout.write(passages.lire_journal(pr["headRefOid"], 10 << 20) or "aucun journal pour cette version\n")
        return 0
    vu = etat(pr)
    print(f"PR #{numero} : {en_mots(pr)}.")
    return 0 if vu.get("etat") in (passages.REUSSI, *passages.VIVANTS) or not vu else 1
