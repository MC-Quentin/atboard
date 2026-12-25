"""Ce qui se demande d'un compte, quel que soit son connecteur : le programme qu'il a, ses modèles, où sont ses conversations.

Tout se lit au moment de l'appel dans reglages.py : un compte ajouté dans la page y entre sans redémarrage (`reglages.rafraichir`)."""

import os

from atboard.socle import commun, connecteurs, reglages


def autres():
    """{compte: connecteur} de ceux qui ne sont pas à Claude."""
    return {nom: c for nom, c in reglages.AUTRES.items() if nom != connecteurs.CODEX or reglages.CODEX_ACTIF}


def tous():
    """Les comptes de l'installation, dans l'ordre où ses réglages les écrivent."""
    rangs = {nom: rang for rang, nom in enumerate(reglages.COMPTES)}
    return sorted([*reglages.PROFILS, *autres()], key=lambda nom: rangs.get(nom, -1))


def connecteur(compte):
    return reglages.AUTRES.get(compte, connecteurs.CLAUDE)


def est_claude(compte):
    return compte not in reglages.AUTRES


def de(voulu):
    """Les comptes de ce connecteur."""
    return [nom for nom in tous() if connecteur(nom) == voulu]


def dossier(compte):
    """Le dossier de ce compte chez son programme."""
    return reglages.PROFILS.get(compte) or reglages.COMPTES[compte].dossier


def nom(compte):
    """Le nom qui s'affiche ; un compte sorti des réglages garde son identifiant."""
    return reglages.NOMS_COMPTES.get(compte, compte)


def journaux():
    """{compte: dossier} où se lisent ses conversations (`projects/`) et ses sessions (`sessions/`). Claude Code écrit les siennes ;
    celles des autres programmes, l'outil les écrit lui-même, sous la même forme (atboard/moteurs/ecriture.py)."""
    return {**reglages.PROFILS, **{nom: f"{reglages.AGENTS}/{nom}" for nom in autres()}}


def sessions_codex(compte):
    """Où Codex range les journaux de ce compte ChatGPT."""
    return reglages.SESSIONS_CODEX if compte == connecteurs.CODEX else f"{dossier(compte)}/sessions"


_ANNONCES = {}  # {fichier: (date, modèles)}


def _annonces(chemin):
    """Les modèles que Codex a notés pour ce compte, tels que son propre menu les montre."""
    try:
        date = os.stat(chemin).st_mtime_ns
    except OSError:
        return ()
    if _ANNONCES.get(chemin, (None,))[0] != date:
        lus = commun.lire_json(chemin).get("models")
        _ANNONCES[chemin] = date, tuple(m["slug"] for m in lus or () if isinstance(m, dict) and isinstance(m.get("slug"), str) and m.get("visibility") == "list")
    return _ANNONCES[chemin][1]


def modeles(compte):
    """Ceux qu'on peut lui demander ; aucun : son programme prend le sien, et rien ne se choisit."""
    regles = tuple(reglages.MODELES.get(compte) or ())
    return regles or (_annonces(f"{dossier(compte)}/models_cache.json") if connecteur(compte) == connecteurs.CHATGPT else ())


def defaut(compte):
    """{modele, effort} : ce qu'une tâche y prend sans choix. Un modèle que Codex n'annonce plus : « », il prend le sien."""
    dit = reglages.DEFAUTS_COMPTES.get(compte) or {"modele": "", "effort": ""}
    return dit if est_claude(compte) or dit["modele"] in modeles(compte) else {**dit, "modele": ""}
