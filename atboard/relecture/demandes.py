"""Les relectures demandées par le propriétaire, une par tour, et où en est chacune."""

import datetime as dt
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
        for l in pr.get("labels") or []:
            if l["name"].startswith("relire:") and l["name"][7:] in reglages.RELECTEURS:
                out[pr["number"]] = l["name"][7:]
    return out


def demande_traitee(n, relecteur):
    try:
        os.unlink(f"{reglages.DEMANDES}/{n}.json")
    except OSError:
        pass
    if not annonces.ESSAI:
        commun.sh("gh", "pr", "edit", str(n), *depot.depot_gh(), "--remove-label", f"relire:{relecteur}", check=False)


def relectures(prs, suivi):
    """Au plus une relecture demandée par tour ; un relecteur dont le quota est épuisé attend sa remise à zéro."""
    voulues = demandes(prs)
    if not voulues:
        return
    pauses = commun.lire_json(reglages.PAUSES)
    now = time.time()
    for pr in prs:
        n = pr["number"]
        relecteur = voulues.get(n)
        if not relecteur or relecteur in reglages.RELECTEURS and pauses.get(relecteur, 0) > now:
            continue
        try:
            if relecteur not in reglages.RELECTEURS:
                raise RuntimeError("ce compte n'est plus de l'installation : demande-la à un autre")
            etape(n, "en_cours", relecteur=relecteur)
            passe.relire(pr, relecteur)
            demande_traitee(n, relecteur)
            etape(n)
        except relecteurs.QuotaEpuise as exc:
            etape(n, "attente", relecteur=relecteur, jusqu_a=int(exc.jusqu_a))
            pauses[relecteur] = exc.jusqu_a
            commun.ecrire_json(reglages.PAUSES, pauses)
            annonces.dire("alertes", f"Relecture de la PR #{n} en attente : {exc} ; reprise seule vers {heure(exc.jusqu_a)} (heure de la machine).")
        except Exception as exc:  # une relecture ratée ne se retente pas en boucle : une alerte, demande retirée
            demande_traitee(n, relecteur)
            etape(n, "echec", relecteur=relecteur, erreur=str(exc)[:300])
            annonces.dire("alertes", f"Relecture de la PR #{n} ({reglages.RELECTEURS.get(relecteur, relecteur)}) impossible : {str(exc)[:400]}")
        return


def demander(n, relecteur):
    """Note la demande, que le suivi prend à son prochain tour ; rend ce qu'on en dit à qui l'a faite."""
    commun.ecrire_json(f"{reglages.DEMANDES}/{n}.json", {"relecteur": relecteur, "quand": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
    pause = commun.lire_json(reglages.PAUSES).get(relecteur, 0)
    attente = f" (quota épuisé : reprise vers {heure(pause)}, heure de la machine)" if pause > time.time() else ""
    return f"Relecture de la PR #{n} par {reglages.RELECTEURS[relecteur]} demandée{attente} : au prochain tour du suivi (3 min au plus)."
