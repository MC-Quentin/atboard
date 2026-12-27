"""Les crochets posés dans le dépôt du projet, sans écraser ce qui s'y trouve.

    .claude/settings.json    WorktreeCreate, WorktreeRemove : une session de Claude Code qui demande un worktree (l'app
                             Claude, `atboard tache`) le reçoit de l'outil (atboard/taches/worktrees.py) ; là où Claude Code
                             sert ou pourrait servir, et nulle part ailleurs : les autres agents n'en ont pas besoin
    <git>/hooks/pre-push     le worktree d'une tâche ne pousse jamais la branche principale (installation/pre-push)
    <git>/hooks/pre-push     le worktree d'une tâche ne pousse jamais la branche principale (installation/pre-push), et un changement poussé
                             sur une PR validée la remet d'abord en brouillon (atboard/pr/pousser.py)

L'installateur d'un projet (`[outil] installer`) peut poser `installation/pre-push` tel quel, sans la commande qui s'y ajoute ici. Le suivi des
PR le complète au tour suivant (`tenir`). Le crochet d'un autre, lui, n'est jamais touché : pr/pousser.py s'en passe (`rattraper`).

`.claude/settings.json` est-il un fichier VERSIONNÉ du projet ? L'outil n'y touche pas : y écrire les chemins de cette
machine arrêterait l'arbre principal à la première fusion qui le modifie. Les crochets vont alors dans
`.claude/settings.local.json`, que Claude Code lit de la même façon. Les autres réglages et les autres crochets restent.
"""

import json
import os
import shlex

from atboard.socle import ajustes, connecteurs, reglages, systeme
from installation import machine

ICI = os.path.dirname(os.path.abspath(__file__))
MARQUE = "# atboard:pre-push"
ATTENTION = "⚠"
# Le crochet de création attend la préparation du worktree (`[worktree] delai`) : il lui laisse ce temps, et une marge.
MARGE, RETRAIT = 60, 120
CROCHETS = {"WorktreeCreate": "hook-create", "WorktreeRemove": "hook-remove"}


def commande(action):
    """Ce que lance Claude Code : la commande de CETTE installation, avec ses réglages (deux installations, deux fichiers)."""
    return f"ATBOARD_CONFIG={shlex.quote(os.path.abspath(reglages.CONFIG))} {shlex.quote(reglages.ATBOARD)} {action}"


def _a_nous(crochet, action):
    """Ce crochet est-il celui d'une installation de l'outil (celle-ci, à cette adresse ou à une autre) ?"""
    try:
        mots = shlex.split(str(crochet.get("command") or "")) if isinstance(crochet, dict) else []
    except ValueError:
        return False
    while mots and "=" in mots[0] and not mots[0].startswith("/"):
        mots.pop(0)  # VARIABLE=valeur
    return len(mots) == 2 and mots[1] == action and (mots[0] == reglages.ATBOARD or "atboard" in os.path.basename(mots[0]))


def fusionner(donnees):
    """Les réglages de Claude Code avec nos deux crochets, à jour, et tout le reste tel quel : (réglages, avertissements)."""
    if not isinstance(donnees, dict) or not isinstance(donnees.get("hooks", {}), dict):
        raise machine.Refus("ce fichier n'a pas la forme des réglages de Claude Code")
    delais = {"hook-create": reglages.WT_PREPARER_DELAI + MARGE, "hook-remove": RETRAIT}
    crochets, notes = dict(donnees.get("hooks") or {}), []
    for evenement, action in CROCHETS.items():
        groupes = crochets.get(evenement) or []
        if not isinstance(groupes, list):
            raise machine.Refus(f"ses crochets « {evenement} » ne sont pas une liste")
        gardes = []
        for groupe in groupes:
            if not isinstance(groupe, dict) or not isinstance(groupe.get("hooks"), list):
                gardes.append(groupe)
                continue
            autres = [c for c in groupe["hooks"] if not _a_nous(c, action)]
            if autres:
                gardes.append({**groupe, "hooks": autres})
        if gardes:
            notes.append(f"un autre crochet « {evenement} » est déjà là : il est gardé, et Claude Code lancera les deux")
        crochets[evenement] = [*gardes, {"hooks": [{"type": "command", "command": commande(action), "timeout": delais[action]}]}]
    return {**donnees, "hooks": crochets}, notes


def sans_les_notres(donnees):
    """Ces réglages de Claude Code sans nos deux crochets, et sans ce qu'ils laisseraient de vide."""
    if not isinstance(donnees, dict) or not isinstance(donnees.get("hooks"), dict):
        return donnees
    crochets = dict(donnees["hooks"])
    for evenement, action in CROCHETS.items():
        if not isinstance(crochets.get(evenement), list):
            continue
        gardes = []
        for groupe in crochets.pop(evenement):
            siens = groupe.get("hooks") if isinstance(groupe, dict) else None
            autres = [c for c in siens if not _a_nous(c, action)] if isinstance(siens, list) else None
            if autres is None or autres == siens:
                gardes.append(groupe)
            elif autres:
                gardes.append({**groupe, "hooks": autres})
        if gardes:
            crochets[evenement] = gardes
    reste = {k: v for k, v in donnees.items() if k != "hooks"}
    return {**reste, "hooks": crochets} if crochets else reste


def _git(m, *args):
    code, sortie, _ = m.sonder(["git", "-C", m.ici(reglages.MAIN), *args], delai=20)
    return sortie.strip() if code == 0 else None


def mene_dehors(m):
    """Le dépôt a-t-il fait de son `.claude` un lien vers un autre endroit de la machine ? Root écrirait là où un projet l'a décidé.
    Un lien que le propriétaire a posé lui-même n'est pas versionné : celui-là se suit."""
    lien, racine = m.ici(f"{reglages.MAIN}/.claude"), os.path.realpath(m.ici(reglages.MAIN))
    return os.path.islink(lien) and _git(m, "ls-files", "--error-unmatch", "--", ".claude") is not None and not os.path.realpath(lien).startswith(racine + "/")


def claude_sert():
    """Un compte Claude, ou Claude Code sur la machine : un tel compte s'ajoute alors depuis la page."""
    return bool(reglages.PROFILS or systeme.programme(connecteurs.CLAUDE))


def _reglages_de_claude(m):
    """(chemin, texte, droits) du fichier où vont les crochets, et ce qu'il faut en dire."""
    if mene_dehors(m):
        raise machine.Refus(f"{reglages.MAIN}/.claude est un lien versionné qui sort du dépôt : l'outil n'écrit pas là où un projet le mène")
    suivis = [nom for nom in ("settings.json", "settings.local.json") if _git(m, "ls-files", "--error-unmatch", "--", f".claude/{nom}") is not None]
    if len(suivis) == 2:
        raise machine.Refus(f"{reglages.MAIN}/.claude/settings.json et settings.local.json sont tous deux versionnés : l'outil n'écrit pas dans un fichier du projet")
    nom = "settings.local.json" if "settings.json" in suivis else "settings.json"
    chemin, notes = f"{reglages.MAIN}/.claude/{nom}", []
    if nom != "settings.json":
        notes.append(f".claude/settings.json est versionné : les crochets vont dans .claude/{nom}, propre à cette machine")
    ecrit = m.lire(chemin)
    try:
        donnees = json.loads(ecrit) if ecrit and ecrit.strip() else {}
        donnees, plus = fusionner(donnees)
    except ValueError:
        raise machine.Refus(f"{chemin} n'est pas du JSON : corrige-le (l'outil n'écrase pas ce qu'il ne sait pas relire)") from None
    except machine.Refus as exc:
        raise machine.Refus(f"{chemin} : {exc}") from None
    return (chemin, json.dumps(donnees, ensure_ascii=False, indent=2) + "\n", 0o644), notes + plus


def _chemin_pre_push(m):
    commun = _git(m, "rev-parse", "--git-common-dir")  # « .git », ou le dépôt dont celui-ci est un worktree
    if not commun:
        raise machine.Refus(f"{reglages.MAIN} n'est pas un dépôt git")
    return os.path.normpath(os.path.join(reglages.MAIN, commun.removeprefix(m.racine) if m.racine else commun)) + "/hooks/pre-push"


def garde_fou_pose(m):
    """Où est notre garde-fou, ou None : pas posé, ou le crochet d'un autre."""
    try:
        chemin = _chemin_pre_push(m)
    except machine.Refus:
        return None
    return chemin if MARQUE in (m.lire(chemin) or "") else None


def _texte_pre_push():
    with open(f"{ICI}/pre-push", encoding="utf-8") as f:
        texte = f.read()
    if reglages.TOUJOURS_PR:  # l'agent qui le lit n'a que sa PR à attendre
        texte = texte.replace("la pose sur @BRANCHE@ depuis la page, ou fusionne sa PR", "fusionne sa PR")
    texte = texte.replace("@BRANCHE@", reglages.BRANCHE)
    # Quel que soit `[pr] validation` : la commande le lit à chaque poussée, et le changer ne demande pas de reposer le crochet. Rien n'y arrête la poussée.
    return texte.replace("\tfi\ndone\n", f'\tfi\n\t{commande("hook-pousser")} "$2" "$remote_ref" "$_remote_sha" "$_local_sha" </dev/null || :\ndone\n')


def _pre_push(m):
    """(chemin, texte, droits) du garde-fou, ou None s'il ne se pose pas, et pourquoi."""
    sans = " ; une PR validée ne reviendra en brouillon que quelques minutes après la poussée d'un changement" if ajustes.valeur("pr.validation") else ""
    ailleurs = _git(m, "config", "--get", "core.hooksPath")
    if ailleurs:
        return None, [f"le dépôt range ses crochets git ailleurs (core.hooksPath = {ailleurs}) : le garde-fou « pre-push » n'est pas posé{sans}"]
    chemin = _chemin_pre_push(m)
    en_place = m.lire(chemin)
    if en_place is not None and MARQUE not in en_place:
        return None, [f"un autre crochet est déjà là ({chemin}) : il est gardé, et le garde-fou « pre-push » n'est pas posé{sans}"]
    return (chemin, _texte_pre_push(), 0o755), []


def tenir(m):
    """(le suivi des PR) Le garde-fou déjà posé, tel que cette version l'écrit : vrai s'il vient de changer. Absent, ou celui d'un autre : rien."""
    garde_fou = _pre_push(m)[0] if garde_fou_pose(m) else None
    return bool(garde_fou) and poser(m, [garde_fou])


def prevoir(m):
    """Ce qui sera posé dans le dépôt du projet, sans rien y poser : ([(chemin, texte, droits)], avertissements). Lève
    `machine.Refus` si un fichier qui s'y trouve ne peut pas être repris : rien n'est alors installé."""
    reglages_de_claude, notes = _reglages_de_claude(m) if claude_sert() else (None, [])
    garde_fou, plus = _pre_push(m)
    return [x for x in (reglages_de_claude, garde_fou) if x], notes + plus


def poser(m, fichiers):
    """Vrai si quelque chose a changé."""
    return any([m.ecrire(chemin, texte, droits) for chemin, texte, droits in fichiers])
