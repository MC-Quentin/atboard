"""Une ligne du relevé : à quelle tâche revient un traitement, et la forme qu'il prend."""

import os
import re

from atboard.machine import processus, releve_github
from atboard.socle import commun, reglages


def dossier_de(path):
    """Le worktree de tâche, ou l'arbre principal, qui contient ce chemin ; None ailleurs."""
    path = (path or "").removesuffix(" (deleted)") + "/"
    for prefix in reglages.WT_PREFIXES:
        if path.startswith(prefix) and path[len(prefix):].strip("/"):
            return prefix + path[len(prefix):].split("/", 1)[0]
    return reglages.MAIN if path.startswith(reglages.MAIN + "/") else None


def cwd(pid):
    try:
        return os.readlink(f"/proc/{pid}/cwd")
    except OSError:
        return None


def dossier(pid, procs, fils, lu=cwd):
    """Le dépôt d'un traitement : celui de ses processus (un worktree avant l'arbre principal), sinon de qui l'a lancé."""
    trouve = None
    for p in processus.arbre(pid, fils):
        place = dossier_de(lu(p))
        if place and place != reglages.MAIN:
            return place
        trouve = trouve or place
    while pid in procs and procs[pid].ppid in procs:
        pid = procs[pid].ppid
        place = dossier_de(lu(pid))
        if place and place != reglages.MAIN:
            return place
        trouve = trouve or place
    return trouve


def branche_de(path):
    """La branche d'un worktree, lue dans ses fichiers git."""
    lien = commun.lire(f"{path}/.git").strip()
    head = commun.lire(f"{lien.removeprefix('gitdir: ')}/HEAD" if lien.startswith("gitdir: ") else f"{path}/.git/HEAD").strip()
    return head.removeprefix("ref: refs/heads/") if head.startswith("ref: refs/heads/") else None


def titre_tache(nom):
    """Le titre DÉCLARÉ de la tâche (donné au lancement, ou par `atboard decrire`), sinon None. Jamais le texte de la consigne : cette
    réponse se lit sans session, et ce que le propriétaire écrit à un agent n'est qu'à lui (versions/service.py). Limite
    connue : ce titre résume la consigne, et le NOM d'une tâche qui n'en a pas est tiré de ses premiers mots (taches/nommer.py) ;
    il se lit ici. Qui ne veut pas les montrer donne un titre."""
    return commun.lire_json(f"{reglages.REGISTRE}/{nom}.json").get("titre")


def sans_prefixe(titre):
    """Le titre d'une PR sans son « feat(route): », comme sur ses cartes (« dev.example.org … » reste tel quel)."""
    titre = re.sub(r"^\w+(\([^)]*\))?!?:\s*", "", titre or "").strip()
    return titre if re.match(r"\S+\.\w", titre) else titre[:1].upper() + titre[1:]


def appartenance(path=None, branche=None):
    """{tache, branche, titre, pr} : le nom donné à la tâche, sinon la PR de cette branche, sinon le nom du worktree, sinon main."""
    nom = os.path.basename(path) if path and path != reglages.MAIN else None
    branche = branche or (branche_de(path) if path else None)
    pr = releve_github._github["prs"].get(branche)
    if not nom and branche and branche.startswith("tache/") and os.path.isdir(reglages.WT_PREFIXES[0] + branche[6:]):
        nom = branche[6:]
    declare = titre_tache(nom) if nom else None
    if declare or not pr:
        titre = declare or (nom.replace("-", " ") if nom else branche)
    else:
        titre = sans_prefixe(pr["titre"])
    return {"tache": nom, "branche": branche, "titre": commun.court(titre), "pr": pr["numero"] if pr else None}


def cle(genre, nom):
    return f"{genre}:{nom}"


def mesure(pids, procs):
    """Mémoire privée (Mo) et temps de calcul (s) de ces processus."""
    vivants = [procs[p] for p in pids if p in procs]
    return {"mo": round(sum(p.mo for p in vivants)), "cpu_s": round(sum(p.cpu for p in vivants))}


def ligne(genre, nom, depuis, ou="machine", etat="tourne", **plus):
    return {"genre": genre, "nom": nom, "ou": ou, "etat": etat, "depuis": int(depuis) if depuis else None, **plus}
