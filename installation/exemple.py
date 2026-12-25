"""L'exemple de réglages (reglages.exemple.toml), lu comme la liste de tous les réglages et de leur valeur par défaut.

Dans l'exemple, une ligne « #cle = valeur » (sans espace après le « # ») est un réglage à sa valeur par défaut ; les autres
commentaires sont de la prose. Un test tient cette liste égale à ce que lit atboard/socle/reglages.py : elle sert donc à
dire, avant d'installer, ce qu'un fichier de réglages contient d'inconnu ou d'ignoré.
"""

import os
import re
import tomllib

CHEMIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reglages.exemple.toml")
REGLAGE = re.compile(r"^#([a-z_]+ = \S.*)$")
# Les tables dont les clés sont au choix de l'installation : un compte par nom, un salon par clé, un dossier par nom, un script par nom.
LIBRES = (("comptes",), ("connecteurs",), ("discord", "salons"), ("pr", "hors_apercu"), ("machine", "scripts"), ("machine", "programmes"), ("lab", "cibles"), ("lab", "budgets"))
NOMMEES = (("comptes",), ("connecteurs",))  # celles dont chaque clé est elle-même une table, faite comme celle de l'exemple
DECLARE = re.compile(r"(?m)^#   \[connecteurs\.\w+\]\n(?:#   .*\n)+")


def texte(decommente=False):
    """L'exemple tel qu'il est écrit ; `decommente` : avec tous ses réglages, chacun à sa valeur par défaut."""
    with open(CHEMIN, encoding="utf-8") as f:
        lignes = f.read().split("\n")
    return "\n".join(REGLAGE.sub(r"\1", ligne) if decommente else ligne for ligne in lignes)


def connecteur_declare():
    """Le connecteur que l'exemple déclare en commentaire : tout ce qui peut s'en écrire. Il n'a pas de valeur par défaut."""
    bloc = DECLARE.search(texte())[0]
    return tomllib.loads(re.sub(r"(?m)^#   ", "", bloc))["connecteurs"]


def complet():
    """Tous les réglages de l'exemple : {section: {clé: valeur par défaut}}, et les clés hors section."""
    return {**tomllib.loads(texte(decommente=True)), "connecteurs": connecteur_declare()}


def _modele(chemin):
    """Ce que l'exemple attend à cet endroit d'un fichier de réglages ; None : rien de connu."""
    ici = complet()
    for i, cle in enumerate(chemin):
        if chemin[:i] in NOMMEES:  # un compte, quel que soit son nom : comme le premier de l'exemple
            cle = next(iter(ici))
        if not isinstance(ici, dict) or cle not in ici:
            return None
        ici = ici[cle]
    return ici


def _du_type(valeur, modele):
    """Comme atboard/socle/reglages.py : la valeur n'est lue que si elle a le type de sa valeur par défaut."""
    if isinstance(modele, bool) or isinstance(valeur, bool):
        return isinstance(modele, bool) and isinstance(valeur, bool)
    return isinstance(valeur, type(modele))


def ecarts(contenu, chemin=()):
    """Ce qu'un fichier de réglages contient que l'outil ne lira pas : [(« [section] clé », pourquoi)]."""
    vus = []
    for cle, valeur in contenu.items():
        ou = (*chemin, cle)
        nom = f"[{'.'.join(chemin)}] {cle}" if chemin else cle
        if chemin in LIBRES and chemin not in NOMMEES:
            continue
        modele = _modele(ou)
        if modele is None:
            vus.append((nom, "inconnu de l'outil (une faute de frappe ?)"))
        elif not _du_type(valeur, modele):
            vus.append((nom, f"ignoré : {_GENRES.get(type(modele), 'une autre valeur')} est attendu"))
        elif isinstance(valeur, dict) and ou not in LIBRES or ou in NOMMEES:
            vus += ecarts(valeur, ou)
    return vus


_GENRES = {str: "un texte entre guillemets", int: "un nombre entier", bool: "true ou false", list: "une liste", dict: "une table"}
