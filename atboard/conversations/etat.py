"""Où en est une conversation, et ses messages."""

import json
import os
import re
import time

from atboard.conversations import attentes, avancement, contenu, copie, fil, presentation, sous_agents, transcription
from atboard.socle import cache, commun, comptes, reglages, systeme

PLAFOND_RESUME = 16 << 20
PLAFOND_LIRE = 96 << 20  # du temps, pas de la mémoire (transcription.BLOC) ; un journal plein d'images a peu de messages par Mo


def _question(texte):
    """La dernière phrase interrogative du dernier paragraphe, ou None."""
    paragraphes = [p for p in re.split(r"\n\s*\n", re.sub(r"```.*?(?:```|$)", " ", texte, flags=re.S)) if p.strip()]
    if not paragraphes:
        return None
    phrases = []
    for ligne in paragraphes[-1].splitlines():
        phrases += re.split(r"(?<=[.!?…])[»”\")*_]*\s+(?=[^\s?!:;»])", presentation.allege(ligne))
    for phrase in reversed(phrases):
        if re.search(r"\?[\s»”\")*_]*$", phrase):
            return commun.court(phrase.strip(), 400)
    return None


def _etat(faits):
    """Ce que disent les faits, indépendamment de l'heure : gardé tant que le journal n'a pas bougé."""
    tour = texte = mid = url = demande = modele = effort = contexte = None
    appel = dernier_appel = None
    duree, coupe, dernier = transcription.CACHE_COURT, False, 0.0
    delegue, lancees, fonds, arrets = False, {}, {}, {}  # il attend ses sous-agents ; les actions sans résultat ; les commandes de fond, et l'action qui en arrête une
    for f in faits:
        genre = f[0]
        if genre == "tour":
            tour, delegue = f[1], len(f) > 2
        elif genre == "agent":
            _, t, _, morceau, m = f
            texte = f"{texte}\n\n{morceau}" if m and m == mid else morceau
            mid, dernier = m, max(dernier, t)
        elif genre == "moi":
            demande, dernier = None, max(dernier, f[1])
        elif genre in ("outil", "note", "fin", "reponse"):
            dernier = max(dernier, f[1])
            if genre == "outil":
                lancees[f[2]] = (f[1], f[3])
        elif genre == "demande":
            demande = f[1:]
        elif genre == "rendu":
            tour, delegue = "travaille", False
            if demande and demande[0] in f[1]:
                demande = None
            for ident in f[1]:
                faite = lancees.pop(ident, None)
                if ident in arrets and ident not in f[2]:  # un arrêt refusé ou manqué la laisse tourner
                    fonds.pop(arrets[ident], None)
                if f[3] and faite:
                    fonds[f[3]] = faite
        elif genre == "fond_fini":
            fonds.pop(f[1], None)
        elif genre == "fond_arret":
            arrets[f[1]] = f[2]
        elif genre == "appel":
            _, t, m, d = f
            if m is None or m != dernier_appel:  # une réponse = plusieurs entrées : l'appel date de la première
                appel, dernier_appel = t, m
            duree, coupe = duree if d is None else d, False
        elif genre == "modele":
            _, modele, effort, jetons = f
            contexte = jetons or contexte
        elif genre == "compaction":
            coupe, contexte, dernier = True, None, max(dernier, f[1])
        elif genre == "url":
            url = f[1]
    if demande:  # une question à choix est un outil en cours : l'agent attend pourtant le propriétaire
        tour = "attend"
    question = None
    if tour == "attend":
        question = commun.court(presentation.allege(demande[1]), 400) or None if demande else _question(texte or "")
    action = list(lancees.values())[-1] if tour == "travaille" and lancees else None
    return {"tour": tour, "delegue": delegue, "action": {"texte": action[1], "t": int(action[0])} if action else None, "fonds": list(fonds.values()), "texte": texte, "question": question, "choix": demande and demande[2], "url": url, "dernier": dernier,
            "chaud": appel + duree if appel and duree and not coupe else None, "appel": bool(appel or coupe), "reponse": appel, "confies": sous_agents.dits(faits),
            "modele": modele, "effort": effort if effort in reglages.EFFORTS else None, "contexte": contexte}  # fmt: skip


def _attentes(chemin, statut, choix, entieres):
    """Ce que Claude Code attend du propriétaire : chaque demande, par son crochet ; à défaut, ce qui s'en devine."""
    tenues = attentes.de(os.path.basename(chemin.rstrip("/")))
    if tenues:
        return [contenu.montrer(d, entieres) for d in tenues]
    return contenu.sans_crochet(statut, choix)


def _depart(chemin, vivante):
    """Quand la session en cours a démarré ; None si elle est fermée. Ce qui travaillait avant elle s'est arrêté avec la précédente."""
    return (systeme.session_ouverte(chemin).get("startedAt") or 0) / 1000 if vivante else None


def _dit(chemin, compte, debut, mtime, s, vivante, fichier, entieres=False):
    # Claude Code tient l'état de sa session, à la seconde ; le journal, lui, ne sait pas qu'une autorisation est demandée.
    statut = systeme.statut_session(chemin) if vivante else None
    etat = "arretee" if not vivante else ("travaille" if statut == "travaille" else "attend") if statut else s["tour"] or "travaille"
    depuis = _depart(chemin, vivante)
    chaud, sous = s["chaud"], len(sous_agents.en_cours(fichier, depuis)) + sous_agents.nombre(s["confies"], depuis) if vivante else 0
    # Claude Code dit « au travail » tant qu'un sous-agent l'est, même quand l'agent les attend ou qu'on vient de l'arrêter, lui.
    delegue = etat == "travaille" and (s["delegue"] or sous > 0 and s["tour"] == "attend")
    return {
        "compte": compte,
        "debut": debut,
        "etat": etat,
        "detail": statut if statut in ("autorisation", "question", "arriere_plan") else "sous_agents" if delegue else None,  # ce qu'il attend
        "nb_sous_agents": sous,
        "dernier": int(s["dernier"] or mtime / 1e9),
        "chaud_jusqua": int(chaud) if chaud and chaud > time.time() else None,
        "question": s["question"] if etat == "attend" or etat == "arretee" and s["tour"] == "attend" else None,
        "attentes": _attentes(chemin, statut, s["choix"], entieres) if vivante else [],
        "extrait": commun.court(presentation.allege(s["texte"]), 280) or None if s["texte"] else None,
        "url": s["url"],
        # Le modèle et la réflexion de la dernière réponse (pas ceux qu'on a demandés), et ce qu'un autre modèle relirait.
        "modele": s["modele"],
        "effort": s["effort"],
        "contexte": s["contexte"],
        "fenetre": fenetre(compte, s["modele"]) if s["modele"] and comptes.est_claude(compte) else None,
        # Quand le modèle a répondu pour la dernière fois : un réglage posé depuis n'est encore montré par aucune réponse.
        "reponse": round(s["reponse"], 3) if s.get("reponse") else None,
    }


# Claude Code résume la conversation de lui-même quand elle atteint sa « fenêtre » (`autoCompactWindow`) : 400 000 jetons
# par défaut sur les modèles à 1 M, ou ce que disent les réglages du compte, modèle par modèle d'abord (sa documentation :
# model-config, « Set the auto-compact window »). Sa ligne d'état compte de même : le contexte de la dernière réponse
# (jetons lus, écrits et relus du cache) sur cette fenêtre.
FENETRE_AUTO = 400_000
# De ces réglages, rien d'autre n'est gardé : le fichier peut porter un bloc `env`, et l'outil ne retient aucun identifiant.
REGLAGES_LUS = ("modelSettings", "autoCompactWindow")
_REGLAGES = {}  # {compte: (date du fichier, ce qu'il dit de la fenêtre)}


def _reglages(compte):
    fichier = os.path.join(reglages.PROFILS.get(compte) or reglages.PROFILS.get(reglages.COMPTE_CLAUDE) or reglages.CLAUDE_NATIF, "settings.json")
    try:
        date = os.stat(fichier).st_mtime_ns
    except OSError:
        return {}
    if _REGLAGES.get(compte, (None,))[0] != date:
        try:
            with open(fichier, encoding="utf-8") as f:
                lu = json.load(f)
        except (OSError, ValueError):
            lu = None
        _REGLAGES[compte] = (date, {k: lu[k] for k in REGLAGES_LUS if k in lu} if isinstance(lu, dict) else {})
    return _REGLAGES[compte][1]


def fenetre(compte, modele):
    """Le nombre de jetons auquel la conversation de ce compte, sur ce modèle, se résume d'elle-même."""
    dits = _reglages(compte)
    par_modele = dits.get("modelSettings") if isinstance(dits.get("modelSettings"), dict) else {}
    du_modele = par_modele.get(modele) if isinstance(par_modele.get(modele), dict) else {}
    for dit in (du_modele.get("autoCompactWindow"), dits.get("autoCompactWindow")):
        if isinstance(dit, int) and not isinstance(dit, bool) and dit >= 100_000:
            return dit
        if dit == "auto":
            break
    return FENETRE_AUTO


_RESUMES = cache.Recents()  # {fichier: (mtime, taille, état)}


def resume(chemin, vivante):
    """Où en est la conversation de ce worktree, ou None s'il n'en a pas."""
    trouve = transcription.journal(chemin)
    if not trouve:
        return None
    compte, fichier, mtime, taille = trouve
    garde = _RESUMES.get(fichier)
    if not garde or garde[:2] != (mtime, taille):

        def assez(faits):
            s = _etat(faits)
            return s["tour"] and s["texte"] and s["appel"]

        try:
            faits, _ = transcription.remonter(fichier, taille, assez, PLAFOND_RESUME)
        except OSError:
            return None
        garde = _RESUMES[fichier] = (mtime, taille, _etat(faits), transcription.debut(fichier))
    return _dit(chemin, compte, garde[3], mtime, garde[2], vivante, fichier)


def situation(chemin, vivante, veille=None):
    """resume(), pour une tâche dont on sait quand l'outil a fermé la session de lui-même (`veille`) : la question qui finissait son
    dernier message attend alors toujours sa réponse. Fermée autrement, il n'y a plus rien à attendre."""
    vu = resume(chemin, vivante)
    if not vu or vu["etat"] != "arretee":
        return vu
    endormie = (commun.epoch(veille) or 0) >= vu["dernier"]
    return {**vu, "veille": endormie, "question": vu["question"] if endormie else None}


def _lire(fichier, taille, vivante, limite, laterale=False):
    """(les faits, ce que la page montre du fil) : les `limite` derniers messages, du plus ancien au plus récent. `lot` : les sous-agents
    lancés avant un message, ou depuis le dernier (sous_agents.poser)."""
    # Un de plus que demandé : sinon le premier message rendu pourrait avoir des actions comptées à moitié.
    faits, entier = transcription.remonter(fichier, taille, lambda x: len(fil.messages(x, vivante)[0]) > limite, PLAFOND_LIRE, laterale)
    vus, reste, lot = fil.messages(faits, vivante)
    messages = [{**{k: v for k, v in m.items() if k != "faites"}, "actions": len(m["faites"])} for m in vus[-limite:]]
    return faits, {"messages": messages, "actions_en_cours": len(reste), "lot": lot, "tronque": not entier or len(vus) > limite}


def lire(chemin, vivante, limite=80):
    """resume(), les derniers messages, et ce qui travaille en ce moment : l'étape et l'action en cours, les sous-agents, les commandes de
    fond.

    Une conversation par agent, un seul fil pour la tâche : celle d'ici se lit dans son journal ; ce qui la précède, dit par un autre
    agent, vient de la copie (copie.py). `compte`, sur chaque message : qui la portait."""
    trouve = transcription.journal(chemin)
    if not trouve:
        return None
    compte, fichier, mtime, taille = trouve
    try:
        debut = transcription.debut(fichier)
        faits, vu = _lire(fichier, taille, vivante, limite)
    except OSError:
        return None
    depuis = _depart(chemin, vivante)
    confies, vifs = sous_agents.montrer(compte, fichier, faits, depuis)
    if any(not x.get("ouvre") and not x.get("resultat") for x in confies.values()):
        gardees = copie.conclusions(os.path.basename(chemin.rstrip("/")))
        confies = {cle: {**x, "resultat": gardees[cle]} if cle in gardees and not x.get("resultat") else x for cle, x in confies.items()}
    vu["messages"] = [{**m, "compte": compte} for m in sous_agents.poser(vu["messages"], confies)]
    if not vu["tronque"] and len(vu["messages"]) < limite:
        avant, vu["tronque"] = copie.precedents(chemin, fichier, vu["messages"], limite - len(vu["messages"]))
        vu["messages"] = avant + vu["messages"]
    s = _etat(faits)
    dit = _dit(chemin, compte, debut, mtime, s, vivante, fichier, True)
    fonds = [{"nom": nom, "t": int(t)} for t, nom in s["fonds"] if depuis is not None and t >= depuis and systeme.statut_session(chemin) != "repos"]
    actif = dit["etat"] == "travaille"
    return {**dit, **vu, "lot": [confies[cle] for cle in vu["lot"]], "action": s["action"] if actif else None, "avancee": avancement.etape(faits) if actif else None,
            "pourquoi": avancement.pourquoi(faits) if actif else None, "fonds": fonds, "sous_agents": vifs}  # fmt: skip


def lire_sous_agent(chemin, ident, vivante, limite=80):
    """La conversation d'un sous-agent : la consigne qu'il a reçue de l'agent, ses messages, son rapport."""
    trouve, depuis = transcription.journal(chemin), _depart(chemin, vivante)
    vu = trouve and sous_agents.trouver(trouve[1], ident, depuis)
    try:
        if vu:
            faits, dit = _lire(vu["journal"], os.path.getsize(vu["journal"]), False, limite, True)
        else:
            vu, faits = _d_un_autre(trouve, ident, depuis)
            vus, reste, lot = fil.messages(faits)
            dit = {"messages": [{**{k: v for k, v in m.items() if k != "faites"}, "actions": len(m["faites"])} for m in vus[-limite:]], "actions_en_cours": len(reste), "lot": lot, "tronque": len(vus) > limite}
    except OSError:
        return None
    if not vu:
        return None
    confies, _ = sous_agents.montrer(trouve[0], trouve[1], faits, depuis)  # il a pu en lancer, lui aussi
    dit["messages"], dit["lot"] = sous_agents.poser(dit["messages"], confies), [confies[cle] for cle in dit["lot"]]
    for m in dit["messages"]:
        m["qui"] = "consigne" if m["qui"] == "moi" else m["qui"]  # personne d'autre que l'agent ne lui parle
    return {**{k: v for k, v in vu.items() if k not in ("journal", "resultat")}, **dit}


def _d_un_autre(trouve, ident, depuis):
    """(ce qu'on sait de lui, ses faits) : le sous-agent d'un autre programme que Claude Code ; (None, []) s'il n'est pas de cette conversation."""
    if not trouve or not sous_agents.IDENT.match(ident or ""):
        return None, []
    compte, fichier, _, taille = trouve
    faits, _ = transcription.remonter(fichier, taille, lambda x: any(f[0] == "delegue" and f[2] == ident for f in x), PLAFOND_LIRE)
    vu = sous_agents.montrer(compte, fichier, faits, depuis, entiers=True)[0].get(ident)
    return (vu, sous_agents.relire(compte, ident, vu)) if vu and vu.get("ouvre") else (None, [])


def actions(chemin, uid, vivante, ident=None):
    """Ce qui s'est fait juste avant ce message (« fin » : depuis le dernier), une ligne par action ; None s'il n'est pas de cette
    conversation."""
    trouve, vif = transcription.journal(chemin), vivante and not ident  # personne n'écrit à un sous-agent
    if trouve and ident:
        vu = sous_agents.trouver(trouve[1], ident, _depart(chemin, vivante))
        if not vu:
            vu, faits = _d_un_autre(trouve, ident, _depart(chemin, vivante))
            return vu and fil.avant(faits, uid, True)
        trouve = vu and (None, vu["journal"], None, os.path.getsize(vu["journal"]))
    if not trouve:
        return None
    faits, entier = transcription.remonter(trouve[1], trouve[3], lambda x: fil.avant(x, uid, False, vif) is not None, PLAFOND_LIRE, bool(ident))
    return fil.avant(faits, uid, entier, vif)
