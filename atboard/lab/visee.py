"""Quelle version une mesure de page vise : le commit de la tâche d'où l'on appelle, ou main. Et où en est l'aperçu qui le sert.

Une version visée : {"vue": "main" ou "apercu", "commit", "taches": [{"nom", "chemin", "session"}]}, les tâches qui l'ont demandée. Celle
d'une tâche est un commit exact, commité et poussé : un aperçu sert un commit, pas un dossier de travail. Main, lui, avance : son commit se
lit quand la mesure commence. Ce qu'un navigateur regarde vient de nginx (`X-Atboard-Vue`), jamais de la page."""

import os
import re
import subprocess
import time

from atboard.apercu import commande, etat, ouverts
from atboard.lab import releves
from atboard.socle import commun, depot, modules, reglages, systeme

MAIN, APERCU = "main", "apercu"  # ce que dit nginx, quel que soit le nom de la branche principale du projet
FRAIS = 10  # s : ce que dit git d'une demande qui attend se relit au plus une fois sur ce temps, par programme
_lus = {}  # {(vue, commit, tâches): (quand, raison)}


# ── D'où l'on appelle ──────────────────────────────────────────────────────────────────────────


def tache_ici():
    """{nom, chemin, branche} de la tâche du dossier courant, ou None."""
    try:
        ici = os.path.realpath(os.getcwd()) + "/"
    except OSError:
        return None
    return next((wt for wt in depot.worktrees() if ici.startswith(os.path.realpath(wt["chemin"]) + "/")), None)


def _qui(tache):
    """La tâche qui demande. Lancée sans session d'agent (un terminal), rien ne dit qu'elle s'arrête."""
    return [{"nom": tache["nom"], "chemin": tache["chemin"], "session": systeme.session_alive(tache["chemin"])}] if tache else []


def _tete(chemin):
    return (depot.essayer("rev-parse", "HEAD", cwd=chemin) or "").strip() if os.path.isdir(chemin) else ""


def tete_de_main():
    return depot.git("rev-parse", "--verify", "--quiet", f"refs/heads/{reglages.BRANCHE}^{{commit}}", check=False, timeout=10)


def de_main(tache=None):
    return {"vue": MAIN, "commit": None, "taches": _qui(tache)}


def de_la_tache(tache):
    """La version de cette tâche. RuntimeError : ce qu'il reste à faire pour qu'elle en ait une que l'aperçu sache servir."""
    ici = tache["chemin"]
    lignes = (depot.essayer("status", "--porcelain", cwd=ici) or "").splitlines()
    en_cours = [x[3:] for x in lignes if x and x[3:].rstrip("/") not in {os.path.normpath(lien) for lien in reglages.WT_LIENS}]
    if en_cours:
        reste = f" et {len(en_cours) - 3} de plus" if len(en_cours) > 3 else ""
        raise RuntimeError(f"des changements ne sont pas commités ({', '.join(en_cours[:3])}{reste}) : la mesure porte sur un commit. Commite-les, pousse (git push -u origin HEAD), puis relance")
    commit = _tete(ici)
    if not (depot.essayer("for-each-ref", "--count=1", f"--contains={commit}", "--format=%(refname)", "refs/remotes/origin", cwd=ici) or "").strip():
        raise RuntimeError(f"le commit {commit[:8]} n'est pas poussé : git push -u origin HEAD, puis relance")
    if commit == tete_de_main():
        return de_main(tache)  # rien à elle encore : l'app du projet sert déjà ce commit
    if "apercu" not in modules.capacites():
        raise RuntimeError(f"{commande.SANS} : seule {reglages.BRANCHE} s'y mesure (--main)")
    return {"vue": APERCU, "commit": commit, "branche": tache["branche"], "taches": _qui(tache)}


def en_clair(vise):
    """« main », ou « ma-tache (1a2b3c4d) »."""
    return reglages.BRANCHE if vise["vue"] == MAIN else f"{vise['taches'][0]['nom']} ({vise['commit'][:8]})"


# ── Celle qu'une personne choisit ──────────────────────────────────────────────────────────────


def choix():
    """Ce que la page propose : la branche principale, puis les tâches en cours. `seule` : pourquoi il n'y a qu'elle, s'il n'y a qu'elle."""
    seule = "" if reglages.APP_MAIN and "apercu" in modules.capacites() else commande.SANS
    try:
        taches = sorted(wt["nom"] for wt in depot.worktrees() if wt["branche"] and wt["nom"] != reglages.BRANCHE)
    except (OSError, RuntimeError, subprocess.SubprocessError):  # sans dépôt lisible, le reste du Lab marche encore
        taches = []
    return {"versions": [reglages.BRANCHE, *taches], "seule": seule}


def choisie(nom):
    """La version de ce nom, parmi celles de `choix` et elles seules : un nom, jamais un commit ni une adresse. Pour une tâche, celle que « Voir » montre."""
    if nom in ("", reglages.BRANCHE):
        return de_main()
    vue = commande.de_la_tache(nom)
    if not vue:
        raise RuntimeError(f"aucune tâche en cours de ce nom : {str(nom)[:40]}")
    if vue["sha"] == tete_de_main():
        return de_main()  # rien à elle encore
    return {"vue": APERCU, "commit": vue["sha"], "branche": vue["branche"], "taches": [{"nom": nom, "chemin": "", "session": False}]}


def fiche(vise):
    """{version, commit, branche, modifie} à écrire sur un profil : ce que sert cette version à l'instant. Vide : l'outil ne sert pas l'app, il ne le sait pas."""
    if not vise:
        return {"version": "", "commit": None, "branche": None, "modifie": False}
    if vise["vue"] == MAIN:
        return {"version": reglages.BRANCHE, "branche": reglages.BRANCHE, **releves.commit_de(reglages.MAIN)}
    return {"version": vise["taches"][0]["nom"], "commit": vise["commit"], "branche": vise.get("branche"), "modifie": False}


# ── Ce que regarde un navigateur ───────────────────────────────────────────────────────────────


def _servis():
    return [*ouverts.constater()["apercus"], etat.constater()]


def version(vue):
    """{commit, modifie, vue} de ce que ce navigateur regarde, d'après nginx : l'app ne dit pas elle-même qui elle est."""
    if vue == MAIN:
        return {**releves.commit_de(reglages.MAIN), "vue": MAIN}
    voulue = vue.removeprefix("apercu.")
    sha = next((x.get("sha") for x in _servis() if x.get("adresse") == voulue), None)
    return {"commit": sha if re.fullmatch(r"[0-9a-f]{40}", sha or "") else None, "modifie": False, "vue": APERCU}


def ici(vise, vue):
    """Ce navigateur regarde-t-il cette version ?"""
    if vise["vue"] == MAIN or vue == MAIN:
        return vue == vise["vue"]
    return version(vue)["commit"] == vise["commit"]


# ── Son aperçu ─────────────────────────────────────────────────────────────────────────────────


def apercu(commit):
    """L'aperçu de ce commit, tel que l'outil le connaît ; {"etat": "absent"} s'il n'est pas ouvert."""
    vu = next((x for x in _servis() if x.get("sha") == commit), None)
    return vu if vu and vu.get("etat") in ouverts.ETATS else {"etat": "absent"}


def preparer(commit, refaire=False):
    """Le prépare s'il manque, par le chemin de « Voir » (apercu/commande.py) : mêmes limites, même bac à sable. Rend son état ; RuntimeError
    si aucune place ne se libère."""
    seul = commande.ancienne()
    with commun.sortie_reservee():  # ce qu'un module du projet écrirait ne se mêle pas à la réponse
        return commande.ouvrir(commit, seul, **({} if seul else {"refaire": refaire}))


def proche(rang):
    """Assez près de son tour pour préparer son aperçu dès maintenant : plus loin, il prendrait la place d'un autre qui passe avant."""
    return rang <= (max(1, ouverts.maximum() - 1) if modules.plusieurs_apercus() else 1)


def garder(commit, secondes):
    """Pendant la mesure, aucun autre aperçu ne prend la place de celui-ci."""
    if ouverts.ecrits():
        ouverts.regarder(commit, personne=True, pendant=secondes)


# ── Ce qui n'a plus lieu d'être ────────────────────────────────────────────────────────────────


def _vit(tache):
    return os.path.isdir(tache["chemin"]) and (not tache["session"] or systeme.session_alive(tache["chemin"]))


def _perimee(vise, depuis):
    if vise["taches"] and not any(map(_vit, vise["taches"])):
        return "sa tâche est arrêtée"
    if vise["vue"] == MAIN:
        return ""
    if (tete := _tete(vise["taches"][0]["chemin"])) != vise["commit"]:
        return f"la tâche a un commit plus récent ({tete[:8]})"
    vu = apercu(vise["commit"])
    if vu["etat"] == "echec" and (commun.epoch(vu.get("maj")) or 0) >= int(depuis):
        return f"son aperçu n'a pas pu se préparer : {commun.court(str(vu.get('message') or 'sans raison'), 200)}"
    return ""


def perimee(vise, depuis, frais=False):
    """Pourquoi une demande qui vise cette version sort de la file ; vide si elle y a toujours sa place. `depuis` : quand elle a été faite."""
    cle = (vise["vue"], vise["commit"], depuis, *(t["chemin"] for t in vise["taches"]))
    quand, dit = _lus.get(cle, (-FRAIS, ""))
    if frais or time.monotonic() - quand >= FRAIS:
        if len(_lus) > 200:
            _lus.clear()
        dit = _perimee(vise, depuis)
        _lus[cle] = (time.monotonic(), dit)
    return dit
