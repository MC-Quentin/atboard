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
for _cle in ("ATBOARD_PAGE_ORIGINE", "ATBOARD_APP_ORIGINE", "ATBOARD_PROPRIETAIRE_ID", "ATBOARD_COMMANDE", "ATBOARD_VERSIONS_SOCKET",
             "ATBOARD_TRAITEMENTS_SOCKET", "ATBOARD_TRAITEMENTS_JOURNAL", "HEAVY_LOCK"):
    os.environ.pop(_cle, None)


def lire(chemin):
    """Le texte d'un fichier du dépôt."""
    with open(os.path.join(DEPOT, chemin), encoding="utf-8") as f:
        return f.read()


def lire_page():
    """Tout ce que la page envoie au navigateur : son HTML, ses styles, ses modules."""
    return "\n".join(lire(os.path.relpath(p, DEPOT)) for p in [f"{OUTIL}/page/index.html", *sorted(glob.glob(f"{OUTIL}/page/*/*.css") + glob.glob(f"{OUTIL}/page/*/*.js"))])
