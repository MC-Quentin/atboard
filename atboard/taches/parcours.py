"""Le parcours d'une tâche, à la taille de ce qu'elle demande : où elle en est, ce qui vient, et le geste attendu du propriétaire.

Personne ne le choisit : il se lit dans ce que l'agent a produit, et change avec.

    question ou analyse   il répond, rien n'est à livrer : la tâche s'archive seule (taches/repondues.py)
    petit changement      des commits sans PR : le propriétaire les pose sur la branche principale (versions/poser.py)
    développement         une PR : essai, validation, CI, fusion

Au travail et sans rien de produit, elle n'a pas encore de parcours, et cela se dit : le deviner à sa consigne promettrait une étape qui ne
viendra pas. Une tâche de livraison a le sien, dans le registre (livraison/operations.py)."""

from atboard.pr import decider
from atboard.socle import ajustes, commun, depot, reglages
from atboard.taches import repondues

QUESTION, CHANGEMENT, DEVELOPPEMENT = "question", "changement", "developpement"
NOMS = {QUESTION: "Question ou analyse", CHANGEMENT: "Petit changement", DEVELOPPEMENT: "Développement"}
DEMANDES = {"autorisation": "Donne ou refuse l'autorisation qu'il demande", "seuil": "Dis-lui s'il continue : son seuil de dépense l'a arrêté"}


def genre_de(carte, travaille=False, modifie=False):
    """Un des trois, ou None : rien n'est encore produit. `modifie` : des fichiers changés, pas encore commités."""
    pr, tache = carte.get("pr") or {}, carte.get("tache") or {}
    if pr.get("etat") == "OPEN" or tache.get("rejointe"):
        return DEVELOPPEMENT
    if carte.get("avance") or modifie:
        return DEVELOPPEMENT if reglages.TOUJOURS_PR else CHANGEMENT
    return None if travaille else QUESTION


def _sans_pr(carte, genre, travaille, modifie):
    """(étape, la suivante, le geste attendu) tant qu'il n'y a pas de PR à elle."""
    if numero := (carte.get("tache") or {}).get("rejointe"):
        return f"Contribue à la PR #{numero}", "Le parcours de cette PR", None
    suite = "Ouvrir la PR" if genre == DEVELOPPEMENT else f"Poser sur {reglages.BRANCHE}"
    if travaille:
        return "Travail de l'agent", suite, None
    if modifie:
        return "Travail à commiter", suite, "Demande-lui de commiter ce qu'il a changé, ou d'y renoncer"
    if genre == DEVELOPPEMENT:
        return "PR à ouvrir", "Essai, puis fusion" if ajustes.valeur("pr.validation") else "CI, puis fusion", "Demande-lui d'ouvrir sa PR : ce projet n'accepte qu'elles"
    return "Changement prêt", suite, f"Pose-le sur {reglages.BRANCHE}, ou demande une correction"


def _avec_pr(carte, travaille, apres):
    pr = carte["pr"]
    ailleurs = (pr.get("tests") or {}).get("lieu", "github") != "github"
    ci = "Tests" if ailleurs else "CI"  # le mot de la carte, là où ils passent hors de GitHub
    if pr.get("brouillon"):
        if carte.get("a_essayer"):
            return "Essai", f"Validation, puis {ci}", "Essaie cette version, puis valide-la"
        essai = ajustes.valeur("pr.validation")
        fini = "Demande-lui de finir : tout n'est pas commité, ou pas poussé" if essai else "Demande-lui de passer la PR prête, si elle est finie"
        return "Travail de l'agent", "Essai" if essai else ci, None if travaille or not carte.get("tache") else fini
    if pr.get("conflit"):
        return f"Conflit avec {reglages.BRANCHE}", f"{ci}, puis fusion", None if travaille else "Fais corriger le conflit"
    if pr.get("ci") == "echec":
        return f"{ci} en échec", "Fusion", None if travaille else "Fais corriger l'échec"
    if pr.get("ci") == "refusee":
        return f"{ci} pas {'passés' if ailleurs else 'lancée'}", "Fusion", "Relance les tests, ou choisis où ils passent"
    if pr.get("ci") in ("en_cours", "attente"):
        return ci, "Fusion", None
    if carte.get("a_decider"):
        return "Fusion", apres, "Fusionne-la, ou demande une correction"
    if pr.get("fusionnable") and carte.get("a_pousser") and not travaille:
        return "Fusion", apres, "Demande-lui de pousser ses derniers commits"
    return "Travail de l'agent" if travaille else "Fusion", "Fusion" if travaille else apres, None


def de(carte, modifie=False, part=None, apres="Livraison"):
    """{genre, nom, etape, suite, geste, part} d'une carte de la page (versions/donnees.py) ; None : ni tâche d'ici, ni PR ouverte. `geste` : None
    si rien n'est attendu du propriétaire. `part` : quand elle s'archivera seule. `apres` : ce qui suit la
    fusion dans ce projet."""
    pr, tache = carte.get("pr") or {}, carte.get("tache") or {}
    if carte.get("type") != "active" or tache.get("livraison") is not None or not tache and pr.get("etat") != "OPEN":
        return None
    vue = tache.get("conversation")
    travaille = decider.au_travail(tache.get("session"), vue)
    demande = next(iter(decider.questions_de(tache["nom"], vue)), None) if tache else None
    genre = genre_de(carte, travaille or bool(demande), modifie)
    if not genre:
        etape, suite, geste = "Travail de l'agent", "Une réponse, un commit ou une PR, selon ce qu'il rend", None
    elif genre == QUESTION:
        etape, suite, geste = ("Réponse rendue", "Archivage", None) if vue else ("Pas commencée", "Réponse", "Écris-lui : aucune conversation n'a commencé")
    else:
        etape, suite, geste = _avec_pr(carte, travaille, apres) if pr.get("etat") == "OPEN" else _sans_pr(carte, genre, travaille, modifie)
    if demande:  # il ne peut plus avancer seul : c'est la première chose à faire, quelle que soit l'étape
        geste, part = DEMANDES.get(demande["genre"], "Réponds à sa question"), None
    return {"genre": genre, "nom": NOMS.get(genre), "etape": etape, "suite": suite, "geste": geste, "part": int(part) if part and genre == QUESTION else None}


def poser(cartes, apres="Livraison"):
    """Le parcours de chaque carte, posé dessus. Celui qui ne se calcule pas ne prive pas la page des autres."""
    for carte in cartes:
        tache = carte.get("tache") or {}
        try:
            modifie, part = False, None
            if tache and carte.get("type") == "active" and not carte.get("avance") and not carte.get("pr") and not decider.au_travail(tache.get("session"), tache.get("conversation")):
                chemin = depot.place(tache["nom"])
                modifie, part = bool(depot.dirty_files(chemin)), repondues.part_le(tache["nom"], chemin, tache.get("conversation"))
            carte["parcours"] = de(carte, modifie, part, apres)
        except Exception as exc:  # noqa: BLE001
            commun.dire(f"parcours de {carte.get('nom')} : {type(exc).__name__} : {str(exc)[:200]}")

