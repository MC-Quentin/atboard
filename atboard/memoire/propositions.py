"""Ce que les tâches en cours proposent pour la mémoire : les notes que la branche de chacune ajoute, change ou retire.

Ce qui est enregistré dans la branche seulement, jamais les fichiers de son worktree. Une note déjà arrivée telle quelle sur la branche
principale (la PR écrasée en un commit) n'est plus une proposition."""

from atboard.memoire import arbre, dossiers, notes
from atboard.memoire.index import DEHORS, FICHIER, NOTE, OCTETS_NOTE
from atboard.socle import cache, depot, reglages

AJOUTE, CHANGE, RETIRE = "ajoute", "change", "retire"
_changes = cache.Recents(200)  # (main, branche, dossiers) → [arbre.Change]


def _taches():
    """[(tâche, branche, sa tête)] de celles qui ont un worktree."""
    tetes = dict(ligne.rsplit(" ", 1) for ligne in depot.git("for-each-ref", "--format=%(refname:lstrip=2) %(objectname)", "refs/heads").splitlines())
    return [(w["nom"], w["branche"], tetes[w["branche"]]) for w in depot.worktrees() if w["branche"] in tetes and w["branche"] != reglages.BRANCHE]


def _de(index, tete):
    """[(geste, changement, la branche principale a changé la note aussi)] de cette branche."""
    cle = index.commit, tete, index.dossiers
    if cle not in _changes:
        _changes[cle] = [c for c in arbre.changements(index.commit, tete, index.dossiers) if dossiers.est_note(c.chemin)] if index.dossiers else []
    out = []
    for c in _changes.get(cle) or ():
        ici = index.notes[c.chemin].blob if c.chemin in index.notes else ""
        if c.apres != ici:
            out.append((AJOUTE if not c.avant else CHANGE if c.apres else RETIRE, c, ici != c.avant))
    return out


def _lisibles(blobs):
    """{objet: ses octets}, sans les notes trop longues."""
    return arbre.lire([blob for blob, octets in arbre.tailles(blobs).items() if octets <= OCTETS_NOTE])


def lister(index):
    out = []
    for tache, branche, tete in _taches():
        siennes = _de(index, tete)
        textes = _lisibles(sorted({c.apres for geste, c, _ in siennes if geste == AJOUTE}))
        titre = lambda c: notes.lire(c.chemin, c.apres, textes[c.apres]).titre if c.apres in textes else index.notes[c.chemin].titre if c.chemin in index.notes else c.chemin  # noqa: B023, E731
        if siennes:
            out.append({"tache": tache, "branche": branche, "notes": [{"chemin": c.chemin, "titre": titre(c), "geste": geste, "main_aussi": aussi} for geste, c, aussi in siennes]})
    return out


def _lien(genre, vers):
    """Un lien dont la cible n'est pas sur la branche principale ne se dit pas absent : cette tâche l'ajoute peut-être."""
    return {"genre": genre, "chemin": vers} if genre in (NOTE, FICHIER, DEHORS) else {"genre": FICHIER, "chemin": ""}


def comparer(index, tache, chemin):
    """Une note telle que cette tâche la propose, et ce qui change depuis que sa branche a quitté la principale. None : elle n'y propose rien."""
    tete = next((tete for nom, _, tete in _taches() if nom == tache), None)
    trouve = next((x for x in _de(index, tete) if x[1].chemin == chemin), None) if tete else None
    if not trouve:
        return None
    geste, c, aussi = trouve
    textes = _lisibles([blob for blob in (c.avant, c.apres) if blob])
    lisible = len(textes) == len({c.avant, c.apres} - {""})
    note = notes.lire(chemin, c.apres or c.avant, textes[c.apres or c.avant]) if lisible else notes.sans_la_lire(chemin, c.apres)
    return {
        "tache": tache, "chemin": chemin, "titre": note.titre, "geste": geste, "main_aussi": aussi, "lue": lisible,
        "lignes": arbre.comparer(c.avant, c.apres) if lisible and geste == CHANGE else [],
        "texte": notes.decouper(notes.propre(textes[c.apres or c.avant]))[1] if lisible else "",
        "liens": {brut: _lien(*index.resoudre(chemin, brut)) for brut in note.liens}, "commit": index.commit,
    }  # fmt: skip
