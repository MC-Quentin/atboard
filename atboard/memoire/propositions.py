"""Ce que les tâches en cours proposent pour la mémoire : les notes que la branche de chacune ajoute, change ou retire.

Ce qui est enregistré dans la branche seulement, jamais les fichiers de son worktree. Une note déjà arrivée telle quelle sur la branche
principale (la PR écrasée en un commit) n'est plus une proposition.

Le propriétaire tranche note par note. Acceptée, elle part tout de suite sur la branche principale, seule, en un commit (ecrire.py) ; la
branche de la tâche ne change pas, et git reconnaîtra plus tard le même changement. Refusée, elle ne se propose plus sous cette version ;
mais sa branche la porte toujours, et la fusionner l'amènerait : la page le dit, et `arrivees` le relève si c'est arrivé."""

import os
import subprocess
import tempfile

from atboard.memoire import arbre, dossiers, ecrire, etat, notes
from atboard.memoire.index import DEHORS, DOSSIER, FICHIER, NOTE, OCTETS_NOTE
from atboard.socle import cache, commun, depot, reglages

AJOUTE, CHANGE, RETIRE = "ajoute", "change", "retire"
_changes = cache.Recents(200)  # (main, branche, dossiers) → [arbre.Change]
_reunis = cache.Recents(200)  # (ici, avant, après) → ce que donnent les deux changements ensemble, None s'ils se contredisent


def _taches():
    """[(tâche, branche, sa tête)] de celles qui ont un worktree."""
    tetes = dict(ligne.rsplit(" ", 1) for ligne in depot.git("for-each-ref", "--format=%(refname:lstrip=2) %(objectname)", "refs/heads").splitlines())
    return [(w["nom"], w["branche"], tetes[w["branche"]]) for w in depot.worktrees() if w["branche"] in tetes and w["branche"] != reglages.BRANCHE]


def _de(index, tete):
    """[(geste, changement, l'objet qu'a la branche principale)] de cette branche."""
    cle = index.commit, tete, index.dossiers
    if cle not in _changes:
        _changes[cle] = [c for c in arbre.changements(index.commit, tete, index.dossiers) if dossiers.est_note(c.chemin)] if index.dossiers else []
    out = []
    for c in _changes.get(cle) or ():
        ici = _ici(index, c.chemin)
        if c.apres != ici and not (ici != c.avant and ici and c.avant and c.apres and _reunir(ici, c) == _lisibles([ici]).get(ici)):
            out.append((AJOUTE if not c.avant else CHANGE if c.apres else RETIRE, c, ici))
    return out


def _ici(index, chemin):
    return index.notes[chemin].blob if chemin in index.notes else ""


def _lisibles(blobs):
    """{objet: ses octets}, sans les notes trop longues."""
    return arbre.lire([blob for blob, octets in arbre.tailles(blobs).items() if octets <= OCTETS_NOTE])


def _reunir(ici, c):
    """Les octets de la note avec le changement de la tâche ET celui qu'a fait la branche principale ; None : ils touchent les mêmes lignes,
    ou l'une des trois versions est trop longue."""
    cle = ici, c.avant, c.apres
    if cle not in _reunis:
        lus, reunis = _lisibles(sorted(set(cle))), None
        if len(lus) == len(set(cle)):
            with tempfile.TemporaryDirectory() as tmp:
                for nom, blob in zip(("ici", "avant", "apres"), cle):
                    with open(os.path.join(tmp, nom), "wb") as f:
                        f.write(lus[blob])
                fait = subprocess.run(["git", "merge-file", "-p", "-q", "ici", "avant", "apres"], cwd=tmp, capture_output=True, timeout=20)
            reunis = fait.stdout if fait.returncode == 0 else None
        _reunis[cle] = reunis
    return _reunis.get(cle)


def _refusee(refus, c):
    return any((x["chemin"], x["apres"]) == (c.chemin, c.apres) for x in refus)


def lister(index):
    out, refus = [], etat.refuses()
    for tache, branche, tete in _taches():
        siennes = _de(index, tete)
        textes = _lisibles(sorted({c.apres for geste, c, _ in siennes if geste == AJOUTE}))
        titre = lambda c: notes.lire(c.chemin, c.apres, textes[c.apres]).titre if c.apres in textes else index.notes[c.chemin].titre if c.chemin in index.notes else c.chemin  # noqa: B023, E731
        if siennes:
            out.append({"tache": tache, "branche": branche, "notes": [{"chemin": c.chemin, "titre": titre(c), "geste": geste, "main_aussi": ici != c.avant, "refusee": _refusee(refus, c)} for geste, c, ici in siennes]})
    return out


def arrivees(index):
    """[{chemin, genre, apres, quoi}] : les versions refusées que la branche principale porte quand même, avec la fusion de leur tâche."""
    return [{"chemin": x["chemin"], "genre": "refus", "apres": x["apres"], "quoi": str(x.get("titre") or x["chemin"])[:200]} for x in etat.refuses()
            if (x["apres"] == _ici(index, x["chemin"]) if x["apres"] else x["chemin"] not in index.presents)]  # fmt: skip


def _lien(genre, vers):
    """Un lien dont la cible n'est pas sur la branche principale ne se dit pas absent : cette tâche l'ajoute peut-être."""
    return {"genre": genre, "chemin": vers} if genre in (NOTE, FICHIER, DOSSIER, DEHORS) else {"genre": FICHIER, "chemin": ""}


def montrer(index, chemin, avant, apres):
    """Ce que la page montre avant tout accord : la note telle qu'elle deviendrait (`apres` à None : retirée, la voici encore), et ce qui change
    depuis celle d'aujourd'hui. L'en-tête se montre à part : une fois la note mise en forme, il ne se verrait pas."""
    dite = avant if apres is None else apres
    note, propre = notes.lire(chemin, "", dite), notes.propre(dite)
    corps = notes.decouper(propre)[1]
    lignes, coupe = arbre.comparer(avant, apres or b"")
    return {"titre": note.titre, "lignes": lignes, "coupe": coupe, "entete": propre[:len(propre) - len(corps)], "texte": corps, "liens": {brut: _lien(*index.resoudre(chemin, brut)) for brut in note.liens}}


def _trouver(index, tache, chemin):
    tete = next((tete for nom, _, tete in _taches() if nom == tache), None)
    return next((x for x in _de(index, tete) if x[1].chemin == chemin), None) if tete else None


def _resultat(c, ici):
    """(les octets que l'accord mettrait sur la branche principale, None pour un retrait ; pourquoi il ne se peut pas, ou « »)."""
    if ici != c.avant:
        if not c.apres:
            return None, f"{reglages.BRANCHE} a changé cette note depuis que la tâche l'a retirée"
        if not ici:
            return None, f"{reglages.BRANCHE} a retiré cette note depuis"
        if not c.avant:
            return None, f"{reglages.BRANCHE} a maintenant une autre note à ce nom"
        reunis = _reunir(ici, c)
        return reunis, "" if reunis is not None else f"{reglages.BRANCHE} a changé les mêmes lignes : demande à l'agent d'intégrer {reglages.BRANCHE} dans sa branche"
    return _lisibles([c.apres])[c.apres] if c.apres else None, ""


def comparer(index, tache, chemin):
    """Une note telle que cette tâche la propose, et ce que l'accepter changerait dans celle d'aujourd'hui. None : elle n'y propose rien.
    `empeche` : pourquoi elle ne s'accepte pas d'ici ; la comparaison est alors celle de la branche avec son départ."""
    trouve = _trouver(index, tache, chemin)
    if not trouve:
        return None
    geste, c, ici = trouve
    out = {"tache": tache, "chemin": chemin, "geste": geste, "main_aussi": ici != c.avant, "apres": c.apres, "commit": index.commit, "refusee": _refusee(etat.refuses(), c)}
    textes = _lisibles(sorted({c.avant, c.apres, ici} - {""}))
    if len(textes) != len({c.avant, c.apres, ici} - {""}):
        return {**out, "titre": notes.sans_la_lire(chemin, "").titre, "lue": False, "lignes": [], "coupe": False, "entete": "", "texte": "", "liens": {}, "empeche": "trop longue pour être montrée ici : elle arrivera avec la branche de la tâche"}
    octets, empeche = _resultat(c, ici)
    vue = montrer(index, chemin, textes.get(c.avant if empeche else ici, b""), textes.get(c.apres) if empeche else octets)
    if not empeche and vue["coupe"]:
        empeche = "trop de lignes changent pour être toutes montrées ici : elle arrivera avec la branche de la tâche"
    return {**out, **vue, "lue": True, "empeche": ecrire.TOUJOURS_PR if reglages.TOUJOURS_PR else empeche}


def accepter(pousser, index, tache, chemin, apres, titre):
    """La met sur la branche principale ; rend le commit. `apres` : l'objet que la page a montré, et lui seul."""
    vue, trouve = comparer(index, tache, chemin), _trouver(index, tache, chemin)
    if not vue or vue["apres"] != apres:
        raise ecrire.Bouge("la tâche a changé cette note depuis : rien n'est parti")
    if vue["empeche"]:
        raise ValueError(vue["empeche"])
    message = f"Mémoire : {'retire ' if vue['geste'] == RETIRE else ''}{ecrire.nu(vue['titre'])}\n\nProposée par la tâche « {ecrire.nu(titre)} »."

    def noter(commit):
        etat.venir_de(commit, tache, titre, None)
        etat.accepter(chemin, apres)

    return ecrire.poser(pousser, index, chemin, trouve[2], _resultat(*trouve[1:])[0], message, noter)


def refuser(index, tache, chemin, apres, titre, voulu=True):
    """Cette version ne se propose plus, ou se propose de nouveau. Rien ne change dans la branche de la tâche."""
    if not voulu:
        return etat.accepter(chemin, apres)
    trouve = _trouver(index, tache, chemin)
    if not trouve or trouve[1].apres != apres:
        raise ecrire.Bouge("la tâche a changé cette note depuis : relis-la")
    commun.dire(f"mémoire : une note de {tache} refusée")
    return etat.refuser(tache, chemin, apres, titre)
