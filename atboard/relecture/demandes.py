"""Les relectures demandées par le propriétaire, une à la fois, et où en est chacune.

Le suivi des PR fait partir la suivante dans une unité à elle (`atboard relecture-demandee`, pr/suivi.py) : elle dure jusqu'à une
demi-heure. Une demande s'écrit dans `<n° de PR>.json` et n'en part qu'une fois faite, ou ratée. Machine redémarrée, unité tuée : le tour
suivant la reprend. `debuts`, l'heure de chaque départ, empêche alors de la jouer deux fois : la relecture gardée depuis est la sienne."""

import contextlib
import datetime as dt
import fcntl
import os
import time

from atboard.discord import annonces
from atboard.relecture import passe, relecteurs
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
        d = commun.lire_json(f"{reglages.DEMANDES}/{pr['number']}.json")
        if d.get("relecteur"):
            out[pr["number"]] = d["relecteur"]
        for l in pr.get("labels") or []:  # la demande écrite d'abord : l'étiquette d'un autre relecteur attend son tour
            if pr["number"] not in out and l["name"].startswith("relire:") and l["name"][7:] in reglages.RELECTEURS:
                out[pr["number"]] = l["name"][7:]
    return out


def _fichier(n):
    return f"{reglages.DEMANDES}/{n}.json"


def _la_meme(n, prise):
    return prise is None or commun.lire_json(_fichier(n)) == prise


def demande_traitee(n, relecteur, prise=None):
    """Retire cette demande : son étiquette, puis son fichier ; coupée entre les deux, elle ne redevient pas une demande neuve. `prise` : telle
    qu'elle était au départ ; refaite pendant la relecture, elle reste."""
    if annonces.ESSAI:
        return
    commun.sh("gh", "pr", "edit", str(n), *depot.depot_gh(), "--remove-label", f"relire:{relecteur}", check=False)
    if _la_meme(n, prise):
        with contextlib.suppress(OSError):
            os.unlink(_fichier(n))


def a_faire(prs):
    """[(PR, relecteur)] des demandes qui peuvent partir : un relecteur dont le quota est épuisé attend sa remise à zéro."""
    voulues, pauses = demandes(prs), commun.lire_json(reglages.PAUSES)
    return [(pr, voulues[pr["number"]]) for pr in prs if pr["number"] in voulues
            and not (voulues[pr["number"]] in reglages.RELECTEURS and pauses.get(voulues[pr["number"]], 0) > time.time())]  # fmt: skip


def suivante(prs):
    """Le numéro de la PR à relire maintenant, ou None. Rien ne s'écrit ici : `prs` a quelques secondes, et l'étiquette qu'elle porte vient
    peut-être d'être retirée, relecture faite. L'unité la relit sur GitHub."""
    return next((pr["number"] for pr, _ in a_faire(prs)), None)


def _partir(n, relecteur):
    """La demande, marquée d'un départ de plus. None : sa relecture est déjà là, l'unité a été coupée juste après."""
    demande = commun.lire_json(_fichier(n)) or _ecrire(n, relecteur)
    debuts, faite = demande.get("debuts") or [], commun.epoch(commun.lire_json(f"{reglages.RELECTURE}/{n}.json").get("date"))
    if debuts and faite and faite >= debuts[-1]:
        return None
    if len(debuts) >= DEPARTS:
        raise RuntimeError(f"interrompue {DEPARTS} fois avant sa fin (mémoire, durée ou redémarrage) : redemande-la")
    demande = {**demande, "debuts": [*debuts, int(time.time())]}
    commun.ecrire_json(_fichier(n), demande)
    return demande


def relectures(prs):
    """Au plus une relecture demandée."""
    for pr, relecteur in a_faire(prs)[:1]:
        n, prise = pr["number"], None
        try:
            if relecteur not in reglages.RELECTEURS:
                raise RuntimeError("ce compte n'est plus de l'installation : demande-la à un autre")
            if not annonces.ESSAI:
                prise = _partir(n, relecteur)
            if prise or annonces.ESSAI:
                etape(n, "en_cours", relecteur=relecteur)
                passe.relire(pr, relecteur)
            demande_traitee(n, relecteur, prise)
            etape(n)
        except relecteurs.QuotaEpuise as exc:
            if prise and _la_meme(n, prise):  # pas une interruption : elle repartira comme neuve
                commun.ecrire_json(_fichier(n), {k: v for k, v in prise.items() if k != "debuts"})
            etape(n, "attente", relecteur=relecteur, jusqu_a=int(exc.jusqu_a))
            commun.ecrire_json(reglages.PAUSES, {**commun.lire_json(reglages.PAUSES), relecteur: exc.jusqu_a})
            annonces.dire("alertes", f"Relecture de la PR #{n} en attente : {exc} ; reprise seule vers {heure(exc.jusqu_a)} (heure de la machine).")
        except Exception as exc:  # une relecture ratée ne se retente pas en boucle : une alerte, demande retirée
            demande_traitee(n, relecteur, prise)
            etape(n, "echec", relecteur=relecteur, erreur=str(exc)[:300])
            annonces.dire("alertes", f"Relecture de la PR #{n} ({reglages.RELECTEURS.get(relecteur, relecteur)}) impossible : {str(exc)[:400]}")


def cmd_relecture_demandee(argv):
    """<N° de PR>. GitHub muet, ou une relecture déjà en cours : la demande reste, un tour du suivi la refera partir."""
    if len(argv) != 1 or not argv[0].isdigit():
        commun.die(f"usage : {commun.commande()} relecture-demandee <N° de PR>")
    os.makedirs(reglages.RELECTURE, exist_ok=True)
    with open(f"{reglages.RELECTURE}/.en_cours", "w") as seule:
        try:
            fcntl.flock(seule, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            commun.die("une relecture est déjà en cours.", 1)
        pr = depot.gh("pr", "view", argv[0], *depot.depot_gh(), "--json", CHAMPS)
        if not pr:
            return 1
        relectures([pr])
    return 0


def _ecrire(n, relecteur):
    demande = {"relecteur": relecteur, "quand": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    commun.ecrire_json(_fichier(n), demande)
    return demande


def demander(n, relecteur):
    """Note la demande, que le suivi prend à son prochain tour ; rend ce qu'on en dit à qui l'a faite."""
    _ecrire(n, relecteur)
    pause = commun.lire_json(reglages.PAUSES).get(relecteur, 0)
    attente = f" (quota épuisé : reprise vers {heure(pause)}, heure de la machine)" if pause > time.time() else ""
    return f"Relecture de la PR #{n} par {reglages.RELECTEURS[relecteur]} demandée{attente} : au prochain tour du suivi (3 min au plus)."
