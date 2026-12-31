"""`atboard livraison ranger` : la tâche d'une livraison réussie, ou préparée puis remplacée par une autre, n'a plus d'objet : elle s'en va seule ;
la livraison, elle, reste au registre.

Lancé à chaque tour du suivi (pr/suivi.py). Rien ne part si un composant n'est ni livré ni repris par une autre, si l'agent travaille, attend une
réponse ou vient de parler, ni s'il reste quoi que ce soit que la branche principale n'ait pas : un fichier non commité, un commit non
poussé, un commit poussé mais jamais posé. La page dit alors ce qui la retient, et le geste qui convient (`reste` : {pourquoi, geste})."""

import time

from atboard.livraison import registre
from atboard.pr import decider, github
from atboard.socle import commun, depot, reglages
from atboard.taches import registre as fiches
from atboard.taches import terminer, trouver, worktrees

SILENCE = 10 * 60  # s : le propriétaire lit encore la réponse, ou en écrit une
VOIR, POSER = "voir", "poser"  # le geste que propose la page : ouvrir la tâche, ou mettre son travail sur la branche principale


def _hors_de_main(wt, livre):
    """Combien de commits de cette tâche la branche principale n'a pas : ni posés d'un geste, ni fusionnés par sa PR, ni ceux du commit livré,
    que GitHub garde sous sa branche `release/…`. Au moindre doute, ils comptent."""
    connus = [reglages.ORIGINE]
    posee = (fiches.reg_read(wt["nom"]).get("posee") or {}).get("tete")
    pr = trouver.pr_de(wt["nom"], wt["branche"]) or {}
    tete = github.fetch_pr_head(pr) if pr.get("state") == "MERGED" else None
    livre = livre if depot.git("branch", "-r", "--contains", livre, "--list", "origin/*", check=False) else None
    connus += [x for x in (posee, tete, livre) if x and depot.has_commit(x)]
    n = depot.git("rev-list", "--count", *worktrees.tetes(wt["chemin"])[1], "--not", *connus, cwd=wt["chemin"], check=False)
    return int(n) if n.isdigit() else 1


def _retient(op, wt, session, vue):
    """Ce qui retient cette tâche : {pourquoi, geste} ; None : rien. Un agent encore à l'œuvre se redemande au tour suivant : `False`."""
    if decider.au_travail(session, vue) or time.time() - max(op["maj"], (vue or {}).get("dernier") or 0) < SILENCE:
        return False
    remplacee = registre.etat_de(op) == registre.ABANDONNEE  # l'accord qu'elle demandait n'a plus rien à mettre en production
    if any(not (remplacee and q["livraison"]) for q in decider.questions_de(wt["nom"], vue)):
        return {"pourquoi": "l'agent attend une réponse", "geste": VOIR}
    if n := len(worktrees.dirty_files(wt["chemin"])):
        return {"pourquoi": f"{n} fichier{'s' if n > 1 else ''} modifié{'s' if n > 1 else ''}, pas commité{'s' if n > 1 else ''}", "geste": VOIR}
    if n := worktrees.commits_only_here(wt["chemin"]):
        ailleurs = worktrees.hors_branche(wt)  # la page ne sait poser que ce qui est sur sa branche
        return {"pourquoi": f"{n} commit{'s' if n > 1 else ''} jamais poussé{'s' if n > 1 else ''}", "geste": VOIR if ailleurs or reglages.TOUJOURS_PR else POSER}
    if n := _hors_de_main(wt, op["commit"]):
        return {"pourquoi": f"{n} commit{'s' if n > 1 else ''} pas sur {reglages.BRANCHE}", "geste": VOIR if reglages.TOUJOURS_PR else POSER}
    return None


def ranger(vraiment):
    """[ce qui a été rangé, ou retenu, en une ligne]."""
    finies = [op for op in registre.toutes() if registre.tache_de(op) and not op.get("rangee") and registre.etat_de(op) in (registre.REUSSIE, registre.ABANDONNEE)]
    if not finies:
        return []
    chemins, vues, dits = {w["nom"]: w for w in depot.worktrees()}, {nom: (session, vue) for nom, _, session, vue in decider.taches()}, []
    for op in finies:
        nom = registre.tache_de(op)
        wt = chemins.get(nom)
        if not wt or not fiches.reg_read(nom).get("livraison"):  # déjà partie, ou ce nom est aujourd'hui celui d'une autre
            if vraiment:
                registre.ranger(op["id"])
            continue
        try:
            retient = _retient(op, wt, *vues.get(nom, (False, None)))
            if retient is None and vraiment and (pourquoi := terminer.retirer(wt)):
                retient = {"pourquoi": pourquoi.removeprefix(f"« {nom} » ").rstrip("."), "geste": VOIR}
        except (RuntimeError, OSError, ValueError) as exc:  # elle attendra un tour
            commun.dire(f"livraison à ranger, « {nom} » : {type(exc).__name__} : {str(exc)[:200]}")
            continue
        if retient is None:
            dits.append(f"{'Rangée' if vraiment else 'À ranger (à blanc ; --oui pour le faire)'} : {nom}")
            if vraiment:
                registre.ranger(op["id"])
        elif retient:
            dits.append(f"Gardée : {nom} ({retient['pourquoi']})")
            if vraiment and op.get("reste") != retient:
                registre.garder(op["id"], retient)
    return dits


def commande(argv):
    for ligne in ranger("--oui" in argv):
        print(ligne)
    return 0
