"""Dire ce qui est en production, et recevoir le commit d'une mise à jour. À changer pour ton projet : les deux fichiers."""

import json
import os

DOSSIER = "/var/lib/mon-projet"
REGISTRE = "livraisons.json"  # [{composant, version, sha, livre, date}, …], une ligne de plus à chaque mise en production
DEMANDE = "a-livrer.json"  # ce que ton script de déploiement lira


def completer(donnees):
    """Le point « donnees ». `livre` : le commit qui tourne vraiment, en 40 caractères. Tu ne le sais pas ? Ne le mets pas :
    la page dira « contenu inconnu », jamais une liste fausse."""
    try:
        with open(f"{DOSSIER}/{REGISTRE}", encoding="utf-8") as f:
            donnees["livraisons"] = json.load(f)
    except (OSError, ValueError):
        pass


def preparer(livraison):
    """Appelée quand le propriétaire a confirmé, dans le service de la page : elle note ou lance, et rend la main tout de suite.
    Le commit est déjà poussé. Rien n'est livré ici : ton script demande son accord juste avant la bascule."""
    chemin = f"{DOSSIER}/{DEMANDE}"
    with open(f"{chemin}.neuf", "w", encoding="utf-8") as f:
        json.dump({"commit": livraison["commit"], "part": [e["numero"] for e in livraison["part"]], "reste": [e["numero"] for e in livraison["reste"]]}, f)
    os.replace(f"{chemin}.neuf", chemin)
    return f"{livraison['commit'][:7]} attend ton script de déploiement."
