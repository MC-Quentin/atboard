"""Les règles que le projet se donne (`[projet] regles`), telles qu'elles sont au commit d'une tâche : ce que son agent lit dans le dépôt, sans
que l'outil le lui recopie."""

from atboard.socle import depot, reglages

LIEN = "120000"  # un lien symbolique, dans git : son contenu est le chemin où il mène
PLACE = 60_000  # caractères montrés de chacun


def du_projet(chemin):
    """[{fichier, texte, lien}] à la racine du dépôt ; un fichier absent n'y est pas. Lu dans git : un lien ne fait lire aucun autre fichier
    de la machine. `lien` : le fichier où il mène, « » sinon."""
    vus = {}
    for ligne in (depot.essayer("ls-tree", "HEAD", "--", *reglages.REGLES, cwd=chemin) or "").splitlines() if reglages.REGLES else ():
        (mode, genre, blob), nom = ligne.split("\t")[0].split(), ligne.split("\t")[1]
        lu = depot.essayer("cat-file", "blob", blob, cwd=chemin, texte=False) if genre == "blob" else None
        if lu is not None:
            texte = lu.decode("utf-8", errors="replace").strip()
            vus[nom] = {"fichier": nom, "texte": "" if mode == LIEN else texte[:PLACE], "lien": texte if mode == LIEN else ""}
    return [vus[nom] for nom in reglages.REGLES if nom in vus]
