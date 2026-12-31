"""À la suite du relevé des jetons (`atboard jetons`, un minuteur, toutes les 2 min) : prévenir le propriétaire d'une tâche qui passe son
seuil d'alerte, arrêter l'agent de celle qui passe son seuil d'arrêt.

Un arrêt coupe le tour, puis les sous-agents, et n'est noté qu'une fois prouvé que plus rien ne travaille : un message en attente part
juste après un arrêt, un sous-agent coupé peut réveiller l'agent. S'il n'a pas pris, ou si l'agent se réveille ensuite, le relevé suivant
recommence. La session reste ouverte, les fichiers restent là. Une session qui n'est pas dans le tmux de l'outil n'est jamais arrêtée.

Puis les quotas des comptes au travail (quota.py)."""

import subprocess
import time
import urllib.parse

from atboard import conversations
from atboard.discord import niveaux
from atboard.jetons import releve
from atboard.seuils import accord, etat, quota, regle
from atboard.socle import ajustes, commun, depot, reglages

ESSAIS, PAUSE = 6, 2  # les coupures d'un même relevé, et les secondes laissées à ce qui repartirait
REPART = "l'agent se remet au travail après chaque arrêt"


def cmd_jetons(argv):
    fait = releve.cmd_jetons(argv)
    for quoi, veille in (("seuils", lambda: verifier(releve.lire())), ("quotas", quota.verifier)):  # les seuils d'abord : ils arrêtent
        try:
            veille()
        except (RuntimeError, OSError, subprocess.SubprocessError) as exc:  # le relevé, lui, est fait
            commun.dire(f"{quoi} : {type(exc).__name__} : {str(exc)[:200]}")
    return fait


def verifier(resume):
    alerte, arret = regle.seuils()
    dossiers = {w["nom"]: w["chemin"] for w in depot.worktrees()}
    bilans = {nom: b for nom in dossiers if (b := releve.de_tache(resume, nom)) and b["cout"] is not None}
    with etat.tenir() as e:
        for nom in [n for n in e["taches"] if n not in dossiers]:
            del e["taches"][nom]
        franchies = _alertes(e, bilans, alerte)
    for nom in franchies:
        niveaux.signaler("question", _alerte(nom, bilans[nom], alerte))
    for nom, bilan in bilans.items():
        try:
            _tenir_l_arret(nom, dossiers[nom], bilan, arret)
        except Exception as exc:  # noqa: BLE001  une session illisible ne laisse pas courir les autres
            commun.dire(f"seuil d'arrêt de {nom} : {type(exc).__name__} : {str(exc)[:200]}")


# ── L'alerte ───────────────────────────────────────────────────────────────────────────────────


def _alertes(e, bilans, alerte):
    """Les tâches qui viennent de franchir le seuil d'alerte ; chacune n'en est qu'une fois, sauf si un seuil plus haut que ce qu'elle
    coûtait alors est franchi à son tour. Quand le seuil vient de changer, ou au tout premier relevé, celles qui sont déjà au-dessus ne
    franchissent rien : la page le montre, personne n'est dérangé."""
    en_place, e["alerte"], franchies = e["alerte"] == alerte, alerte, []
    for nom, b in bilans.items() if alerte else ():
        if b["cout"] >= alerte and (etat.note(e, nom).get("alerte") or 0) < alerte:
            etat.note(e, nom)["alerte"] = b["cout"]
            franchies += [nom] if en_place else []
    return franchies


def _alerte(nom, bilan, alerte):
    titre = commun.court(commun.lire_json(f"{reglages.REGISTRE}/{nom}.json").get("titre") or nom.replace("-", " "))
    dit = regle.depense(bilan["cout"], regle.part_des_sous_agents(bilan), bool(bilan["sans_prix"]))
    return f"💸 **{titre}** passe ton seuil d'alerte de {regle.dollars(alerte)} : {dit}. L'agent continue. ([ouvrir](<{reglages.ADRESSE_PAGE}#ouvrir={urllib.parse.quote(nom, safe='')}>))"


# ── L'arrêt ────────────────────────────────────────────────────────────────────────────────────


def _tenir_l_arret(nom, chemin, bilan, arret):
    note = etat.de(nom)
    borne, pris = regle.limite(note, arret), regle.arret_tenu(note, arret)
    if note.get("arret") and not pris:  # le seuil a été relevé, ou éteint
        with etat.tenir() as e:
            etat.note(e, nom).pop("arret", None)
    if borne is None or bilan["cout"] < borne or not conversations.joignable(nom):
        return
    vue = conversations.resume(chemin, True)
    if not vue:
        return
    # Il lui a écrit d'ailleurs que de la page, une fois l'agent arrêté pour de bon : cela vaut accord aussi.
    if pris and pris["etat"] == "arrete" and vue["dernier"] > pris["vu"] and conversations.autre_demande(chemin) > pris["vu"]:
        accord.donner(nom)
        return
    if conversations.attentes.de(nom) or vue["detail"] in ("autorisation", "question"):
        fait = ("demande", "", False)
    elif vue["etat"] == "travaille" or vue["detail"] or vue["nb_sous_agents"]:
        fait = _couper(nom, chemin, lambda: _toujours(nom, bilan["cout"]))
    else:  # au repos : s'il s'est arrêté de lui-même, rien n'est à couper ni à décider
        fait = ("arrete", "", False) if pris else None
    if fait:
        _noter(nom, note.get("base", 0), bilan, *fait)


def _toujours(nom, montant):
    """Le propriétaire n'a ni accordé la suite, ni changé le seuil depuis."""
    borne = regle.limite(etat.de(nom), ajustes.valeur("seuils.arret"))
    return borne is not None and montant >= borne


def _couper(nom, chemin, toujours):
    """(état, raison, un message lui revient-il ?) une fois que ni le tour ni un sous-agent ne travaillent plus, ou que l'arrêt n'a pas pris ;
    None : il n'y a plus lieu."""
    calme, rendu = 0, False
    for _ in range(ESSAIS):
        if not toujours():
            return None
        if conversations.attentes.de(nom):
            return "demande", "", rendu
        fait, err = conversations.interrompre(nom, chemin)
        if err and err != conversations.arret.RIEN:
            return "rate", err, rendu
        calme, rendu = calme + 1 if err else 0, rendu or fait == "message"
        if calme == 2:
            return "arrete", "", rendu
        time.sleep(PAUSE)
    return "rate", REPART, rendu


def _noter(nom, base, bilan, ou, raison, rendu):
    maintenant = int(time.time())
    with etat.tenir() as e:
        note = etat.note(e, nom)
        if note.get("base", 0) != base:  # accordée pendant qu'on l'arrêtait
            return
        avant = note.get("arret") or {}
        note["arret"] = {"t": avant.get("t") or maintenant, "vu": maintenant, "montant": bilan["cout"], "part": regle.part_des_sous_agents(bilan), "au_moins": bool(bilan["sans_prix"]),
                         "etat": ou, "raison": raison, "rendu": rendu or bool(avant.get("rendu"))}  # fmt: skip
