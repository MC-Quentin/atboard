"""Se mettre à jour sans personne (`[outil] automatique`) : dès qu'une version est publiée, ce que ferait « Mettre à jour ».

Le service de la page regarde tous les quarts d'heure, et passe par le même chemin que le bouton (parametres.py) : la version est clonée à son
étiquette, vérifiée, installée dans une unité à part, et l'ancienne reprend si elle ne démarre pas. Quand le dépôt du projet fixe la
version (`fichier_version`), c'est sa PR qui se prépare seule ; la fusionner reste le geste du propriétaire.

Une version ne se pose qu'une fois sans personne : ratée, elle se retente le lendemain ; posée puis quittée à la main, elle ne revient pas.
Une plus récente, si. Éteint, rien ne tourne."""

import threading
import time

from atboard.outil import fixee, miseajour, nouveaute, projets, version
from atboard.socle import commun, reglages
from atboard.versions import maj_par_pr, parametres

DEPART, RYTHME = 300, 900  # s : après un démarrage, que la page soit bien debout ; puis entre deux regards
APRES_ECHEC = 86400


def _deja(geste, numero):
    """Cette version a déjà eu son tour ici : faite, en route, ou ratée depuis moins d'un jour."""
    vu = geste.dernier() or {}
    if vu.get("version") != numero:
        return vu.get("etat") == "en_cours"
    return vu["etat"] != "echec" or time.time() - (vu.get("t") or 0) < APRES_ECHEC


def _par_une_pr():
    """{version, commit} de la PR à préparer, ou None : elle est déjà là, un agent y travaille, ou une autre personne l'a ouverte."""
    vu = maj_par_pr.constater(nouveaute.versions())
    pr = vu["pr"]
    voulue = vu["etat"] == "possible" or bool(pr) and pr["notre"] and not vu["tache"] and pr["version"] != vu["version"]
    return {"version": vu["version"], "commit": vu["commit"]} if voulue and not _deja(maj_par_pr.GESTE, vu["version"]) else None


def _a_faire():
    if projets.GESTE.en_cours():
        return None
    if fixee.reglee():
        return _par_une_pr()
    vu = nouveaute.constater(frais=True)
    if vu["etat"] != "nouvelle" or _deja(miseajour.GESTE, vu["plus_recente"]):
        return None
    # L'installateur du projet poserait aussi ce que son dépôt a changé depuis : cela attend le geste du propriétaire.
    if reglages.OUTIL_INSTALLE and version.constater()["etat"] != "a_jour":
        return None
    return {"version": vu["plus_recente"]}


def tour():
    """Le numéro de la version partie, ou None."""
    faire = _a_faire()
    if not faire:
        return None
    err = parametres.mettre_a_jour(faire)
    commun.dire(f"mise à jour automatique vers la {faire['version']} : {err or 'partie'}")
    return None if err else faire["version"]


def _veiller():
    time.sleep(DEPART)
    while True:
        try:
            tour()
        except Exception as exc:  # GitHub ou le disque : la page n'y perd rien, et le regard suivant recommence
            commun.dire(f"mise à jour automatique : {type(exc).__name__}")
        time.sleep(RYTHME)


def demarrer():
    if reglages.OUTIL_AUTOMATIQUE and not maj_par_pr.a_l_essai():
        threading.Thread(target=_veiller, daemon=True).start()
