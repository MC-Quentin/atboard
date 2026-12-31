"""Les états d'une livraison, et ce qui se lit d'une opération du registre (registre.py) sans rien y écrire."""

PREPARATION, ACCORD, EN_COURS, REUSSIE, ECHOUEE, RETOUR, ABANDONNEE = ETATS = ("preparation", "accord", "en_cours", "reussie", "echouee", "retour", "abandonnee")
PARTIELLE = "partielle"
ATTENDENT = (PREPARATION, ACCORD, EN_COURS)  # rien n'est fini pour ce composant
PAGE, DECLARE, PRODUCTION = "page", "declare", "production"  # qui le dit : le geste du propriétaire, un agent ou un module, ce que le projet dit de sa production


def etat_de(op):
    """Où en est l'opération, d'après ses composants."""
    etats = {c["etat"] for c in op["composants"].values()}
    if len(etats) == 1:
        return next(iter(etats))
    return next(e for e in (EN_COURS, REUSSIE, ECHOUEE, RETOUR, ACCORD, PREPARATION, ABANDONNEE) if e in etats).replace(REUSSIE, PARTIELLE)


def attendent_l_accord(op):
    """Ses composants prêts, à qui il ne manque que l'accord du propriétaire."""
    return [nom for nom, c in op["composants"].items() if c["etat"] == ACCORD]


def tache_de(op):
    return (op.get("suite") or {}).get("tache")
