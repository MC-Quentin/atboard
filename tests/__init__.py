"""Les tests de l'outil (aucun ne touche à la machine) : `python3 -m unittest discover -s tests -t .`"""

import glob
import os
import shutil

OUTIL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEPOT = OUTIL
NGINX = "installation/nginx.conf"
NODE = shutil.which("node")  # absent : les tests de la page dans Node sont sautés
# Avant tout import de l'outil : les réglages d'une installation inventée, jamais ceux de la machine.
os.environ["ATBOARD_CONFIG"] = os.path.join(OUTIL, "tests", "config.toml")
os.environ["ATBOARD_COMPTES"] = os.environ["ATBOARD_AJUSTES"] = os.environ["ATBOARD_LIVRAISONS"] = os.environ["ATBOARD_TESTS"] = ""  # ni les comptes que sa page y aurait ajoutés, ni ce qu'elle y aurait réglé, ni ses livraisons
os.environ["ATBOARD_JUMELAGE"] = ""  # ni les machines qu'on y a jumelées
os.environ["ATBOARD_CONTEXTES"] = ""  # ni les fiches et les échanges de ses tâches : un test qui en veut a son dossier
os.environ["ATBOARD_QUOTAS"] = ""  # ni ce qu'il reste à ses comptes
for _cle in ("ATBOARD_PAGE_ORIGINE", "ATBOARD_APP_ORIGINE", "ATBOARD_PROPRIETAIRE_ID", "ATBOARD_COMMANDE", "ATBOARD_VERSIONS_SOCKET",
             "ATBOARD_TRAITEMENTS_SOCKET", "ATBOARD_TRAITEMENTS_JOURNAL", "HEAVY_LOCK"):
    os.environ.pop(_cle, None)


# Un test qui crée un dépôt n'hérite d'aucune variable de git : avec GIT_DIR et GIT_WORK_TREE, son `git init` écrirait dans la
# configuration d'un vrai dépôt, et son commit irait sur la branche en cours (tests/test_isolement.py).
for _cle in [_nom for _nom in os.environ if _nom.startswith("GIT_")]:
    del os.environ[_cle]


def lire(chemin):
    """Le texte d'un fichier du dépôt."""
    with open(os.path.join(DEPOT, chemin), encoding="utf-8") as f:
        return f.read()


def lire_page():
    """Tout ce que la page envoie au navigateur : son HTML, ses styles, ses modules."""
    return "\n".join(lire(os.path.relpath(p, DEPOT)) for p in [f"{OUTIL}/page/index.html", *sorted(glob.glob(f"{OUTIL}/page/*/*.css") + glob.glob(f"{OUTIL}/page/*/*.js"))])
