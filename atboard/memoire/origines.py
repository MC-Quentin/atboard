"""D'où vient ce que dit une note : du commit à sa PR, de la PR à sa tâche ; et dans l'autre sens, ce qu'une tâche finie a changé.

Git garde le commit de chaque ligne. Sa PR est celle dont GitHub dit que la fusion l'a amené ; sa tâche, celle dont la branche portait cette PR.
Un commit posé sans PR se retrouve par la fiche de sa tâche (« Poser sur main »), ou par ce que la mémoire a noté en le posant (etat.py).
GitHub muet, reste le numéro que porte le sujet du commit. Rien n'est deviné au-delà : une origine inconnue se tait."""

import re

from atboard.contexte import archives
from atboard.memoire import arbre, dossiers, etat, index
from atboard.pr import github
from atboard.socle import cache, commun, depot, reglages

NUMERO = re.compile(r"\(#(\d{1,9})\)$|^Merge pull request #(\d{1,9}) ")
_arrivees = cache.Recents(2000)  # (commit, branche principale) → la fusion qui l'a amené
_passages = cache.Recents(50)


class Chercheur:
    """Ce qu'il faut savoir une fois pour répondre d'une note entière."""

    def __init__(self, commit):
        self.commit, self.posees = commit, etat.lire("origines", dict)
        prs = [pr for pr in github.github_prs() or [] if pr["state"] == "MERGED"]
        self.fusions = {(pr.get("mergeCommit") or {}).get("oid"): pr for pr in prs}
        self.prs = {pr["number"]: pr for pr in prs}
        finies = archives.lister()
        self.taches = {("pr", x["pr"]): self._finie(x) for x in reversed(finies) if x["pr"]} | {("commit", x["commit"]): self._finie(x) for x in finies if x["commit"]}
        vivantes = depot.worktrees()
        self.vives = {w["nom"]: w["branche"] or "" for w in vivantes}
        for w in vivantes:  # celles qui vivent encore l'emportent : leur conversation est ouverte
            fiche = commun.lire_json(f"{reglages.REGISTRE}/{w['nom']}.json")
            elle = {"nom": w["nom"], "titre": fiche.get("titre") or w["nom"], "finie": False, "branche": w["branche"]}
            if isinstance(fiche.get("posee"), dict):
                self.taches["commit", fiche["posee"].get("commit")] = elle
            for pr in prs:
                if pr["headRefName"] == w["branche"] and not pr.get("isCrossRepository"):
                    self.taches["pr", pr["number"]] = elle

    @staticmethod
    def _finie(x):
        return {"nom": x["nom"], "titre": x["titre"], "finie": True, "branche": ""}

    def _pr(self, sha, sujet):
        if sha in self.fusions:
            return self.fusions[sha]["number"]
        dit = NUMERO.search(sujet)
        if dit:
            return int(dit[1] or dit[2])
        cle = sha, self.commit
        if cle not in _arrivees:
            _arrivees[cle] = index.sans_echec("fusion d'un commit", lambda: arbre.arrivee(sha, self.commit), sha)
        return (self.fusions.get(_arrivees.get(cle)) or {}).get("number")

    def de(self, sha, sujet):
        """{pr: {numero, titre} ou None, tache: {nom, titre, finie, branche} ou None} de ce commit."""
        note, posee = self.posees.get(sha), self.taches.get(("commit", sha))
        if isinstance(note, dict) and isinstance(note.get("tache"), str):  # posé d'ici, pour une tâche
            numero, nom = note.get("pr"), note["tache"]
            la = nom in self.vives or archives.existe(nom)  # sinon son nom reste, sans rien à ouvrir
            tache = {"nom": nom if la else "", "titre": note.get("titre") or nom, "finie": nom not in self.vives, "branche": self.vives.get(nom, "")}
        else:
            numero = None if posee else self._pr(sha, sujet)
            tache = posee or self.taches.get(("pr", numero))
        return {"pr": {"numero": numero, "titre": (self.prs.get(numero) or {}).get("title") or ""} if numero else None, "tache": tache}


def passages(i, chemin):
    """[{texte, sha, date, sujet}] : la note, morceau par morceau, avec le commit qui a écrit chacun."""
    cle = i.notes[chemin].blob, i.commit, chemin
    if cle not in _passages:
        _passages[cle] = arbre.passages(i.commit, chemin)
    return _passages.get(cle) or []


def de_commits(i, commits):
    """{commit: {pr, tache}} de ceux-là, quand on le sait."""
    qui = Chercheur(i.commit)
    dits = {sha: qui.de(sha, sujet) for sha, sujet in {x["sha"]: x["sujet"] for x in commits}.items()}
    return {sha: x for sha, x in dits.items() if x["pr"] or x["tache"]}


def _change(i, avant, apres):
    return [c for c in arbre.changements(avant, apres, i.dossiers) if dossiers.est_note(c.chemin)] if i.dossiers else []


def _traces(i, nom):
    """[("pr", numéro) ou ("commit", sha)] de ce qu'elle a amené sur la branche principale ; None : aucune tâche de ce nom. Sa trace le dit une
    fois son worktree parti ; avant, sa fiche et sa PR fusionnée : la page la range déjà sous « Finies »."""
    fin = next((x for x in archives.lister() if x["nom"] == nom), None)
    if fin:
        return [(genre, fin[genre]) for genre in ("pr", "commit") if fin[genre]]
    qui = Chercheur(i.commit)
    return [cle for cle, x in qui.taches.items() if x["nom"] == nom and cle[1]] if nom in qui.vives else None


def de_tache(i, nom):
    """[{chemin, titre, geste, presente}] : ce que cette tâche a changé dans les notes, une fois sur la branche principale."""
    traces = _traces(i, nom)
    if traces is None:
        return None
    commits = [sha for sha, x in etat.lire("origines", dict).items() if isinstance(x, dict) and x.get("tache") == nom]
    commits += [sha for genre, sha in traces if genre == "commit"]
    changes = []
    for pr in github.github_prs() or []:
        fusion = (pr.get("mergeCommit") or {}).get("oid") or ""
        if pr["state"] == "MERGED" and ("pr", pr["number"]) in traces and fusion and depot.has_commit(fusion):
            tete = pr.get("headRefOid") or ""  # une PR rebasée arrive en plusieurs commits : sa tête les a tous
            changes += _change(i, f"{fusion}^1", tete if depot.has_commit(tete) else fusion)
    for sha in dict.fromkeys(commits):
        if arbre.SHA.fullmatch(sha or "") and depot.has_commit(sha):
            changes += _change(i, f"{sha}^1", sha)
    out = {}
    for c in changes:
        note = i.notes.get(c.chemin)
        out[c.chemin] = {"chemin": c.chemin, "titre": note.titre if note else c.chemin, "geste": "change" if c.avant and c.apres else "ajoute" if c.apres else "retire", "presente": bool(note)}
    return sorted(out.values(), key=lambda x: x["chemin"])
