"""Où en est une tâche devant les seuils du propriétaire. Son coût est celui de sa fiche (jetons/releve.py) : toutes ses conversations et
leurs sous-agents, en équivalent API. Un modèle sans prix connu n'a pas de coût : les seuils ne s'y appliquent pas, et la page le dit."""

from atboard.jetons import releve
from atboard.seuils import etat
from atboard.socle import ajustes


def seuils():
    """(alerte, arrêt), en dollars ; 0 : éteint."""
    return ajustes.valeur("seuils.alerte"), ajustes.valeur("seuils.arret")


def cout(nom):
    """Ce que cette tâche a coûté au dernier relevé ; None si on ne sait pas."""
    return (releve.de_tache(releve.lire(), nom) or {}).get("cout")


def limite(note, arret):
    """Où l'agent s'arrête : une tranche (`arret`) après le dernier accord ; None, l'arrêt est éteint."""
    return note.get("base", 0) + arret if arret else None


def arret_tenu(note, arret):
    """L'arrêt en cours, ou None. Le seuil relevé ou éteint depuis le lève."""
    pris = note.get("arret")
    return pris if pris and arret and pris["montant"] >= limite(note, arret) else None


def part_des_sous_agents(bilan):
    """En pour cent du coût ; None : la tâche n'en a pas eu."""
    delegue = bilan.get("cout_delegue")
    return round(100 * delegue / bilan["cout"]) if delegue and bilan["cout"] else None


def situation(nom, bilan):
    """Ce que la page en montre ; None s'il n'y a rien à dire. `atteint` : lui écrire lui accorde une tranche."""
    alerte, arret = seuils()
    if not bilan or not (alerte or arret):
        return None
    if bilan["cout"] is None:
        return {"sans_prix": True}
    note = etat.de(nom)
    borne, pris = limite(note, arret), arret_tenu(note, arret)
    atteint = bool(borne and bilan["cout"] >= borne)
    passee = bool(alerte and bilan["cout"] >= alerte)
    if not (atteint or passee or pris):
        return None
    return {"alerte": alerte if passee else None, "limite": borne, "atteint": atteint or bool(pris), "tranche": arret, "part": part_des_sous_agents(bilan),
            "arret": {cle: pris.get(cle) for cle in ("t", "etat", "raison", "rendu")} if pris else None}  # fmt: skip


def arret_de(nom):
    arret = seuils()[1]
    note = etat.de(nom) if arret else {}
    pris = arret_tenu(note, arret)
    return {**pris, "limite": limite(note, arret)} if pris else None


def en_attente(nom):
    """L'arrêt de cette tâche, parmi ce qui attend le propriétaire (pr/decider.py)."""
    pris = arret_de(nom)
    return [{"ident": f"seuil-{nom}-{pris['t']}", "tache": nom, "genre": "seuil", "t": pris["t"], "clair": False, "texte": phrase(pris), "questions": [], "entree": {}, "outil": ""}] if pris else []


# ── Les mots ───────────────────────────────────────────────────────────────────────────────────


def dollars(x):
    return f"{x:.0f} $" if x >= 10 or x == int(x) else f"{x:.2f} $".replace(".", ",")


def depense(montant, part, au_moins=False):
    return f"{'au moins ' if au_moins else ''}{dollars(montant)} d'équivalent API" + (f", dont {part} % par ses sous-agents" if part else "")


SUITES = {
    "arrete": "L'agent attend ta décision.",
    "demande": "Il attend déjà ta réponse à une demande : on n'y a pas touché, et il s'arrêtera ensuite.",
    "rate": "L'arrêt n'a pas pris ({raison}) : il se retente au prochain relevé.",
}


def phrase(pris):
    dit = depense(pris["montant"], pris.get("part"), pris.get("au_moins"))
    rendu = " Ton dernier message n'avait pas été lu : renvoie-le." if pris.get("rendu") else ""
    return f"{dit[0].upper()}{dit[1:]}, pour un arrêt à {dollars(pris['limite'])}. {SUITES[pris['etat']].format(raison=pris.get('raison'))}{rendu}"
