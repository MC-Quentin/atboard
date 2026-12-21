"""La fiche d'une tâche (`reglages.REGISTRE`, <nom>.json) : son titre, sa consigne, son compte."""

from atboard.socle import commun, reglages


def reg_path(name):
    return f"{reglages.REGISTRE}/{name}.json"


def reg_read(name):
    return commun.lire_json(reg_path(name))


def reg_write(name, data):
    commun.ecrire_json(reg_path(name), {**reg_read(name), **data})
