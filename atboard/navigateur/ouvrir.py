"""Ouvrir l'app dans le navigateur d'une machine jumelée : laquelle, quelle version, à quelle adresse. Pour la commande d'un agent comme pour la page."""

from atboard.jumelage import capacites, registre, travaux
from atboard.lab import visee
from atboard.socle import reglages


def machine(voulue=""):
    """L'identifiant de celle qui peut ouvrir un navigateur : la voulue, sinon la première prête. Echec : ce qui manque à la plus proche de l'être."""
    vues = registre.machines(registre.JUMELEE)
    if voulue:
        vues = {ident: m for ident, m in vues.items() if voulue in (ident, m["infos"]["nom"])}
    if not vues:
        raise travaux.Echec("aucune", "aucune machine jumelée" + (f" de ce nom : {voulue}" if voulue else ""))
    raisons = {ident: capacites.raison(m, travaux.NAVIGATEUR) for ident, m in vues.items()}
    ordre = ["", "arretee", "absente", "pas-accepte", "pas-accorde"]
    ident = min(raisons, key=lambda i: ordre.index(raisons[i]) if raisons[i] in ordre else len(ordre))
    if raisons[ident]:
        raise travaux.Echec(raisons[ident], f"{vues[ident]['infos']['nom']} : {capacites.MANQUES[raisons[ident]]}")
    return ident


def ouverte(tache):
    """L'identifiant de la machine où cette tâche a un navigateur ouvert."""
    vues = registre.machines(registre.JUMELEE)
    ident = next((i for i in vues if (o := travaux.lire(i).get("ouverture")) and o["tache"] == tache), None)
    if ident:
        return ident
    if any(travaux.lire(i).get("arretee") for i in vues):
        raise travaux.Echec("arretee", travaux.PHRASES["arretee"])
    machine()  # dit d'abord ce qui manque, s'il manque quelque chose
    raise travaux.Echec("fermee", travaux.PHRASES["fermee"])


def version(sur_main):
    """(ce que vise l'ouverture, la valeur du cookie qui la choisit). Dans une tâche, son commit ; ailleurs, la branche principale."""
    if not reglages.APP_MAIN:  # Atboard ne sert pas l'app : elle s'ouvre où elle est, telle qu'elle est
        return None, None
    tache = visee.tache_ici()
    vise = visee.de_la_tache(tache) if tache and not sur_main else visee.de_main(tache)
    if vise["vue"] == visee.MAIN:
        return vise, visee.MAIN
    vu = visee.apercu(vise["commit"])
    if vu["etat"] != "pret":
        vu = visee.preparer(vise["commit"])
    if vu["etat"] == "echec":
        raise travaux.Echec("apercu", f"l'aperçu n'a pas pu se préparer : {vu.get('message') or 'sans raison'}")
    if vu["etat"] != "pret":
        raise travaux.Echec("preparation", "l'aperçu de ton commit se prépare : relance la même commande dans une minute")
    visee.garder(vise["commit"], travaux.SANS_GESTE)
    return vise, f"apercu.{vu['adresse']}"


def adresse(dite):
    """L'adresse entière de ce qui est tapé : un chemin de l'app, ou une adresse du projet."""
    siennes = travaux.adresses()
    if not siennes:
        raise travaux.Echec("demande", "ce projet n'a aucune adresse à ouvrir : [jumelage] adresses (docs/reglages.md)")
    return (dite if "://" in dite else siennes[0] + "/" + dite.lstrip("/")), siennes


def ouvrir(tache, dite="/", voulue="", sur_main=False, position=None):
    """L'app, ouverte pour cette tâche : ce que la machine en voit, « machine » et « version » en plus. Echec : ce qui l'empêche."""
    (ici, siennes), ident = adresse(dite), machine(voulue)
    try:
        vise, vue = version(sur_main)
    except RuntimeError as exc:
        raise exc if isinstance(exc, travaux.Echec) else travaux.Echec("version", str(exc)) from None
    demande = {"adresse": ici, "adresses": siennes, "vue": vue and {"nom": reglages.TEMOIN_VUE, "valeur": vue}, "position": position}
    vu = travaux.demander(ident, tache, "ouvrir", demande, version=visee.en_clair(vise) if vise else "")
    return {**vu, "machine": registre.machines()[ident]["infos"]["nom"], "version": visee.en_clair(vise) if vise else ""}
