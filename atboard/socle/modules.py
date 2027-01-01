"""Les modules d'un projet : ce qu'il ajoute à l'outil sans que l'outil le connaisse.

Un module est un paquet Python du dépôt du projet, nommé dans ses réglages (`[modules]` : `chemins`, `noms`). Chargé au
démarrage de chaque programme de l'outil, il a une fonction `brancher()` qui déclare ce qu'il apporte :

    modules.commande("carte", "mon_module.carte:cmd_carte", "une ligne d'aide")   une commande `atboard carte`
    modules.brancher("donnees", fonction)       fonction(donnees) complète ce que la page reçoit du projet
    modules.brancher("carte", fonction)         fonction(carte, branche, tache) complète la carte d'une branche
    modules.brancher("menage", fonction)        fonction() au ménage de la nuit
    modules.brancher("worktree_cree", fonction)     fonction(chemin) après la création d'un worktree
    modules.brancher("worktree_retire", fonction)   fonction(nom) après son retrait
    modules.brancher("brief", fonction)         fonction(moment, depuis) rend les lignes que le projet met en tête du point du matin et du
                                                bilan du soir (discord/point.py) : son retour compte, comme celui du suivant
    modules.brancher("impact", fonction)        fonction(commit, fichiers) rend les composants du projet, par leur nom, et les liens entre
                                                fichiers qu'aucun import ne montre, ou un graphe déjà calculé (impact/projet.py)
    modules.route("POST", "/__vue/photo", fonction, origine="app")
                                                fonction(handler, chemin) répond à cette adresse du service de la page ; une
                                                adresse qui finit par « / » vaut pour tout ce qui commence ainsi. `origine` dit
                                                d'où la requête doit venir, et le service la garde AVANT d'appeler la fonction :
                                                « page » (défaut) : comme les routes de la page (une session ; en écriture,
                                                l'origine de la page et le propriétaire) ; « app » : depuis l'app du projet, à
                                                son origine à elle (une session, l'origine de l'app, jamais un autre site) — la
                                                fonction vérifie ce qui lui est propre
                                                Depuis l'app, nginx ne relaie au service que les adresses « /__vue/… » : une
                                                route « app » s'y range. Il y dit, lui seul, ce que ce navigateur regarde
                                                (l'en-tête `X-Atboard-Vue`), et le service refuse une route « app » qui n'en vient
                                                pas : sa fonction le lit dans handler.vue (« main », ou « apercu.<adresse> »).
                                                La fonction trouve qui demande dans handler.compte et handler.proprietaire,
                                                lit le corps par handler.read_body(limite) ou handler.corps(), répond par
                                                handler.send(code, corps) (versions/service.py)
    modules.declarer("apercu")                  ce que le projet sait faire en plus, et que la page montre alors : « apercu »
                                                (servir un commit à l'essai), « captures » (des images avant/après)
                                                `gratuit=True` : rien de payant ni de limité ne s'y emploie, l'outil peut donc s'en
                                                servir sans qu'on le demande ; `modules.apercus` le prend aussi. Sans lui, jamais
    modules.apercus("mon_module.apercu:preparer", "mon_module.apercu:ranger")
                                                le projet sait servir PLUSIEURS commits à la fois : déclare « apercu », et dit la
                                                fonction qui en prépare un, preparer(sha, adresse), et celle, facultative, qui range
                                                après qu'il s'est éteint, ranger(sha) (apercu/ouverts.py). `atboard apercu` est alors
                                                une commande de l'outil
    modules.livraison("mon_module.livrer:preparer", basculer="mon_module.livrer:basculer", bascule=False, revenir="mon_module.livrer:revenir")
                                                le projet prend la suite d'une mise à jour préparée, sans aucun agent : preparer(livraison)
                                                reçoit le commit exact, ses composants, ce qui part et ce qui reste (versions/livrer.py).
                                                `basculer`, facultative : la page propose « Mettre en production » quand le module a noté qu'il
                                                est prêt, et l'appelle, avec l'accord du propriétaire. `bascule` : `preparer` met elle-même en
                                                production, et le bouton de la page le dit. `revenir`, facultative : la page propose « Revenir en
                                                arrière » sur chaque composant, et l'appelle, avec l'accord du propriétaire et la version à
                                                remettre (versions/revenir.py). Le module rend compte par
                                                livraison.registre.noter : prêt, en cours, réussie, échouée, revenue en arrière
    modules.lecture("interne", "mon_module.agent:lire")
                                                lit ce qu'écrit un agent que le projet a déclaré (`[connecteurs.interne]`) : lire(ligne) rend
                                                ses sous-agents, ses étapes, son action, ou None si la ligne est sa réponse (moteurs/declare.py)
    modules.lab("cible", "atelier", genre="processus", motif="atelier")
                                                ce que le Lab mesure en plus, s'il est allumé : une « cible », un « scenario », un « budget »,
                                                une « mesure » (docs/lab.md, lab/cibles.py). Éteint, rien n'en est lu

Dans le crochet de création d'un worktree, ce qu'un module écrit sur sa sortie va à la sortie d'erreur : celle du crochet
est le chemin du worktree, et rien d'autre.

Un module qui échoue ne casse pas l'outil : son erreur est dite, et l'outil continue sans ce qu'il apportait.
"""

import importlib
import sys
import threading

from atboard.socle import commun, reglages

POINTS = ("donnees", "carte", "menage", "worktree_cree", "worktree_retire", "brief", "impact", "tests")
_branches = {point: [] for point in POINTS}
_commandes = {}  # nom → (« module:fonction », aide)
_routes = []  # (méthode, adresse, fonction, origine)
ORIGINES = ("page", "app")
MACHINE = "machine"  # à l'outil seul, pas aux modules d'un projet : le compagnon d'une machine jumelée, sans session (jumelage/porte.py)
_capacites = set()
CAPACITES = ("apercu", "captures")
_gratuites = set()  # celles que leur module déclare sans rien de payant ni de limité : l'outil peut s'en servir sans qu'on le demande
_apercus = []  # (préparer, ranger), des chemins « module:fonction » ; vide : aucun module n'en sert plusieurs
_livraison = []  # (préparer, bascule, basculer, revenir), des chemins « module:fonction » ; vide : la page lance une tâche d'agent
_lectures = {}  # connecteur déclaré → « module:fonction »
_lab = []  # (sorte, nom, ce que le module en dit)
LAB = ("cible", "scenario", "budget", "mesure")
_charges = False


def commande(nom, chemin, aide=""):
    _commandes[nom] = (chemin, aide)


def brancher(point, fonction):
    if point not in _branches:
        raise ValueError(f"point inconnu : {point}")
    _branches[point].append(fonction)


def declarer(capacite, gratuit=False):
    if capacite not in CAPACITES:
        raise ValueError(f"capacité inconnue : {capacite}")
    _capacites.add(capacite)
    if gratuit is True:
        _gratuites.add(capacite)


def apercus(preparer, eteindre="", gratuit=False):
    _apercus[:] = [(preparer, eteindre)]
    _gratuites.discard("apercu")  # la déclaration vaut pour cette façon de préparer, pas pour celle d'un autre module
    declarer("apercu", gratuit)


def plusieurs_apercus():
    """(préparer, ranger) du module qui sert plusieurs aperçus à la fois, ou None : aucun, ou un seul commit à la fois."""
    charger()
    return _apercus[0] if _apercus else None


def gratuite(capacite):
    """Son module déclare-t-il qu'elle ne passe par aucun service payant ou limité ? L'outil ne peut pas le deviner : rien de dit vaut non."""
    charger()
    return capacite in _gratuites


def livraison(preparer, bascule=False, basculer="", revenir=""):
    _livraison[:] = [(preparer, bascule is True, "" if bascule is True else basculer, revenir)]


def livreur():
    """(« module:fonction », bascule) du module qui prend la suite d'une mise à jour préparée, ou None."""
    charger()
    return _livraison[0][:2] if _livraison else None


def basculeur():
    """« module:fonction » de celle qui met en production, une fois l'accord donné sur la page ; vide : aucune."""
    charger()
    return _livraison[0][2] if _livraison else ""


def remetteur():
    """« module:fonction » de celle qui remet la version d'avant d'un composant, une fois l'accord donné sur la page ; vide : aucune."""
    charger()
    return _livraison[0][3] if _livraison else ""


def lecture(connecteur, chemin):
    _lectures[connecteur] = chemin


def lecteur(connecteur):
    """La fonction qui lit ce qu'écrit l'agent de ce connecteur, ou None ; celle qui ne s'importe pas se dit, et l'agent se lit sans elle."""
    charger()
    if connecteur not in _lectures:
        return None
    module, _, fonction = _lectures[connecteur].partition(":")
    try:
        return getattr(importlib.import_module(module), fonction)
    except Exception as exc:  # noqa: BLE001
        commun.dire(f"module (lecture) : {type(exc).__name__} : {exc}")
        return None


def lab(sorte, nom, valeur=None, /, **dit):
    if sorte not in LAB:
        raise ValueError(f"le Lab ne connaît pas : {sorte}")
    _lab.append((sorte, nom, dit if valeur is None else valeur))


def du_lab(sorte):
    """[(nom, ce qu'en dit le module)] : au Lab de le vérifier."""
    charger()
    return [(nom, dit) for s, nom, dit in _lab if s == sorte]


def capacites():
    """Ce que les modules du projet ont déclaré savoir faire."""
    charger()
    return frozenset(_capacites)


def route(methode, adresse, fonction, origine="page"):
    if origine not in (*ORIGINES, MACHINE):
        raise ValueError(f"origine inconnue : {origine}")
    _routes.append((methode.upper(), adresse, fonction, origine))


def oublier_routes(*adresses):
    """Ces adresses ne répondent plus. Une liste neuve : une requête en cours peut lire l'ancienne."""
    global _routes
    _routes = [r for r in _routes if r[1] not in adresses]


def charger():
    """Importe les modules du projet, une fois. Rien n'est chargé sans réglage : les tests et un outil nu n'en ont pas."""
    global _charges
    if _charges:
        return
    _charges = True
    for chemin in reglages.MODULES_CHEMINS:
        if chemin not in sys.path:
            sys.path.insert(0, chemin)
    for nom in reglages.MODULES_NOMS:
        try:
            importlib.import_module(nom).brancher()
        except Exception as exc:  # noqa: BLE001  le module d'un projet ne doit jamais empêcher l'outil de démarrer
            commun.dire(f"module « {nom} » pas chargé : {type(exc).__name__} : {exc}")


def commandes():
    """{nom: (« module:fonction », aide)} des commandes qu'ajoutent les modules."""
    charger()
    return dict(_commandes)


def appeler(point, *args):
    """Appelle ce que les modules ont branché là ; l'échec de l'un est dit et n'arrête pas les autres."""
    charger()
    for fonction in _branches[point]:
        try:
            fonction(*args)
        except Exception as exc:  # noqa: BLE001
            commun.dire(f"module ({point}) : {type(exc).__name__} : {exc}")


def rassembler(point, *args, delai=20):
    """[ce que rend chaque fonction branchée là], dans l'ordre. Celle qui échoue, ou n'a pas répondu en `delai` secondes, est dite et
    laissée de côté : ce qui attend ces retours part de toute façon. Chacune tourne donc dans un fil à part, qu'on sait abandonner."""
    charger()
    rendus = []
    for fonction in _branches[point]:
        rendu = []

        def appel(fonction=fonction, rendu=rendu):
            try:
                rendu.append(fonction(*args))
            except Exception as exc:  # noqa: BLE001
                commun.dire(f"module ({point}) : {type(exc).__name__} : {exc}")

        fil = threading.Thread(target=appel, daemon=True)
        fil.start()
        fil.join(delai)
        if fil.is_alive():
            commun.dire(f"module ({point}) : rien au bout de {delai} s, la suite part sans lui")
        rendus += rendu[:1]
    return rendus


def trouver_route(methode, chemin):
    """(fonction, origine) de ce qu'un module a branché sur cette adresse, ou None. C'est au service de garder la route
    selon son origine avant d'appeler la fonction."""
    charger()
    for m, adresse, fonction, origine in _routes:
        if m == methode and (chemin == adresse or adresse.endswith("/") and chemin.startswith(adresse)):
            return fonction, origine
    return None


def branches(point):
    charger()
    return bool(_branches[point])
