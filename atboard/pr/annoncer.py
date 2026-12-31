"""Ce que Discord montre d'une PR : une ligne qui dit toujours où elle en est, et ce qui attend le propriétaire (discord/fils.py)."""

from atboard.discord import fils
from atboard.pr import controles, decider, regles
from atboard.socle import reglages


def _etape(pr, prete):
    if pr["isDraft"]:
        return "À essayer" if prete else "Brouillon"
    ci, quoi = regles.ci_state(pr), "Tests" if regles.hors_de_github(pr) else "CI"
    if ci == "echec":
        return f"{quoi} en échec : {', '.join(c['nom'] or '?' for c in regles.failed_checks(pr))}"
    if ci == "refusee":
        dit = regles.dire_refus(pr)
        return dit[:1].upper() + dit[1:]
    if ci != "ok":
        return f"{quoi} en cours" if ci == "en_cours" else "Tests attendus" if quoi == "Tests" else "CI attendue"
    if pr.get("mergeable") == "CONFLICTING":
        return f"En conflit avec {reglages.BRANCHE}"
    return "Prête à décider" if prete else "Tests réussis" if quoi == "Tests" else "CI réussie" if pr.get("statusCheckRollup") else "Pas de CI"  # sans contrôle, rien n'a réussi


def _relue(pr):
    """Où en est sa relecture, pour CETTE version. Son étiquette, seule, ne sait pas que le code a changé depuis : elle ne sert que si la relecture n'est pas d'ici."""
    etat = next((c["etat"] for c in controles.de(pr) if c["cle"] == controles.RELECTURE), None)
    dits = {controles.REUSSI: "relecture ✓", controles.ECHOUE: "relecture : à corriger", controles.A_REFAIRE: "relue sur une version d'avant"}
    if etat in dits:
        return dits[etat]
    return next((mot for nom, mot in (("relecture:bloquant", dits[controles.ECHOUE]), ("relecture:ok", dits[controles.REUSSI])) if any(l["name"] == nom for l in pr["labels"])), "")


def ligne(pr, tache, prete):
    """Une PR telle que la montre Discord. `prete` : ce que `decider.pretes` en dit, ou None."""
    n, titre = pr["number"], decider.titre_de(tache, pr)
    if pr["state"] != "OPEN":
        return {"numero": n, "clos": True, "attend": None, "boutons": [], "texte": f"{'✅' if pr['state'] == 'MERGED' else '✖'} #{n} · {titre}, {'fusionnée' if pr['state'] == 'MERGED' else 'fermée sans fusion'}"}
    etape = " · ".join(x for x in (_etape(pr, prete), _relue(pr)) if x)
    manque = ", ".join(prete.get("reserves") or ()) if prete else ""  # ce que personne n'a vérifié : il décide en le sachant
    essai = bool(prete and prete.get("essai"))
    a_toi = "**À toi** : " + ("l'essayer, puis la valider" if essai else "la fusionner") + ", ou dire ce qui manque" + "".join(f" ; {x}" for x in prete["a_faire"]) if prete else ""
    return {"numero": n, "clos": False, "boutons": [("La page", decider.lien(tache)), ("La PR", pr["url"])],
            "texte": "\n".join(x for x in (f"**#{n} · {titre}**", etape, a_toi, manque and f"Réserves : {manque}") if x),
            # Deux décisions sur le même commit, l'essai puis la fusion : chacune sonne une fois.
            "attend": {"sha": f"essai:{prete['sha']}" if essai else prete["sha"], "sans_bruit": bool(prete.get("sans_bruit")),
                       "texte": f"« {titre} » est {'à essayer' if essai else 'prête à décider'}" + "".join(f", {x}" for x in prete["a_faire"]) + (f" ; réserves : {manque}" if manque else "")} if prete else None}  # fmt: skip


def accorder(prs, pretes, siennes):
    """Met chaque ligne à jour. `siennes` : ce que rend `decider.taches`."""
    noms = {branche: nom for nom, branche, _, _ in siennes if branche}
    par_numero = {p["numero"]: p for p in pretes}
    fils.accorder([ligne(pr, None if pr.get("isCrossRepository") else noms.get(pr["headRefName"]), par_numero.get(pr["number"])) for pr in prs])


def suivies():
    """Celles dont la ligne attend encore sa fin."""
    return fils.suivies() if reglages.DISCORD["salons"].get("taches") else []
