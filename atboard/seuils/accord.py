"""La suite d'une tâche arrêtée par son seuil. Le propriétaire accorde une tranche de plus, égale au seuil d'arrêt : par « Continuer », ou en
lui écrivant. Un message de l'outil, ou d'un autre agent (`atboard ecrire`, `atboard reprendre --consigne`), ne l'accorde jamais."""

import time

from atboard.seuils import etat, regle


def _depasse(note, montant, arret):
    return bool(regle.arret_tenu(note, arret) or montant is not None and montant >= regle.limite(note, arret))


def donner(nom):
    """Accorde une tranche à cette tâche si elle a atteint son arrêt. Rend de quoi la reprendre (`reprendre`), ou None : rien à accorder."""
    arret = regle.seuils()[1]
    if not arret:
        return None
    montant = regle.cout(nom)
    with etat.tenir() as e:
        note = etat.note(e, nom)
        if not _depasse(note, montant, arret):
            return None
        avant = {cle: note[cle] for cle in ("base", "arret") if cle in note}
        note["base"] = max(montant or 0, (note.pop("arret", None) or {}).get("montant", 0))
        return avant


def reprendre(nom, avant):
    """Le message n'est pas parti : la tranche n'a pas été accordée."""
    with etat.tenir() as e:
        note = etat.note(e, nom)
        for cle in ("base", "arret"):
            note.pop(cle, None)
        note.update(avant)


def refus(nom):
    """Pourquoi ce message, qui ne vient pas du propriétaire, ne relance pas cette tâche ; None s'il peut passer. Elle s'était peut-être
    arrêtée d'elle-même, au-delà du seuil : maintenant que quelque chose l'attend, c'est au propriétaire de le savoir."""
    arret = regle.seuils()[1]
    if not arret:
        return None
    montant = regle.cout(nom)
    with etat.tenir() as e:
        note = etat.note(e, nom)
        if not _depasse(note, montant, arret):
            return None
        if not regle.arret_tenu(note, arret):
            maintenant = int(time.time())
            note["arret"] = {"t": maintenant, "vu": maintenant, "montant": montant, "etat": "arrete"}
        dit = f"{regle.dollars(note['arret']['montant'])} pour un arrêt à {regle.dollars(regle.limite(note, arret))}"
    return f"« {nom} » a atteint son seuil de dépense ({dit}) : seul le propriétaire la relance, depuis la page"
