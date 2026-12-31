"""Le dossier d'état se partage avec les modules du projet : ce que l'outil y ajoute va dans un dossier à lui (`reglages.A_PART`), et un fichier
étranger qui porte un de ses noms n'est ni lu, ni changé, ni signalé. Le registre des livraisons a le même essai dans tests/test_livraisons_notees.py.

    python3 -m unittest tests.test_etat_a_part
"""

import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from atboard.ci import lieux, minutes, passages
from atboard.conversations import copie
from atboard.livraison import journal
from atboard.memoire import etat
from atboard.moteurs import quotas
from atboard.pr import a_la_main, refus
from atboard.socle import commun, reglages
from atboard.taches import apercus_seuls
from tests import OUTIL, lire
from tests.test_pr import regler

# Ce que l'outil écrit à la racine de l'état depuis la 0.7.1 ou avant. Cette liste ne s'allonge pas : un projet y a peut-être déjà pris le nom suivant.
RACINE = {
    "a_decider.json", "agents", "ajustes.json", "apercus-durees.json", "apercus-ouverts.json", "brief", "brouillons", "captures", "departs", "derniere.md", "derniere_tete",
    "installation-posee.json", "installation.json", "installation.lock", "jetons", "jointes", "lab", "logs", "relecture", "rendu-declare.json", "serveurs-eteints", "seuils.json",
    "suivi-pr.lock", "suivi.json", "sync-main.alerte", "sync-main.lock", "taches", "traitements.jsonl", "validees.json",
}  # fmt: skip
CHEMINS = """import json
from atboard.ci import minutes, passages
from atboard.memoire import etat
from atboard.livraison import journal
from atboard.pr import a_la_main, refus
from atboard.socle import reglages as r
from atboard.taches import apercus_seuls
print(json.dumps([r.LIVRAISONS, r.TESTS, r.QUOTAS, r.CONTEXTES, etat._fichier(), minutes._fichier(), passages.dossier(), refus._fichier(), apercus_seuls.NOTES, a_la_main._fichier(), journal.dossier()]))"""
NOMS = ["livraisons.json", "tests.json", "quotas.json", "contextes", "memoire.json", "minutes.json", "tests", "ci-refus.json", "apercus-seuls.json", "controles-main.json", "livraisons"]


def etrangers(racine):
    """Les fichiers d'un module du projet, sous chacun de ces noms ; {chemin: contenu}."""
    for nom in NOMS:
        if nom.endswith(".json"):
            commun.ecrire(f"{racine}/{nom}", '[{"du": "projet"}]')
    for i in range(passages.GARDES + 5):  # plus que l'outil n'en garde : son ménage n'y passe pas
        commun.ecrire(f"{racine}/tests/{i}.json", "{}")
    commun.ecrire(f"{racine}/contextes/route/echanges.jsonl", "du projet\n")
    return contenus(racine)


def contenus(racine):
    return {c: commun.lire(c) for c in glob.glob(f"{racine}/**", recursive=True) if os.path.isfile(c) and not c.startswith(f"{racine}/{reglages.A_PART}/")}


class Noms(unittest.TestCase):
    def test_rien_de_neuf_a_la_racine(self):
        vus = {nom for f in glob.glob(f"{OUTIL}/atboard/**/*.py", recursive=True) for nom in re.findall(r'\bSTATE(?:\}| \+ ")/([\w.-]+)', lire(os.path.relpath(f, OUTIL)))}
        self.assertLessEqual(vus, RACINE, "un fichier d'état de plus va dans `reglages.A_PART`, où aucun module ne peut avoir pris son nom")
        self.assertGreater(len(vus), 20)

    def test_les_chemins_d_une_vraie_installation(self):
        """Sans ce que les tests éteignent : dans un programme à part, avec un dossier d'état à lui."""
        with tempfile.TemporaryDirectory() as tmp:
            with open(f"{tmp}/config.toml", "w", encoding="utf-8") as f:
                f.write(lire("tests/config.toml") + f'\n[chemins]\netat = "{tmp}/etat"\n')
            env = {**{k: v for k, v in os.environ.items() if not k.startswith("ATBOARD_")}, "ATBOARD_CONFIG": f.name}
            vu = subprocess.run([sys.executable, "-c", CHEMINS], cwd=OUTIL, env=env, capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(vu.stdout), [f"{tmp}/etat/atboard-etat/{nom}" for nom in NOMS])


class Ecrits(unittest.TestCase):
    def test_chacun_ecrit_a_cote_de_ce_que_le_projet_a_mis_la(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        ici, a_nous, dits, sha = dossier.name, f"{dossier.name}/atboard-etat", [], "a" * 40
        regler(self, STATE=ici, LIVRAISONS=f"{a_nous}/livraisons.json", TESTS=f"{a_nous}/tests.json", QUOTAS=f"{a_nous}/quotas.json", CONTEXTES=f"{a_nous}/contextes", ESSAI=False, DEPOT_GITHUB="exemple/projet")
        avant = etrangers(ici)
        with mock.patch.object(commun, "dire", dits.append), mock.patch.object(apercus_seuls, "NOTES", f"{a_nous}/apercus-seuls.json"), mock.patch.object(refus, "_sus", {}), \
                mock.patch.object(minutes, "_relever", lambda *_: {"source": minutes.PUBLIC}):  # fmt: skip
            self.assertEqual((lieux.lire(), etat.lire("epingles", list), minutes.lire(), passages.lire(sha), apercus_seuls.notes()), ({}, [], {}, {}, {}))
            lieux.changer(lambda garde: garde.update(lieu="github"))
            with quotas.tenir() as vu:
                self.assertEqual(vu, {"essais": {}, "releves": {}, "dits": {}})
                vu["dits"]["principal"] = 1
            etat.changer(lambda garde: garde.update(epingles=["a.md"]))
            minutes.relever(force=True)
            passages.ouvrir(sha)
            refus._garder("7", "plus de minutes")
            apercus_seuls._noter(sha, 7)
            a_la_main.retenir(sha, [{"cle": "main-1", "nom": "Essai", "composants": ["Site"]}])
            journal.etape("aaaaaaaaaaaa-1", "Construction")
            copie.ouvrir("route")
        self.assertEqual((contenus(ici), dits), (avant, []))
        self.assertLessEqual({n for n in NOMS if n != "livraisons.json"}, set(os.listdir(a_nous)))


if __name__ == "__main__":
    unittest.main()
