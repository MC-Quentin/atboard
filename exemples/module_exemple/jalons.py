"""Les étiquettes (tags) du dépôt du projet : la commande `atboard jalons`, et ce que la page en montre."""

import subprocess

from atboard.socle import reglages

LIMITE = 50  # les plus récentes seulement : la page n'en montre que sur les commits de son historique
DELAI = 10  # secondes. Ce code tourne aussi dans le service de la page, qui ne doit pas rester à l'attendre
# Une étiquette annotée est un objet à part : `*objectname` dit alors le commit qu'elle désigne. Il est vide pour une
# étiquette légère, qui est le commit lui-même. Un nom d'étiquette n'a jamais d'espace : il peut venir en dernier.
FORME = "%(objecttype) %(objectname) %(*objecttype) %(*objectname) %(refname:short)"


def lire(depot=None):
    """[(commit, étiquette)], la plus récente d'abord ; [] si le dépôt ne répond pas. Le commit est dit sur 12
    caractères, comme la page nomme les siens (`commits[].s`)."""
    choix = ["--sort=-creatordate", f"--count={LIMITE}", f"--format={FORME}"]
    cmd = ["git", "-C", depot or reglages.MAIN, "for-each-ref", *choix, "refs/tags"]
    try:
        sortie = subprocess.run(cmd, capture_output=True, text=True, timeout=DELAI, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return []  # ni git, ni dépôt, ou trop lent : la page se passe de jalons, elle ne tombe pas pour autant
    trouves = []
    for ligne in sortie.splitlines():
        champs = ligne.split(" ", 4)
        if len(champs) != 5:
            continue
        genre, objet, genre_vise, vise, nom = champs
        if genre == "tag":
            genre, objet = genre_vise, vise
        if genre == "commit":  # une étiquette peut aussi désigner un fichier ou un dossier : la page n'en ferait rien
            trouves.append((objet[:12], nom))
    return trouves


def cmd_jalons(argv):
    """La commande `atboard jalons` : elle reçoit ce qui suit son nom, et rend son code de sortie (rien : 0)."""
    trouves = lire()
    if not trouves:
        print(f"Aucune étiquette dans {reglages.MAIN}.")
        return 0
    for commit, nom in trouves:
        print(f"{commit}  {nom}")
    return 0


def completer(donnees):
    """Le point « donnees » : l'objet entier que la page reçoit, une fois que l'outil l'a bâti. La page lit `jalons` :
    {commit: [textes]}. Sans étiquette, la clé n'est pas posée : la page tient une clé absente pour vide.

    Ce qui est posé ici va à TOUTE session admise sur la page, pas au seul propriétaire : rien de secret."""
    for commit, nom in lire():
        donnees.setdefault("jalons", {}).setdefault(commit, []).append(nom)
