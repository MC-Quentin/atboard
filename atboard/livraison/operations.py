"""Les livraisons telles que la page les montre : une carte par opération, avec ce qui part, ses contrôles, son accord, et ce qui l'arrête."""

from atboard.livraison import controles, journal, registre
from atboard.pr import decider, github
from atboard.socle import depot, modules

PASSEES = 4  # finies : les dernières seulement, le registre garde les autres (`atboard livraison liste`)


def demandees():
    """Les tâches de livraison dont l'agent demande l'accord en ce moment, d'après le dernier relevé."""
    return {e["tache"] for e in decider.lire().get("elements") or [] if e["genre"] == "livraison" and e.get("tache")}


def etat_vu(op, demandent):
    """Son état ; « attend l'accord » dès que sa tâche en pose la question, même si l'agent ne l'a pas noté."""
    etat = registre.etat_de(op)
    return registre.ACCORD if etat == registre.PREPARATION and registre.tache_de(op) in demandent else etat


def courante(ops):
    """Celle dont il y a quelque chose à dire en haut de la page : la dernière qui n'est pas finie, ou qui a échoué sans suite."""
    return next((op for op in ops if registre.etat_de(op) in (*registre.ATTENDENT, registre.PARTIELLE)), None) or next(
        (op for op in ops[:1] if registre.etat_de(op) == registre.ECHOUEE), None)  # fmt: skip


def effectifs(op, etat):
    """Ses composants, tels que la production les dit : celui qu'on attend encore et qui porte déjà ce commit est livré, noté ou non."""
    livres, avant = {x["composant"]: x["livre"] for x in etat["production"]}, {x["composant"]: x["livre"] for x in op.get("production") or ()}
    y_est = lambda nom, c: c["etat"] in registre.ATTENDENT and livres.get(nom) and livres[nom] != avant.get(nom) and registre.atteint(op, livres[nom])  # noqa: E731
    return {nom: {**c, "etat": registre.REUSSIE, "livre": livres[nom]} if y_est(nom, c) else c for nom, c in op["composants"].items()}


def depassee(op, etat):
    """Pourquoi cette mise à jour préparée ne vaut plus, ou None. Ce qu'elle a déjà livré n'est pas « la production a changé » : ses autres composants
    peuvent suivre. Une fois la bascule commencée, la branche principale peut avancer : le commit, lui, est fixé."""
    avant, ici = {x["composant"]: x for x in op["production"]}, {x["composant"]: x for x in etat["production"]}
    if not avant or registre.est_un_retour(op):  # notée sans passer par la page : rien à comparer ; un retour, lui, est parti avec son accord
        return None
    if set(avant) != set(ici):
        return "les composants en production ne sont plus les mêmes"
    en_attente = (registre.PREPARATION, registre.ACCORD)
    for nom, x in ici.items():
        y, sien = avant[nom], op["composants"].get(nom)
        pareil = x["livre"] == y["livre"] if x["livre"] and y["livre"] else all(x[k] == y[k] for k in ("livre", "version", "date"))
        if not pareil and not (sien and (sien["etat"] not in en_attente or x["livre"] and depot.est_ancetre(op["commit"], x["livre"]))):
            return f"{nom} a changé en production"
    if op["main"] != etat["main"] and all(c["etat"] in (*en_attente, registre.ABANDONNEE) for c in op["composants"].values()):
        return "la branche principale a avancé"
    return None


def _montrer(op, etat, demandent, prs):
    op = {**op, "composants": effectifs(op, etat)}
    vu, suite = etat_vu(op, demandent), op.get("suite") or {}
    composants = [{"nom": nom, **{k: c.get(k) for k in ("etat", "version", "message", "livre", "retour", "intacte", "identite", "t")}} for nom, c in op["composants"].items()]
    prets, perdue = registre.attendent_l_accord(op), depassee(op, etat) if vu in (*registre.ATTENDENT, registre.PARTIELLE) else None
    return {"id": op["id"], "commit": op["commit"], "etat": vu, "composants": composants, "part": op["part"], "tout": op["tout"], "controles": op["controles"], "accord": op["accord"],
            "verifications": controles.de(op, prs, vu, perdue),
            "cree": op["cree"], "maj": op["maj"], "tache": None if op.get("rangee") else suite.get("tache"), "dit": suite.get("erreur") or suite.get("dit") or "", "refus": bool(suite.get("erreur")),
            "reste": op.get("reste"), "prets": prets, "a_basculer": bool(prets and suite.get("module") and modules.basculeur()),
            "depassee": perdue, "genre": op.get("genre"), "vers": op.get("vers"), "journal": bool(journal.ecrit_le(op["id"]))}  # fmt: skip


def montrer(etat):
    """Les opérations, la plus récente d'abord : celles qui attendent quelque chose, puis les dernières finies."""
    ops, demandent, prs = registre.toutes(), demandees(), github.github_prs()
    ouvertes = [op for op in ops if registre.etat_de(op) in (*registre.ATTENDENT, registre.PARTIELLE) or op.get("reste")]
    finies = [op for op in ops if op not in ouvertes and registre.etat_de(op) != registre.ABANDONNEE]
    return [_montrer(op, etat, demandent, prs) for op in (*ouvertes, *finies[:PASSEES])]
