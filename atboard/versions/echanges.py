"""Ce que le propriétaire dit à un agent depuis la page : lancer une tâche, écrire, lire, régler, fermer."""

import json
import os
import threading
import time
from collections import defaultdict

from atboard import conversations
from atboard.chantiers import registre as chantiers
from atboard.contexte import fiche
from atboard.pr import decider
from atboard.socle import commun, comptes, depot, reglages, systeme
from atboard.taches import depart, discussions, lancement, nommer, registre, veille
from atboard.versions import cartes, gardees, lancer

MAX_MESSAGE = 12000


def setting_args(compte, modele, effort):
    """(options d'`atboard`, erreur) d'un modèle et d'une réflexion demandés par la page ; rien de demandé : aucune option."""
    if modele and modele not in comptes.modeles(compte):
        return [], f"{comptes.nom(compte)} n'a pas ce modèle"
    if effort and effort not in reglages.EFFORTS:
        return [], "réflexion inconnue"
    return [f"--{key}={value}" for key, value in (("modele", modele), ("effort", effort)) if value], None


def _en_plus(compte, discussion, chantier, points):
    """(options d'`atboard tache`, erreur) : ce qui ne se découvre pas une fois la tâche en route se refuse ici."""
    if discussion and (refus := discussions.refus(compte)):
        return [], refus
    try:
        chantier = chantiers.nom_propre(chantier) if chantier else ""
        points = [{"genre": p["genre"], "texte": fiche.propre(p["texte"])} for p in points]
    except (ValueError, KeyError, TypeError) as exc:
        return [], str(exc) if isinstance(exc, ValueError) else "fiche illisible"
    if len(points) > fiche.OUVERTS or any(p["genre"] not in fiche.GENRES for p in points):
        return [], "fiche illisible"
    return [*(["--discussion"] if discussion else []), *([f"--chantier={chantier}"] if chantier else []), *([f"--fiche={json.dumps(points, ensure_ascii=False)}"] if points else [])], None


def en_plus(data):
    """Ce que la saisie ajoute à une tâche ordinaire, pour `launch_task` ; rien d'une page restée ouverte depuis la version d'avant."""
    points = data.get("points")
    dits = {"discussion": data.get("discuter") is True, "chantier": str(data.get("chantier") or ""), "points": points if isinstance(points, list) else []}
    return {k: x for k, x in dits.items() if x}


def launch_task(consigne, compte, titre="", modele="", effort="", fichiers=(), cle="", brouillon="", livraison=False, discussion=False, chantier="", points=()):
    """({"tache", "titre"}, erreur) : le nom est retenu ici, pour que la page suive le départ (read_conversation). `cle` : le
    même envoi, refait parce que sa réponse s'est perdue en route, ne lance pas une seconde tâche. `brouillon` : la marque de celui qui part.
    `livraison` : sa question sera l'accord de mettre en production (pr/decider.py). `discussion` : une conversation sans branche. `chantier` : son
    nom, neuf ou non. `points` : ce que sa fiche dit déjà, [{genre, texte}]."""
    consigne, titre = conversations.propre(consigne or ""), " ".join(conversations.propre(titre or "").split())
    if not 10 <= len(consigne) <= MAX_MESSAGE:
        return None, "consigne de 10 à 12 000 caractères"
    if compte not in comptes.tous():
        return None, "compte inconnu"
    if not systeme.pret(compte):
        return None, f"le programme de {comptes.nom(compte)} n'est pas installé sur la machine"
    if len(titre) > 90:
        return None, "titre de 90 caractères au plus"
    options, err = setting_args(compte, modele, effort)
    suite, refus = _en_plus(compte, discussion, chantier, points)
    if err or refus:
        return None, err or refus
    # Son nom se cherche avant de fermer la porte aux autres lancements : quelques secondes. Le même envoi refait n'en cherche pas un second.
    titre = titre or ("" if depart.deja(cle) else nommer.nommer(consigne, compte))
    dit, brouillon = titre or conversations.titrer(consigne)[0], conversations.brouillons.reconnaitre(brouillon, consigne, fichiers)
    with _ecritures[""]:
        partie = depart.deja(cle)
        if partie:
            dit = registre.reg_read(partie).get("titre") or dit
            if depart.lire(partie).get("etat") != "demarre":  # sinon, `atboard tache` le fera quand elle sera là
                conversations.brouillons.envoyes(cle)
            return {"tache": partie, "titre": dit}, None
        chemins, err = conversations.chemins_joints(conversations.BROUILLON, fichiers)  # après : déjà partie, elle les a emportés
        if err:
            return None, err
        name = lancement.reserver(nommer.base(consigne, titre), cle, brouillon)
    err = lancer.in_unit(f"{reglages.PREFIXE}-lance-{name}-{int(time.time())}", "tache", "--reserve", f"--nom={name}", "--compte", compte, *options,
                         *([f"--titre={titre}"] if titre else []), *(f"--joindre={c}" for c in chemins),
                         *([f"--brouillon={brouillon}"] if brouillon else []), *(["--livraison"] if livraison else []), *suite, "--", consigne)  # fmt: skip
    if err:
        depart.effacer(name)
        return None, err
    gardees.expire_payload()
    return {"tache": name, "titre": dit}, None


def drafts():
    """Les brouillons du propriétaire, sauf ceux dont la tâche part à l'instant, ou est déjà partie."""
    partis = depart.brouillons_partis()
    return [b for b in conversations.brouillons.lister() if conversations.brouillons.marque(b) not in partis and not depart.deja(b.get("cle"))]


def save_draft(data):
    """(ce que rend `enregistrer`, erreur). Celui d'un envoi déjà pris, dont la réponse s'était perdue, ne se garde pas : {"partie":
    sa tâche, "titre"}, pour que la page la suive."""
    partie = depart.deja(str(data.get("cle") or ""))
    if partie:
        return {"partie": partie, "titre": registre.reg_read(partie).get("titre") or str(data.get("titre") or "") or conversations.titrer(str(data.get("texte") or ""))[0]}, None
    return conversations.brouillons.enregistrer(data)


def task_path(name):
    """Le worktree de cette tâche, ou None : nom refusé, ou dossier absent."""
    if not reglages.NAME_RE.match(name or ""):
        return None
    return next((prefix + name for prefix in reglages.WT_PREFIXES if os.path.isdir(prefix + name)), None)


_ecritures = defaultdict(threading.Lock)  # par tâche : un second message attend la reprise du premier, au lieu de la tuer


def task_commands(name):
    """Ce que « /nom » lance dans la session de cette tâche ; rien si elle est arrêtée, ou hors de portée de la page."""
    path = task_path(name)
    if not path or not systeme.session_alive(path, systeme.processes()[0]) or not conversations.joignable(name):
        return []
    return conversations.commandes(path)


def passer_la_main(name, path, compte):
    """Pourquoi ce compte ne peut pas prendre la suite de cette tâche ; None s'il le peut : la session de l'autre est fermée."""
    if not systeme.pret(compte):
        return f"le programme de {comptes.nom(compte)} n'est pas installé sur la machine"
    if refus := discussions.refus(compte) if depot.en_lecture(path) else "":
        return refus
    if not systeme.session_alive(path, systeme.processes()[0]):
        return None
    fait = conversations.fermer(name)
    return {"close": None, "occupee": "l'agent travaille encore : arrête-le, ou attends qu'il ait fini"}.get(fait, "sa session tourne dans l'app Claude : ferme-la là-bas d'abord")


def write_to_task(name, message, modele="", effort="", fichiers=(), compte=""):
    """(état, erreur) : « envoye » dans la session vivante (« regle » : le modèle ou la réflexion seuls), « reprise » si elle
    était arrêtée. Le réglage passe d'abord : le message part avec lui. « non_regle » et l'erreur : le réglage seul a échoué, le
    message passerait sans lui. Les fichiers joints y sont nommés par leur chemin. `compte` : un autre que celui de la conversation
    prend la suite, avec ce message."""
    path = task_path(name)
    if not path:
        return None, "tâche inconnue"
    message = (message or "").strip()
    if len(message) > MAX_MESSAGE:
        return None, "message de 12 000 caractères au plus"
    found = conversations.journal(path)
    ici = found[0] if found else systeme.compte_connu(registre.reg_read(name).get("compte"))
    if compte and compte not in comptes.tous():
        return None, "compte inconnu"
    passe = bool(compte) and compte != ici
    if passe and not (message or fichiers):
        return None, "dis-lui quoi faire : c'est un autre compte qui prend la suite"
    commande = None
    if fichiers:
        err = conversations.rapatrier(name, fichiers)
        message, err = (None, err) if err else conversations.avec_jointes(name, message, fichiers)
        if err:
            return None, err
    elif not passe:
        commande = conversations.commande_de(path, message)
    options = []
    if modele or effort:
        options, err = setting_args(compte if passe else ici, modele, effort)
        if err:
            return None, err
    with _ecritures[name]:
        if passe:
            if err := passer_la_main(name, path, compte):
                return None, err
            options.append(f"--compte={compte}")
        if systeme.session_alive(path, systeme.processes()[0]):
            if not (message or options):
                return None, "la session tourne déjà"
            etat, err = "envoye" if message else "regle", conversations.regler(name, modele or None, effort or None) if options else None
            if err and message and conversations.libre(name):
                return "non_regle", err
            if message and not err:
                err = conversations.commander(name, commande) if commande else conversations.envoyer(name, message)
        elif depart.en_route(name):
            return None, depart.EN_ROUTE
        else:
            etat, err = "reprise", lancer.in_unit(f"{reglages.PREFIXE}-reprise-{name}-{int(time.time())}", "reprendre", name, *options,
                                                  *([f"--consigne={message}"] if message else []), wait=True)  # fmt: skip
    if err:
        return None, err
    gardees.expire_payload()
    return etat, None


def answer(name, ident, vue, reponse):
    """(ce qu'il en est, erreur) d'une réponse à CETTE demande de Claude Code, telle que la page l'a montrée (`vue` : son empreinte).
    Le mot d'un refus part avec lui ; celui d'une autorisation, juste après, comme un message."""
    if not task_path(name):
        return None, "tâche inconnue"
    err = conversations.attentes.repondre(name, ident, vue, reponse)
    if err:
        return None, err
    gardees.expire_payload()
    mot = conversations.propre(reponse["mot"]) if reponse.get("decision") == "oui" else ""
    return {"etat": "repondue", "mot_pas_parti": conversations.envoyer(name, mot) if mot else None}, None


def read_conversation(name):
    """Les messages de la conversation d'une tâche, ou None."""
    if not reglages.NAME_RE.match(name or ""):
        return None
    parti = depart.constater(name)
    if parti:
        return {"messages": [], "actions_en_cours": 0, "tache": name, "joignable": False, **parti}
    found = _in_conversation(name, conversations.lire)
    return {**decider.avec_sa_demande(name, found), "tache": name, "joignable": bool(conversations.joignable(name))} if found else None


def _in_conversation(name, read):
    """Ce que `read(dossier, session vivante)` trouve dans la conversation de cette tâche. Son journal survit au worktree retiré."""
    path = task_path(name)
    alive = bool(path) and systeme.session_alive(path, systeme.processes()[0])
    return next((x for c in ([path] if path else [prefix + name for prefix in reglages.WT_PREFIXES]) if (x := read(c, alive)) is not None), None)


def read_subagent(name, ident):
    """La conversation d'un sous-agent de cette tâche, ou None."""
    return _in_conversation(name, lambda c, alive: conversations.lire_sous_agent(c, ident, alive)) if reglages.NAME_RE.match(name or "") else None


def read_actions(name, message, ident=None):
    """{"actions"} : ce que l'agent (ou ce sous-agent) a fait juste avant ce message ; « fin » : depuis le dernier. None s'il n'y est pas."""
    faites = _in_conversation(name, lambda c, alive: conversations.actions(c, message, alive, ident)) if reglages.NAME_RE.match(name or "") else None
    return None if faites is None else {"actions": faites}


def interrupt(name):
    """(ce qui s'est arrêté, erreur). Pas pendant qu'un message s'écrit : il partirait, ou se mêlerait à l'arrêt."""
    path = task_path(name)
    if not path:
        return None, "tâche inconnue"
    with _ecritures[name]:
        fait, err = conversations.interrompre(name, path)
    if not err:
        gardees.expire_payload()
    return fait, err


def put_to_sleep(name, malgre=False):
    """(ce qu'il en est, erreur) d'une mise en veille au geste (conversations/fermeture.py) ; déjà fermée, elle l'est. `t` : quand, pour
    que la page sache quelles données l'ignorent encore."""
    path = task_path(name)
    if not path:
        return None, "tâche inconnue"
    with _ecritures[name]:
        if depart.en_route(name):
            return None, depart.EN_ROUTE
        ouverte = systeme.session_alive(path, systeme.processes()[0])
        fait, err = veille.endormir(name, path, malgre) if ouverte else ({"etat": "veille", "arret": None}, None)
    gardees.expire_payload()  # refusée en route, elle a pu s'arrêter
    return fait and {**fait, "t": int(time.time())}, err


def close_conversation(pr):
    """Après la fusion, ou le commit posé sur main (poser.py), la conversation de la tâche n'a plus d'objet : elle se ferme dès que
    l'agent a fini son tour (30 min au plus). « close », ou None s'il n'y a rien à fermer ; c'est déjà sur main, rien ici ne doit
    le dire en échec."""
    try:
        name, path = next(((n, p) for n, p, b in cartes.task_worktrees() if b == pr.get("headRefName")), (None, None))
        if pr.get("isCrossRepository") or not reglages.NAME_RE.match(name or ""):
            return None
        if not conversations.joignable(name):  # ouverte depuis l'app Claude : `clore` n'y peut rien
            return None
        err = lancer.in_unit(f"{reglages.PREFIXE}-clore-{name}-{int(time.time())}", "clore", name, "--attendre", "1800")
    except Exception as exc:  # noqa: BLE001
        err = type(exc).__name__
    if err:
        commun.dire(f"clore après {'la PR #' + str(pr['number']) if pr.get('number') else 'le commit posé'} : {err}")
    return None if err else "close"
