"""Ce que Discord montre d'une PR : une ligne qui dit toujours où elle en est, et ce qui attend le propriétaire (discord/fils.py)."""

from atboard.discord import fils
from atboard.pr import decider, regles
from atboard.socle import reglages


def _etape(pr, prete):
    if pr["isDraft"]:
        return "À essayer" if prete else "Brouillon"
    ci = regles.ci_state(pr)
    if ci == "echec":
        return f"CI en échec : {', '.join(c['nom'] or '?' for c in regles.failed_checks(pr))}"
    if ci != "ok":
        return "CI en cours" if ci == "en_cours" else "CI attendue"
    if pr.get("mergeable") == "CONFLICTING":
        return f"En conflit avec {reglages.BRANCHE}"
    return "Prête à décider" if prete else "CI réussie" if pr.get("statusCheckRollup") else "Pas de CI"  # sans contrôle, rien n'a réussi


def ligne(pr, tache, prete):
    """Une PR telle que la montre Discord. `prete` : ce que `decider.pretes` en dit, ou None."""
    n, titre = pr["number"], decider.titre_de(tache, pr)
    if pr["state"] != "OPEN":
        return {"numero": n, "clos": True, "attend": None, "boutons": [], "texte": f"{'✅' if pr['state'] == 'MERGED' else '✖'} #{n} · {titre}, {'fusionnée' if pr['state'] == 'MERGED' else 'fermée sans fusion'}"}
    relecture = {"relecture:bloquant": "relecture : à corriger", "relecture:ok": "relecture ✓"}
    etape = " · ".join([_etape(pr, prete), *(mot for nom, mot in relecture.items() if any(l["name"] == nom for l in pr["labels"]))])
    essai = bool(prete and prete.get("essai"))
    a_toi = "**À toi** : " + ("l'essayer, puis la valider" if essai else "la fusionner") + ", ou dire ce qui manque" + "".join(f" ; {x}" for x in prete["a_faire"]) if prete else ""
    return {"numero": n, "clos": False, "boutons": [("La page", decider.lien(tache)), ("La PR", pr["url"])],
            "texte": "\n".join(x for x in (f"**#{n} · {titre}**", etape, a_toi) if x),
            # Deux décisions sur le même commit, l'essai puis la fusion : chacune sonne une fois.
            "attend": {"sha": f"essai:{prete['sha']}" if essai else prete["sha"], "sans_bruit": bool(prete.get("sans_bruit")),
                       "texte": f"« {titre} » est {'à essayer' if essai else 'prête à décider'}" + "".join(f", {x}" for x in prete["a_faire"])} if prete else None}  # fmt: skip


def accorder(prs, pretes, siennes):
    """Met chaque ligne à jour. `siennes` : ce que rend `decider.taches`."""
    noms = {branche: nom for nom, branche, _, _ in siennes if branche}
    par_numero = {p["numero"]: p for p in pretes}
    fils.accorder([ligne(pr, None if pr.get("isCrossRepository") else noms.get(pr["headRefName"]), par_numero.get(pr["number"])) for pr in prs])


def suivies():
    """Celles dont la ligne attend encore sa fin."""
    return fils.suivies() if reglages.DISCORD["salons"].get("taches") else []
