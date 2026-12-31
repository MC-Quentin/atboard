"""Les états d'une livraison, et ce qui se lit d'une opération du registre (registre.py) sans rien y écrire."""

PREPARATION, ACCORD, EN_COURS, REUSSIE, ECHOUEE, RETOUR, ABANDONNEE = ETATS = ("preparation", "accord", "en_cours", "reussie", "echouee", "retour", "abandonnee")
PARTIELLE = "partielle"
ATTENDENT = (PREPARATION, ACCORD, EN_COURS)  # rien n'est fini pour ce composant
PAGE, DECLARE, PRODUCTION = "page", "declare", "production"  # qui le dit : le geste du propriétaire, un agent ou un module, ce que le projet dit de sa production


def etat_de(op):
    """Où en est l'opération, d'après ses composants. Celui qu'une autre mise à jour a repris n'attend plus rien d'elle : il ne compte que s'ils le sont tous."""
    etats = {c["etat"] for c in op["composants"].values()}
    etats = etats - {ABANDONNEE} or etats
    if len(etats) == 1:
        return next(iter(etats))
    return next(e for e in (EN_COURS, REUSSIE, ECHOUEE, RETOUR, ACCORD, PREPARATION) if e in etats).replace(REUSSIE, PARTIELLE)


def attendent_l_accord(op):
    """Ses composants prêts, à qui il ne manque que l'accord du propriétaire."""
    return [nom for nom, c in op["composants"].items() if c["etat"] == ACCORD]


def est_un_retour(op):
    """Le propriétaire a demandé, depuis la page, qu'un composant retrouve sa version d'avant (retour.py) : une opération à part, avec son accord et son résultat.
    Son `commit` est celui qui revient ; « reussie » : il tourne de nouveau."""
    return op.get("genre") == RETOUR


def tache_de(op):
    return (op.get("suite") or {}).get("tache")
