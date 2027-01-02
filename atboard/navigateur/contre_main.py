"""`atboard navigateur profiler --comparer` : les mêmes gestes sur la branche principale puis sur la version de la tâche, et l'écart. Personne n'a à être là :
une machine jumelée et accordée suffit, sa session ouverte et son écran allumé.

Rien de plus que ce que fait déjà un agent, mis bout à bout : ouvrir, faire les gestes sous le profileur, recommencer sur l'autre version, comparer."""

import contextlib

from atboard.jumelage import travaux
from atboard.lab import commande_trace, visee
from atboard.navigateur import ouvrir, profil
from atboard.socle import ajustes, commun, reglages

PATIENCE = 480  # secondes laissées à l'aperçu, sous les dix minutes où beaucoup d'agents coupent une commande ; ensuite, relancer la reprend où elle en est

SANS_MACHINE = (f"Dis-le au propriétaire, avec ce qu'il peut faire à la place : enregistrer lui-même un profil de {reglages.BRANCHE} et un de ta version, et les importer dans le Lab en disant la version de chacun. "
                f"Tu liras l'écart par {commun.commande()} lab trace comparer <avant> <apres>")  # fmt: skip


def _un_cote(tache, vise, vue, chemin, ident, position, suite, nom, scenario):
    vu = ouvrir.ouvrir(tache, vise, vue, chemin, ident, position)
    dit = profil.prendre(ident, tache, suite, nom, scenario)
    return dit["trace"], [] if vu.get("chargee", True) else ["la page chargeait encore quand l'enregistrement est parti"], dit["avertissements"]


def mesurer(tache, suite, scenario, chemin="/", machine="", nom="", position=None):
    """(ce qui se compte, ce qui s'en lit) ; Echec : ce qui manque, avant d'avoir rien occupé quand c'est possible."""
    if not ajustes.valeur("lab.actif"):
        raise travaux.Echec("lab", "le Lab est éteint sur ce projet : il s'allume dans la page, « Réglages », « Projets »")
    try:
        ident = ouvrir.machine(machine)
    except travaux.Echec as exc:
        raise travaux.Echec(exc.raison, f"{exc}. {SANS_MACHINE}") from None
    sienne = ouvrir.voulue()
    if not sienne or sienne["vue"] == visee.MAIN:
        raise travaux.Echec("version", f"rien à comparer : lance-la depuis le dossier d'une tâche qui a au moins un commit de plus que {reglages.BRANCHE}")
    vue = ouvrir.attendre(sienne, PATIENCE, dire=lambda etape: commun.dire(f"l'aperçu de ta version se prépare{f' ({etape})' if etape else ''}"))  # la machine attend moins que lui
    cotes, dits = [], []
    try:
        for quand, vise, cookie in (("avant", visee.de_main(), visee.MAIN), ("après", sienne, vue)):
            commun.dire(f"{quand} : {visee.en_clair(vise)}")
            trace, *avertis = _un_cote(tache, vise, cookie, chemin, ident, position, suite, f"{nom or tache}, {quand}", scenario)
            cotes.append(trace)
            dits += [f"{quand}, {x}" for lot in avertis for x in lot]
    finally:
        with contextlib.suppress(travaux.Echec):  # la machine est rendue, quoi qu'il arrive
            travaux.demander(ident, tache, "fermer", {})
    try:
        dit, lignes = commande_trace.comparer(*cotes)
    except RuntimeError as exc:
        raise travaux.Echec("trace", f"les deux profils sont gardés, mais ne se comparent pas : {exc}") from None
    return {**dit, "avertissements": dits}, [*(f"Attention, {x}." for x in dits), *lignes]
