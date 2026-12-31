"""Les relectures demandées par le propriétaire, une à la fois, et où en est chacune.

Le suivi des PR fait partir la suivante dans une unité à elle (`atboard relecture-demandee`, pr/suivi.py) : elle dure jusqu'à une
demi-heure. Une demande s'écrit dans `<n° de PR>.json` et n'en part qu'une fois faite, ou ratée. Machine redémarrée, unité tuée : le tour
suivant la reprend. `debuts`, l'heure de chaque départ, empêche alors de la jouer deux fois : la relecture gardée depuis est la sienne.

Une étiquette que GitHub refuse de retirer se note dans `<n° de PR>.faites.json`, relecture faite : elle ne compte plus, sans quoi elle en
serait une neuve à chaque tour. Le suivi retente son retrait (`nettoyer`). La page et la commande, elles, redemandent quand on veut.

`corriges`, dans une demande : ne vérifier que les corrections de la dernière relecture (verification.py)."""

import contextlib
import datetime as dt
import fcntl
import os
import subprocess
import time

from atboard.discord import annonces
from atboard.relecture import passe, relecteurs, verification
from atboard.socle import commun, depot, reglages


def etape(n, etat=None, **details):
    """Où en est la relecture demandée (en_cours, attente, echec), pour la page des versions ; None : plus rien à dire."""
    path = f"{reglages.RELECTURE}/{n}.etat.json"
    if annonces.ESSAI:
        return
    if etat:
        commun.ecrire_json(path, {"etat": etat, "quand": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), **details})
    elif os.path.exists(path):
        os.unlink(path)


def heure(t):
    """« 18:05 » à l'horloge de la machine : c'est elle que lit qui attend une reprise."""
    return dt.datetime.fromtimestamp(t).strftime("%H:%M")


CHAMPS = "number,state,title,body,url,headRefName,headRefOid,labels"
DEPARTS = 2  # une relecture deux fois interrompue (mémoire, durée) le serait encore : elle échoue en le disant, sans user le quota


def demandes(prs):
    """{n° de PR: relecteur} : fichiers de demande (`atboard relire`) et étiquettes relire:<relecteur> (posées depuis GitHub).
    Un relecteur : une clé de `reglages.RELECTEURS` (« codex », ou le nom d'un compte). Celui d'un fichier peut être parti depuis : la
    page montre sa demande et n'en prend pas d'autre, il faut donc y répondre. Une étiquette inconnue est au projet."""
    out = {}
    for pr in prs:
        if pr["state"] != "OPEN":
            continue
        d = commun.lire_json(_fichier(pr["number"]))
        if d.get("relecteur"):
            out[pr["number"]] = d["relecteur"]
        for nom in _etiquettes(pr):  # la demande écrite d'abord : l'étiquette d'un autre relecteur attend son tour
            if pr["number"] not in out and nom in reglages.RELECTEURS and nom not in commun.lire_json(_faites(pr["number"])):
                out[pr["number"]] = nom
    return out


def _etiquettes(pr):
    return [l["name"][7:] for l in pr.get("labels") or [] if l["name"].startswith("relire:")]


def _fichier(n):
    return f"{reglages.DEMANDES}/{n}.json"


def _faites(n):
    """{relecteur: heure} des étiquettes déjà servies, et restées sur la PR."""
    return f"{reglages.DEMANDES}/{n}.faites.json"


def _retirer(chemin):
    with contextlib.suppress(OSError):
        os.unlink(chemin)


@contextlib.contextmanager
def _seul():
    """Une demande se relit et se réécrit d'un seul tenant : celle que le propriétaire refait à cet instant ne s'efface pas avec l'ancienne."""
    os.makedirs(reglages.DEMANDES, exist_ok=True)
    with commun.verrou(reglages.DEMANDES):
        yield


def _remplacer(n, prise, par=None):
    """`par` (None : plus rien) à la place de cette demande-là ; refaite entre-temps, elle reste."""
    with _seul():
        if commun.lire_json(_fichier(n)) == prise:
            commun.ecrire_json(_fichier(n), par) if par else _retirer(_fichier(n))


def _sans_etiquette(n, relecteur):
    """Vrai si GitHub l'a retirée."""
    try:
        commun.sh("gh", "pr", "edit", str(n), *depot.depot_gh(), "--remove-label", f"relire:{relecteur}", timeout=40)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        commun.dire(f"étiquette relire:{relecteur} de la PR #{n} : {type(exc).__name__}, retentée au prochain tour")
        return False
    return True


def demande_traitee(pr, prise):
    """Retire cette demande, `prise` telle qu'elle était au départ : son étiquette si la PR la portait déjà, puis son fichier ; coupée entre
    les deux, elle ne redevient pas une demande neuve. Refaite pendant la relecture, elle reste."""
    if annonces.ESSAI:
        return
    n, relecteur = pr["number"], prise["relecteur"]
    if relecteur in _etiquettes(pr) and not _sans_etiquette(n, relecteur):
        with _seul():
            commun.ecrire_json(_faites(n), {**commun.lire_json(_faites(n)), relecteur: int(time.time())})
    _remplacer(n, prise)


def nettoyer(prs):
    """(le tour du suivi) Les étiquettes déjà servies qui n'avaient pas voulu partir."""
    for pr in prs:
        faites = commun.lire_json(_faites(pr["number"]))
        if not faites:  # le cas ordinaire
            continue
        parties = [qui for qui in faites if pr["state"] != "OPEN" or qui not in _etiquettes(pr) or _sans_etiquette(pr["number"], qui)]
        with _seul():  # relu : une relecture qui finit a pu en noter une autre
            restent = {qui: t for qui, t in commun.lire_json(_faites(pr["number"])).items() if qui not in parties}
            commun.ecrire_json(_faites(pr["number"]), restent) if restent else _retirer(_faites(pr["number"]))


def a_faire(prs):
    """[(PR, relecteur)] des demandes qui peuvent partir : un relecteur dont le quota est épuisé attend sa remise à zéro."""
    voulues, pauses = demandes(prs), commun.lire_json(reglages.PAUSES)
    return [(pr, voulues[pr["number"]]) for pr in prs if pr["number"] in voulues
            and not (voulues[pr["number"]] in reglages.RELECTEURS and pauses.get(voulues[pr["number"]], 0) > time.time())]  # fmt: skip


def suivante(prs):
    """Le numéro de la PR à relire maintenant, ou None. Rien ne s'écrit ici : `prs` a quelques secondes, et l'étiquette qu'elle porte vient
    peut-être d'être retirée, relecture faite. L'unité la relit sur GitHub."""
    return next((pr["number"] for pr, _ in a_faire(prs)), None)


FAITE, COUPEE = "faite", "coupee"


def _partir(n, relecteur):
    """(la demande prise, ce qu'il en est) : None, elle vient d'être marquée d'un départ de plus ; FAITE, sa relecture est déjà là, l'unité a été
    coupée juste après ; COUPEE, elle l'a été trop de fois. Celle d'une étiquette s'écrit ici."""
    with _seul():
        demande = commun.lire_json(_fichier(n)) or _neuve(relecteur)
        faite = commun.lire_json(f"{reglages.RELECTURE}/{n}.json")
        if demande.get("corriges"):
            faite = (faite.get("verifications") or [{}])[-1]
        debuts, relue = demande.get("debuts") or [], commun.epoch(faite.get("date"))
        if debuts and relue and relue >= debuts[-1]:
            return demande, FAITE
        if len(debuts) >= DEPARTS:
            return demande, COUPEE
        demande = {**demande, "debuts": [*debuts, int(time.time())]}
        commun.ecrire_json(_fichier(n), demande)
        return demande, None


def relectures(prs):
    """Au plus une relecture demandée. À l'essai elle tourne pour de vrai, et ne touche à aucune demande."""
    for pr, relecteur in a_faire(prs)[:1]:
        n = pr["number"]
        prise, vu = (_neuve(relecteur), None) if annonces.ESSAI else _partir(n, relecteur)
        relecteur, corriges = prise["relecteur"], bool(prise.get("corriges"))  # il a pu en choisir un autre à l'instant
        try:
            if relecteur not in reglages.RELECTEURS:
                raise RuntimeError("ce compte n'est plus de l'installation : demande-la à un autre")
            if vu == COUPEE:
                raise RuntimeError(f"interrompue {DEPARTS} fois avant sa fin (mémoire, durée ou redémarrage) : redemande-la")
            if vu != FAITE:
                etape(n, "en_cours", relecteur=relecteur, corriges=corriges)
                (verification.verifier if corriges else passe.relire)(pr, relecteur)
            demande_traitee(pr, prise)
            etape(n)
        except relecteurs.QuotaEpuise as exc:
            _remplacer(n, prise, {k: v for k, v in prise.items() if k != "debuts"})  # pas une interruption : elle repartira comme neuve
            etape(n, "attente", relecteur=relecteur, corriges=corriges, jusqu_a=int(exc.jusqu_a))
            commun.ecrire_json(reglages.PAUSES, {**commun.lire_json(reglages.PAUSES), relecteur: exc.jusqu_a})
            annonces.dire("alertes", f"Relecture de la PR #{n} en attente : {exc} ; reprise seule vers {heure(exc.jusqu_a)} (heure de la machine).")
        except Exception as exc:  # une relecture ratée ne se retente pas en boucle : une alerte, demande retirée
            demande_traitee(pr, prise)
            etape(n, "echec", relecteur=relecteur, corriges=corriges, erreur=str(exc)[:300])
            annonces.dire("alertes", f"Relecture de la PR #{n} ({reglages.RELECTEURS.get(relecteur, relecteur)}) impossible : {str(exc)[:400]}")


@contextlib.contextmanager
def une_a_la_fois():
    """Vrai si aucune autre relecture demandée ne tourne : celle de l'unité, ou d'un suivi à l'essai."""
    os.makedirs(reglages.RELECTURE, exist_ok=True)
    with open(f"{reglages.RELECTURE}/.en_cours", "w") as seule:
        try:
            fcntl.flock(seule, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
        else:
            yield True


def cmd_relecture_demandee(argv):
    """<N° de PR>. GitHub muet, ou une relecture déjà en cours : la demande reste, un tour du suivi la refera partir."""
    if len(argv) != 1 or not argv[0].isdigit():
        commun.die(f"usage : {commun.commande()} relecture-demandee <N° de PR>")
    with une_a_la_fois() as libre:
        if not libre:
            commun.die("une relecture est déjà en cours.", 1)
        pr = depot.gh("pr", "view", argv[0], *depot.depot_gh(), "--json", CHAMPS)
        if not pr:
            return 1
        relectures([pr])
    return 0


def _neuve(relecteur, corriges=False):
    return {"relecteur": relecteur, "quand": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), **({"corriges": True} if corriges else {})}


def demander(n, relecteur, corriges=False):
    """Note la demande, que le suivi prend à son prochain tour ; rend ce qu'on en dit à qui l'a faite. `corriges` : les seules corrections."""
    with _seul():
        commun.ecrire_json(_fichier(n), _neuve(relecteur, corriges))
    pause = commun.lire_json(reglages.PAUSES).get(relecteur, 0)
    attente = f" (quota épuisé : reprise vers {heure(pause)}, heure de la machine)" if pause > time.time() else ""
    return f"{'Vérification des corrections' if corriges else 'Relecture'} de la PR #{n} par {reglages.RELECTEURS[relecteur]} demandée{attente} : au prochain tour du suivi (3 min au plus)."
