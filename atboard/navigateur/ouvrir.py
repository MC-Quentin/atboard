"""Ouvrir l'app dans le navigateur d'une machine jumelée : laquelle, quelle version, à quelle adresse. Pour la commande d'un agent comme pour la page."""

import functools
import time

from atboard.jumelage import capacites, registre, travaux
from atboard.lab import visee
from atboard.socle import reglages

REGARD = 3  # secondes entre deux regards à un aperçu qui se prépare


def _en_echec(fonction):
    """Ce que l'outil lève d'une version qui ne s'ouvre pas devient ce que cette commande sait dire."""

    @functools.wraps(fonction)
    def faire(*args, **plus):
        try:
            return fonction(*args, **plus)
        except RuntimeError as exc:
            raise exc if isinstance(exc, travaux.Echec) else travaux.Echec("version", str(exc)) from None

    return faire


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


@_en_echec
def voulue(sur_main=False):
    """La version d'où l'on appelle : celle de la tâche, sinon la branche principale ; None si Atboard ne sert pas l'app : elle s'ouvre où elle est, telle
    qu'elle est."""
    if not reglages.APP_MAIN:
        return None
    tache = visee.tache_ici()
    return visee.de_la_tache(tache) if tache and not sur_main else visee.de_main(tache)


@_en_echec
def servie(vise, preparer=visee.preparer):
    """La valeur du cookie qui choisit cette version, prête à s'ouvrir. Echec « preparation » : son aperçu se prépare, `etape` dit où il en est."""
    if not vise or vise["vue"] == visee.MAIN:
        return vise and visee.MAIN
    vu = visee.apercu(vise["commit"])
    if vu["etat"] not in ("pret", "preparation"):
        vu = preparer(vise["commit"])
    if vu["etat"] == "echec":
        raise travaux.Echec("apercu", f"l'aperçu n'a pas pu se préparer : {vu.get('message') or 'sans raison'}")
    if vu["etat"] != "pret":
        attente = travaux.Echec("preparation", "l'aperçu de cette version se prépare : relance la même commande dans une minute")
        attente.etape = str(vu.get("etape") or "")
        raise attente
    visee.garder(vise["commit"], travaux.SANS_GESTE)
    return f"apercu.{vu['adresse']}"


def attendre(vise, secondes, preparer=visee.preparer, dire=lambda _etape: None, pause=time.sleep):
    """Comme `servie`, en laissant à l'aperçu ce temps pour se préparer. `dire(etape)` à chaque regard ; `pause(secondes)` vraie : on n'attend plus."""
    fin, demande = time.monotonic() + secondes, False

    def une_fois(commit):
        nonlocal demande
        if demande and (vu := visee.apercu(commit))["etat"] == "echec":
            return vu
        if demande:  # éteint, ou remplacé pendant l'attente : ne pas le redemander en boucle
            raise travaux.Echec("apercu", "l'aperçu s'est éteint avant d'être prêt : recommence")
        demande = True
        return preparer(commit)

    while True:
        try:
            return servie(vise, une_fois)
        except travaux.Echec as exc:
            if exc.raison != "preparation" or time.monotonic() > fin:
                raise
            demande = True  # en route : s'il échoue maintenant, cela se dit, et ne se relance pas tout seul
            dire(exc.etape)
            if pause(REGARD):
                raise travaux.Echec("arret", "arrêté avant que l'aperçu soit prêt") from None


def adresse(dite):
    """L'adresse entière de ce qui est tapé : un chemin de l'app, ou une adresse du projet."""
    siennes = travaux.adresses()
    if not siennes:
        raise travaux.Echec("demande", "ce projet n'a aucune adresse à ouvrir : [jumelage] adresses (docs/reglages.md)")
    return (dite if "://" in dite else siennes[0] + "/" + dite.lstrip("/")), siennes


def ouvrir(tache, vise, vue, dite="/", ident="", position=None):
    """L'app, ouverte pour cette tâche sur cette version (`voulue`) que choisit ce cookie (`servie`) : ce que la machine en voit, « machine » et « version »
    en plus. Echec : ce qui l'empêche."""
    (ici, siennes), ident = adresse(dite), ident or machine()
    demande = {"adresse": ici, "adresses": siennes, "vue": vue and {"nom": reglages.TEMOIN_VUE, "valeur": vue}, "position": position}
    en_clair = visee.en_clair(vise) if vise else ""
    vu = travaux.demander(ident, tache, "ouvrir", demande, version=en_clair, fiche=visee.fiche(vise))
    return {**vu, "machine": registre.machines()[ident]["infos"]["nom"], "version": en_clair}
