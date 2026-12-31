"""L'état de l'aperçu d'un module qui n'en sert qu'UN à la fois : ce qu'il en dit, et ce qui tourne vraiment.

C'est le premier protocole, tenu tel quel pour les modules qui le suivent. Un module neuf en sert plusieurs : apercu/ouverts.py.

L'outil ne sait servir aucun commit : un module du projet le fait, qui déclare la capacité « apercu » (socle/modules.py). Ce
fichier est leur protocole. Le module apporte la commande `atboard apercu` (l'outil la lui passe telle quelle : apercu/commande.py) :

    atboard apercu <sha> --detache    prépare ce commit, puis le sert ; rend la main dès que la préparation est partie
    atboard apercu stop               éteint l'aperçu

et dit où il en est par `ecrire(...)`, dans un fichier (`reglages.APERCU_STATE`) que la page, la liste des tâches et les règles
de fusion lisent par `constater()` :

    etat       « preparation », « pret », « echec », « arrete » ; « aucun » tant que rien n'est écrit
    etape      où en est la préparation : « version », « construction », « dependances », « demarrage », « chauffe »
    sha        le commit, sha complet ; `libelle`, `branche`, `pr` : ce que la page en dit
    debut      quand la préparation a commencé ; `pret` : quand l'aperçu l'a été (heures ISO, UTC)
    adresse    « a.b.c » : le serveur de CET aperçu écoute sur 127.a.b.c (`reglages.ADRESSE_RE`), au port `[apercu] port_local`
               (`reglages.APERCU_PORT` ; 0 : le même port que `main`) : c'est là que nginx le relaie. Le navigateur qui le choisit
               le retient dans un cookie (versions/apercus.py) et nginx ne relaie que l'adresse active (`set_active_address`) :
               un aperçu remplacé devient « éteint », jamais un autre commit sous le même choix
    servi      vrai dès que son serveur répond : la page propose de l'ouvrir avant même qu'il soit prêt
    message    pourquoi il a échoué ; `journal`, facultatif : la fin de celui de la préparation, que lit l'agent qui l'a demandée
    maj        quand l'état a été écrit (posé ici)
    habituel   pendant la préparation : combien de secondes cela prend d'ordinaire (posé ici, par apercu/durees.py)

Deux unités de systemd font foi : la préparation (`reglages.APERCU_PREP`) et le serveur de l'aperçu (`reglages.APERCU_UNIT`),
que le module lance sous ces noms. Une préparation morte en route a échoué ; un aperçu dont le serveur s'est éteint n'est
plus prêt, quoi que dise le fichier.
"""

import os

from atboard.apercu import bornes, durees
from atboard.socle import commun, reglages, systeme


def lire():
    """Ce que le module a écrit ; {} s'il n'y a rien, ou s'il suivait l'autre protocole (apercu/ouverts.py)."""
    state = commun.lire_json(reglages.APERCU_STATE)
    return {} if "apercus" in state else state


def constater():
    """Le même, confronté à ce qui tourne : une préparation morte en route a échoué, un aperçu éteint n'est plus prêt."""
    state = lire()
    if not state:
        return {"etat": "aucun"}
    prep, serve = systeme.peuple(f"{reglages.APERCU_PREP}.service"), systeme.peuple(reglages.APERCU_UNIT)
    if state.get("etat") == "preparation" and not prep:
        state.update(etat="echec", message=state.get("message") or "préparation interrompue")
    if state.get("etat") == "pret" and not serve:
        state["etat"] = "arrete"
    state["servi"] = bool(state.get("servi")) and serve
    if state["etat"] == "preparation":
        state["habituel"] = durees.habituel(state)
    return state


def ecrire(**changes):
    """(le module du projet) Ajoute ces champs à l'état. `_garder=False` : repart d'un état vide, pour un autre commit."""
    state = lire() if changes.pop("_garder", True) else {}
    if changes.get("etape") == "construction":
        state["a_construit"] = True
    if changes.get("etat") == "pret" and state.get("etat") == "preparation":
        durees.retenir({**state, **changes})
    if changes.get("etat") == "echec":
        bornes.echouer(changes.get("sha") or state.get("sha"), changes.get("message"), changes.get("journal"))
    elif changes.get("etat") == "pret":
        bornes.reussir(changes.get("sha") or state.get("sha"))
    commun.ecrire_json(reglages.APERCU_STATE, {**state, **changes, "maj": commun.now_iso()}, indent=None)


def set_active_address(adresse):
    """(le module du projet) L'adresse de l'aperçu servi (None : aucun) : un fichier vide à son nom, témoin lu par nginx."""
    os.makedirs(reglages.APERCU_ACTIF, exist_ok=True)
    os.chmod(reglages.APERCU_ACTIF, 0o755)
    for old in os.listdir(reglages.APERCU_ACTIF):
        if old != adresse:
            os.remove(f"{reglages.APERCU_ACTIF}/{old}")
    if adresse:
        os.close(os.open(f"{reglages.APERCU_ACTIF}/{adresse}", os.O_WRONLY | os.O_CREAT, 0o644))


def apercu_target():
    """Le commit (sha complet) que sert l'aperçu, ou None."""
    state = constater()
    return state.get("sha") if state.get("etat") == "pret" else None
