"""L'explorateur : les fichiers d'une branche, un dossier à la fois, et ce qu'il y a autour de l'un d'eux. En lecture seule.

Rien de tout cela n'a son propre index : les fichiers, leur texte et leur histoire viennent de memoire/arbre.py, les liens de graphe.py, les
notes de memoire/index.py. La page ne reçoit jamais la liste entière : un dossier, ou les meilleurs résultats d'une recherche.

Un contenu n'est pas cru. Il part tel quel, en texte, et la page l'échappe ; un fichier binaire ou très gros se dit sans se lire ; celui qui a
l'air de porter un secret (socle/secret.py) ne part que si le propriétaire le confirme, dans le fichier comme dans ce qu'une tâche y change."""

from collections import Counter

from atboard.impact import calcul, imports, lieux, paquets
from atboard.impact.portee import AJOUTE, CHANGE, RETIRE
from atboard.memoire import arbre, index as memoire, notes
from atboard.socle import cache, depot, reglages, secret

OCTETS_VUS = 512 << 10  # au-delà, un fichier se dit sans s'ouvrir
LIGNE = 2000  # caractères montrés d'une ligne
ENTREES = 500  # d'un dossier, au plus : au-delà, on cherche par le nom
TROUVES = 80
CHANGES = 300
COMPOSANTS, PAIRES = 150, 60
NOTES = 50
PATIENCE = 6  # secondes : au-delà, la page dit que ça vient et redemande
TEXTE, BINAIRE, GROS, SECRET, AILLEURS, PARTI = "texte", "binaire", "gros", "secret", "ailleurs", "parti"
INCONNU = (404, {"erreur": "inconnu"})
ATTEND = (202, {"etat": "en_cours"})
_arbres = cache.Recents(3)  # commit → ({chemin: objet}, tous les chemins)
_changes = cache.Recents(30)  # (principale, tête) → {chemin: arbre.Change}


# ── La version regardée ───────────────────────────────────────────────────────────────────────


def _tete(branche):
    """La tête de cette branche, d'ici ou de GitHub ; sans nom, celle de la branche principale."""
    if not branche or branche == reglages.BRANCHE:
        return arbre.tete()
    for ref in (f"refs/heads/{branche}", f"refs/remotes/origin/{branche}") if reglages.branche_valide(branche) else ():
        sha = depot.git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False, timeout=10)
        if arbre.SHA.fullmatch(sha):
            return sha
    return ""


def _commit(dit):
    """Le commit que la page regarde déjà, sinon la tête de la branche qu'elle demande ; « » : il n'existe pas."""
    tete = dit("tete")
    if tete:
        return tete if arbre.SHA.fullmatch(tete) and (tete in _arbres or depot.has_commit(tete)) else ""
    return _tete(dit("branche"))


def _arbre(commit):
    vu = _arbres.get(commit)
    if vu is None:
        ordinaires, presents = arbre.fichiers(commit)
        vu = _arbres[commit] = {f.chemin: f.blob for f in ordinaires}, presents
    return vu


def _ce_qui_change(commit):
    """{chemin: Change} depuis que cette version a quitté la branche principale ; vide pour la branche principale elle-même."""
    cle = arbre.tete(), commit
    vu = _changes.get(cle)
    if vu is None:
        vu = _changes[cle] = {c.chemin: c for c in arbre.changements(*cle, ["."])}
    return vu


def _geste(c):
    return AJOUTE if not c.avant else CHANGE if c.apres else RETIRE


# ── L'arborescence ────────────────────────────────────────────────────────────────────────────


def dossier(dit):
    """Ce que contient un dossier. Un fichier retiré par la tâche y est encore, et se dit ; à la racine, tout ce qu'elle change est réuni."""
    commit, ou = _commit(dit), dit("chemin").strip("/")
    if not commit:
        return INCONNU
    (fichiers, presents), changes = _arbre(commit), _ce_qui_change(commit)
    retires = [c for c, x in changes.items() if not x.apres and c not in presents]
    if ou and ou not in presents and not any(c.startswith(f"{ou}/") for c in retires) or ou in fichiers:
        return INCONNU
    debut = f"{ou}/" if ou else ""
    dossiers, touches, ici = Counter(), Counter(), []
    for chemin in (*fichiers, *retires):
        if chemin.startswith(debut):
            nom, plus, _ = chemin[len(debut):].partition("/")
            if plus:
                dossiers[nom] += chemin in fichiers
                touches[nom] += chemin in changes
            else:
                ici.append({"nom": nom, **({"geste": _geste(changes[chemin])} if chemin in changes else {})})
    ailleurs = [{"nom": c[len(debut):], "ailleurs": True} for c in presents if c.startswith(debut) and "/" not in c[len(debut):] and c not in fichiers and c[len(debut):] not in dossiers]
    ici = sorted(ici + ailleurs, key=lambda x: x["nom"].lower())
    entrees = [{"nom": nom, "fichiers": n, "touches": touches[nom]} for nom, n in sorted(dossiers.items(), key=lambda x: x[0].lower())]
    out = {"commit": commit, "chemin": ou, "dossiers": entrees[:ENTREES], "fichiers": ici[:ENTREES], "de_plus": max(0, len(entrees) - ENTREES) + max(0, len(ici) - ENTREES), "total": len(fichiers)}
    if not ou:
        out |= {"changes": [{"chemin": c, "geste": _geste(x)} for c, x in sorted(changes.items())[:CHANGES]], "changes_total": len(changes)}
    return 200, out


def recherche(dit):
    """Les fichiers dont le chemin porte tous ces mots : d'abord ceux dont c'est le nom, puis ceux qui commencent ainsi."""
    commit, mots = _commit(dit), notes.plier(notes.propre(dit("mot")[:200].encode())).split()[:8]
    if not commit:
        return INCONNU
    vus = []
    for chemin in _arbre(commit)[0] if mots else ():
        plie = notes.plier(chemin)
        if all(mot in plie for mot in mots):
            nom = plie.rpartition("/")[2]
            rang = min(0 if nom == mot or nom.partition(".")[0] == mot else 1 if nom.startswith(mot) else 2 if mot in nom else 3 for mot in mots)
            vus.append((rang, len(chemin), chemin))
    vus.sort()
    return 200, {"commit": commit, "total": len(vus), "resultats": [chemin for _, _, chemin in vus[:TROUVES]]}


# ── Un fichier ────────────────────────────────────────────────────────────────────────────────


def _ouvrir(blob):
    """(ce qu'il est, sa taille, ses octets s'il peut s'afficher)."""
    octets = arbre.tailles([blob]).get(blob, 0)
    if octets > OCTETS_VUS:
        return GROS, octets, b""
    dedans = arbre.lire([blob]).get(blob, b"")
    return (BINAIRE, octets, b"") if b"\0" in dedans else (TEXTE, octets, dedans)


def _texte(octets):
    return octets.decode("utf-8", "replace").removeprefix("\ufeff").replace("\r\n", "\n")


def _reserve(chemin, versions):
    """Ce qui retient d'afficher l'une de ces versions du fichier : (ce que c'est, sa ligne), ou None."""
    if secret.par_son_nom(chemin):
        return "un secret, d'après son nom", 0
    return next((vu for octets in versions if (vu := secret.dans_le_texte(_texte(octets), imports.extension(chemin)))), None)


def _ce_que_change(change, montrer):
    """Ce que la tâche change dans ce fichier : son geste, et la comparaison quand elle peut se lire."""
    versions = {blob: _ouvrir(blob) for blob in (change.avant, change.apres) if blob}
    out = {"geste": _geste(change), "etat": next((etat for etat, _, _ in versions.values() if etat != TEXTE), TEXTE)}
    if out["etat"] != TEXTE:
        return out
    if not montrer and _reserve(change.chemin, [dedans for _, _, dedans in versions.values()]):
        return {**out, "etat": SECRET}
    lignes, coupe = arbre.comparer(*(versions[blob][2] if blob else b"" for blob in (change.avant, change.apres)))
    return {**out, "lignes": [(signe, _rogner(texte)) for signe, texte in lignes], "coupe": coupe}


def _rogner(ligne):
    return ligne if len(ligne) <= LIGNE else f"{ligne[:LIGNE]} …"


def fichier(dit):
    commit, chemin, montrer = _commit(dit), dit("chemin"), dit("montrer") == "1"
    if not commit:
        return INCONNU
    (fichiers, presents), change = _arbre(commit), _ce_qui_change(commit).get(chemin)
    out = {"chemin": chemin, "commit": commit, "change": _ce_que_change(change, montrer) if change else None}
    if chemin not in fichiers:
        retire = change and not change.apres
        return (200, {**out, "etat": PARTI}) if retire else (200, {**out, "etat": AILLEURS}) if chemin in presents and not any(c.startswith(f"{chemin}/") for c in presents) else INCONNU
    etat, octets, dedans = _ouvrir(fichiers[chemin])
    out |= {"etat": etat, "octets": octets, "langue": imports.langue(chemin)[0]}
    if etat != TEXTE:
        return 200, out
    if not montrer and (vu := _reserve(chemin, [dedans])):
        return 200, {**out, "etat": SECRET, "quoi": vu[0], "ligne": vu[1]}
    lignes = _texte(dedans).split("\n")
    return 200, {**out, "texte": "\n".join(map(_rogner, lignes)), "rognees": sum(len(x) > LIGNE for x in lignes)}


def _notes(chemin):
    """Les notes de la branche principale qui citent ce fichier, celles qui ne valent plus à la fin."""
    vues = [{"chemin": note.chemin, "titre": note.titre, "statut": note.statut} for note in memoire.courant().citent(chemin)]
    return sorted(vues, key=lambda x: (x["statut"] == notes.CADUC, x["titre"].lower()))[:NOTES]


def liens(dit):
    """Qui l'utilise, ce qu'il utilise, le composant où il est, et les notes qui le citent. 202 : l'index de ce commit se bâtit encore."""
    commit, chemin = _commit(dit), dit("chemin")
    if not commit or chemin not in _arbre(commit)[0]:
        return INCONNU
    index = calcul.index(commit, PATIENCE)
    if not index:
        return ATTEND
    vu = index.fiche(chemin)
    for x in (*vu["utilise"], *vu["utilise_par"]):
        x["composant"] = index.composant(x["chemin"])
    return 200, {**vu, "notes": memoire.sans_echec("notes d'un fichier", lambda: _notes(chemin), [])}


def histoire(dit):
    """Ses derniers commits. Un fichier retiré garde les siens."""
    commit, chemin = _commit(dit), dit("chemin")
    if not commit or chemin not in _arbre(commit)[0] and chemin not in _ce_qui_change(commit):
        return INCONNU
    return 200, {"commits": arbre.histoire(commit, chemin)}


# ── Le graphe ─────────────────────────────────────────────────────────────────────────────────


def composants(dit):
    """Les composants et leurs liens, les plus reliés d'abord. La page n'en dessine qu'une poignée à la fois."""
    commit = _commit(dit)
    if not commit:
        return INCONNU
    index = calcul.index(commit, PATIENCE)
    if not index:
        return ATTEND
    siens, entre = index.composants()
    poids = Counter()
    for (de, vers), (surs, supposes) in entre.items():
        poids.update({de: surs + supposes, vers: surs + supposes})
    gardes = sorted(siens, key=lambda nom: (-poids[nom], -siens[nom][0], nom))[:COMPOSANTS]
    la, changes = set(gardes), Counter(index.composant(c) for c in _ce_qui_change(commit))
    return 200, {
        "commit": commit, "total": len(siens), "coupe": index.coupe,
        "composants": [{"nom": nom, "paquet": index.paquet(nom), "dossier": index.ou(nom), "fichiers": siens[nom][0], "langue": max(siens[nom][1], key=siens[nom][1].get, default=""), "touches": changes[nom]} for nom in gardes],
        "liens": [{"de": de, "vers": vers, "surs": surs, "supposes": supposes} for (de, vers), (surs, supposes) in entre.items() if de in la and vers in la],
        "non_lus": Counter(lu.langue for lu in index.lus.values() if lu.langue and not lu.lue).most_common(12),
    }  # fmt: skip


def entre(dit):
    """Les fichiers par lesquels un composant en utilise un autre."""
    commit, de, vers = _commit(dit), dit("de"), dit("vers")
    if not commit:
        return INCONNU
    index = calcul.index(commit, PATIENCE)
    if not index:
        return ATTEND
    vus = [{"de": a, "vers": b, "genre": genre, "raison": index.genre(a, b)[1]} for a, siens in index.liens.items() if index.composant(a) == de for genre, b in siens if index.composant(b) == vers]
    vus.sort(key=lambda x: (x["genre"] not in lieux.SURS, paquets.sert_aux_tests(x["de"]), x["de"], x["vers"]))
    return 200, {"liens": vus[:PAIRES], "total": len(vus)}


ADRESSES = {"dossier": dossier, "recherche": recherche, "fichier": fichier, "liens": liens, "histoire": histoire, "composants": composants, "entre": entre}
