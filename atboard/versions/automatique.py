"""Se mettre à jour sans personne (`[outil] automatique`) : dès qu'une version est publiée, ce que ferait « Mettre à jour ».

Le service de la page demande chaque minute à GitHub si les étiquettes ont changé (`nouveaute.a_change`, qui ne coûte rien au quota), et ne
regarde vraiment que dans ce cas, juste après avoir publié lui-même (`reveiller`), ou au bout d'un quart d'heure : c'est ce qui rattrape un
regard retenu ou resté sans réponse. Il passe par le même chemin que le bouton (parametres.py) : la version est clonée à son étiquette,
vérifiée, installée dans une unité à part, et l'ancienne reprend si elle ne démarre pas. Quand le dépôt du projet fixe la
version (`fichier_version`), c'est sa PR qui se prépare seule ; la fusionner reste le geste du propriétaire.

Une version ne se pose qu'une fois sans personne : ratée, elle se retente le lendemain ; posée puis quittée à la main, elle ne revient pas.
Une plus récente, si. Éteint, rien ne tourne."""

import threading
import time

from atboard.outil import fixee, miseajour, nouveaute, projets, version
from atboard.socle import commun, reglages
from atboard.versions import maj_par_pr, parametres

DEPART, VEILLE, RYTHME = 300, 60, 900  # s : après un démarrage, que la page soit bien debout ; entre deux demandes légères ; entre deux regards sans rien de neuf
APRES_ECHEC = 86400
_reveil = threading.Event()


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


def reveiller():
    """Une version de l'outil vient d'être publiée d'ici : son tour vient tout de suite, ou dès que la page est bien debout."""
    _reveil.set()


def _veiller():
    time.sleep(DEPART)
    suivant = 0.0
    while True:
        try:
            publiee = _reveil.is_set()
            _reveil.clear()
            # Demandé avant le tour : ce qui se publie pendant qu'il regarde se voit à la minute d'après.
            if nouveaute.a_change() or publiee or time.monotonic() >= suivant:
                suivant = time.monotonic() + RYTHME
                tour()
        except Exception as exc:  # GitHub ou le disque : la page n'y perd rien, et le regard suivant recommence
            commun.dire(f"mise à jour automatique : {type(exc).__name__}")
        _reveil.wait(VEILLE)


def demarrer():
    if reglages.OUTIL_AUTOMATIQUE and not maj_par_pr.a_l_essai():
        threading.Thread(target=_veiller, daemon=True).start()
