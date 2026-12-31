"""Une tâche dont tout le travail est dans la branche principale est finie : elle quitte « En cours », et s'en va seule quelques minutes plus tard.

La preuve se lit ici, sans rien demander à GitHub (pr/acquis.py) : sa PR est fusionnée, ou celle qu'elle a rejointe ; son commit a été posé d'un
geste ; la tête d'une PR fusionnée, ou une fusion d'essai, montre que rien n'y manque, quelle que soit la branche où l'agent s'est mis.
Au moindre doute rien ne part : la page dit ce qui la retient, et quoi faire (`retient`). Une tâche de livraison a son registre
(livraison/ranger.py), une question répondue son délai (taches/repondues.py)."""

import subprocess
import time

from atboard import conversations
from atboard.pr import acquis, decider
from atboard.socle import commun, depot, reglages, systeme
from atboard.taches import depart, registre, terminer, worktrees

SILENCE = 10 * 60  # s : le propriétaire lit encore la réponse, ou en écrit une
VOIR, TERMINER = "voir", "terminer"  # le geste qui la libère : lui écrire, ou la retirer tout de suite


def _tetes(wt):
    """Tout ce que ce worktree porte : où il est, et la branche que la tâche a reçue en naissant, si l'agent est parti sur une autre."""
    dit = lambda ref: depot.git("rev-parse", "--verify", "-q", ref, cwd=wt["chemin"], check=False)  # noqa: E731
    return [x for x in dict.fromkeys(dit(ref) for ref in (*worktrees.tetes(wt["chemin"])[1], f"refs/heads/tache/{wt['nom']}")) if x]


def preuve(wt, prs):
    """{par, numero, fusion, manquent} : ce qui prouve qu'elle est finie, et combien de ses commits n'y sont pourtant pas ; None : rien ne le prouve.
    `prs` : ce que rend `acquis.connues`."""
    fiche, entrees = registre.reg_read(wt["nom"]), acquis.fusionnees(prs)
    if fiche.get("livraison"):
        return None
    siennes = [pr for pr in prs if pr["branche"] == wt["branche"]] or [pr for pr in prs if pr["numero"] == (fiche.get("rejointe") or {}).get("numero")]
    if any(pr["etat"] == "OPEN" for pr in siennes):
        return None
    tetes, posee = _tetes(wt), (fiche.get("posee") or {}).get("tete")
    restent = [t for t in tetes if t != posee and not acquis.prouve(t, entrees)]
    if siennes:
        pr = siennes[0]
        if pr["tete"] not in entrees:  # fermée sans fusion, ou entrée ailleurs : le ménage de la nuit la connaît
            return None
        return {"par": f"PR #{pr['numero']} fusionnée", "numero": pr["numero"], "fusion": pr["fusion"], "manquent": max((acquis.manquent(t, entrees) for t in restent), default=0)}
    if restent or not any(t == posee or t in entrees or acquis.manquent(t) for t in tetes):  # sans un commit à elle, c'est une question
        return None
    numero = next((entrees[t] for t in tetes if t in entrees), None)
    return {"par": f"PR #{numero} fusionnée" if numero else f"posée sur {reglages.BRANCHE}" if posee in tetes else f"tout est déjà sur {reglages.BRANCHE}", "numero": numero, "fusion": 0, "manquent": 0}


def _accorder(n, mot, fin=""):
    return f"{n} {mot}{'s' if n > 1 else ''}{fin and ' ' + fin + ('s' if n > 1 else '')}"


def retient(wt, vu, vivante, vue):
    """Ce qui la retient : {pourquoi, quoi, geste} ; None : rien. `vu` : sa `preuve` ; `vivante`, `vue` : sa session et sa conversation."""
    nom = wt["nom"]
    dire = lambda pourquoi, quoi, geste=VOIR: {"pourquoi": pourquoi, "quoi": quoi, "geste": geste}  # noqa: E731
    if decider.au_travail(vivante, vue) or depart.en_route(nom):
        return dire("l'agent travaille encore", "elle se range après son tour")
    if n := len(worktrees.dirty_files(wt["chemin"])):
        return dire(_accorder(n, "fichier", "modifié") + ", pas commité" + ("s" if n > 1 else ""), "demande-lui d'y renoncer, ou d'ouvrir une PR")
    if n := vu["manquent"]:
        return dire(f"{_accorder(n, 'commit')} pas sur {reglages.BRANCHE}", "demande-lui d'y renoncer, ou d'ouvrir une PR")
    if decider.questions_de(nom, vue):
        return dire("l'agent attend ta réponse", "réponds-lui, ou termine la tâche", TERMINER)
    if vivante and not conversations.joignable(nom):
        return dire(f"une session est ouverte hors de {reglages.NOM}", "ferme-la là où elle est ouverte")
    if vivante and not conversations.libre(nom):
        return dire("un message commencé attend dans sa saisie", "envoie-le, ou efface-le")
    if vu["fusion"] and conversations.derniere_parole(wt["chemin"]) > vu["fusion"]:  # rouverte exprès : le ménage de la nuit la prendra
        return dire("tu lui as écrit depuis la fusion", "termine-la quand tu as fini", TERMINER)
    return None


def _toutes(prs, etats):
    """[(wt, preuve, session, conversation)] des tâches finies. `etats` : {nom: (session, conversation)}, ou None pour les lire ici."""
    out, procs = [], None
    for wt in depot.worktrees():
        nom, chemin = wt["nom"], wt["chemin"]
        try:
            if not (vu := preuve(wt, prs)):
                continue
            if etats is None:
                procs = systeme.processes()[0] if procs is None else procs
                vivante = systeme.session_alive(chemin, procs)
                etat = vivante, conversations.situation(chemin, vivante, registre.reg_read(nom).get("veille"))
            else:
                etat = etats.get(nom) or (False, None)
            out.append((wt, vu, *etat))
        except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:  # elle attendra un tour, pas les autres
            commun.dire(f"« {nom} » est-elle finie ? {type(exc).__name__}")
    return out


def montrer(prs, etats):
    """{nom: {par, numero, pourquoi, quoi, geste}} : ce que la page dit de chaque tâche finie qui est encore là. Sans `pourquoi`, elle part seule."""
    libre = {"pourquoi": None, "quoi": None, "geste": TERMINER}
    return {wt["nom"]: {"par": vu["par"], "numero": vu["numero"], **(retient(wt, vu, vivante, vue) or libre)} for wt, vu, vivante, vue in _toutes(prs, etats)}


def ranger(vraiment):
    """[(tâche, sa preuve, None ou pourquoi elle reste)] ; celles qui se taisent depuis trop peu ne sont pas dites. À blanc, rien ne part."""
    faites = []
    for wt, vu, vivante, vue in _toutes(acquis.connues(), None):
        try:
            tenue = retient(wt, vu, vivante, vue)
            if not tenue and time.time() - max(vu["fusion"], (vue or {}).get("dernier") or 0) < SILENCE:
                continue
            faites.append((wt["nom"], vu["par"], tenue["pourquoi"] if tenue else terminer.retirer(wt) if vraiment else None))
        except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
            commun.dire(f"« {wt['nom']} » à ranger : {type(exc).__name__}")
    return faites
