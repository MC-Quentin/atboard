"""La branche principale du dépôt est celle que disent les réglages (`[projet] branche`) : « main », « master », « trunk »…

De vrais dépôts, dans un dossier temporaire, et un processus neuf avec ces réglages : une tâche en part, l'arbre principal la suit, son
commit s'y pose, et le garde-fou la protège, elle."""

import ast
import glob
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from atboard.outil import projets
from atboard.socle import reglages
from installation import prerequis
from tests import OUTIL, test_installation
from tests.test_reglages import LIRE, charger, lance

PILOTE = """
import json, os
from atboard.apercu import ouverts
from atboard.pr import annoncer, decider, regles
from atboard.relecture import consignes
from atboard.socle import commun, declaration, depot, reglages
from atboard.taches import lancement, synchro, worktrees
from atboard.versions import poser
from installation import crochets, machine
vu = {"page": declaration.pour_la_page()["branche"], "avant": depot.git("rev-parse", "HEAD")}
vu["synchro"] = [synchro.avancer(), depot.git("rev-parse", "HEAD") == depot.git("rev-parse", reglages.ORIGINE)]
chemin, branche = worktrees.create_worktree("essai")
vu["part"] = [branche, depot.git("rev-parse", "HEAD", cwd=chemin) == depot.git("rev-parse", "origin/trunk"), worktrees.rien_a_elle("essai", chemin)]
commun.ecrire(f"{chemin}/a.txt", "a")
depot.git("add", "a.txt", cwd=chemin)
depot.git("commit", "-q", "-m", "Un ajout", cwd=chemin)
vu["ici"] = worktrees.commits_only_here(chemin)
commit, refus = poser._commit(depot.git("rev-parse", "HEAD", cwd=chemin), "Un ajout")
vu["pose"] = [refus, depot.git("rev-parse", f"{commit}^") == depot.git("rev-parse", "origin/trunk")]
crochets.poser(machine.Machine(sortie=lambda *_: None), crochets.prevoir(machine.Machine())[0])
vu["pousse"] = [commun.run(["git", "push", "-q", "origin", f"HEAD:{ref}"], cwd=chemin, check=False, quiet=True).returncode for ref in ("trunk", "main", branche)]
pr = {"state": "OPEN", "isDraft": False, "headRefOid": "x"}
vu["pr"] = [regles.merge_refusal({**pr, "baseRefName": base}, "y", None, [], []) for base in ("main", "trunk")]
pr = {**pr, "number": 1, "title": "Un ajout", "url": "", "labels": []}
vu["a_decider"] = [regles.fusionnable({**pr, "baseRefName": base}, "faible") for base in ("main", "trunk")]
vu["a_essayer"] = [decider.pas_a_essayer({**pr, "isDraft": True, "headRefName": "x", "baseRefName": base}, []) for base in ("main", "trunk")]
vu["non_pousses"] = decider._non_pousses(branche, None)  # « main », poussée plus haut, a déjà ce commit : ce n'est pas elle qui compte
vu["conflit"] = annoncer.ligne({**pr, "mergeable": "CONFLICTING"}, None, None)["texte"]
vu["dit"] = [lancement.accueil("essai"), consignes.PROMPT.format(n=1, titre="", sha="", base="", corps="", projet="", precedentes="", portee="", regles="", branche=reglages.BRANCHE)]
vu["tetes"] = len(ouverts.tetes_de_main())
print(json.dumps(vu))
"""


class Depot(test_installation.Banc):
    """Ce que l'installation dit du dépôt du projet avant de rien poser : git le lit, et la branche des réglages y est."""

    def dit(self):
        return [(niveau, texte.replace(self.tmp, "")) for niveau, texte in prerequis._depot(self.machine())]

    def git(self, *args):
        test_installation.git(*args, cwd=self.depot)

    def test_la_branche_des_reglages(self):
        self.assertEqual(self.dit(), [])  # un dépôt tout neuf, sans commit, est déjà sur la sienne
        self.git("commit", "-q", "--allow-empty", "-m", "un")
        self.git("checkout", "-q", "-b", "essai")
        (niveau, texte), = self.dit()
        self.assertEqual((niveau, "est sur « essai », pas sur « main »" in texte), (prerequis.ATTENTION, True))
        self.git("checkout", "-q", "--detach")
        self.assertIn("est sur « aucune branche »", self.dit()[0][1])
        self.git("checkout", "-q", "essai")
        self.git("branch", "-q", "-m", "main", "master")
        (niveau, texte), = self.dit()
        self.assertEqual((niveau, "n'a pas de branche « main »" in texte, 'écris `branche = "essai"`' in texte), (prerequis.BLOQUE, True, True))
        with mock.patch.object(reglages, "BRANCHE", "master"):
            self.git("checkout", "-q", "master")
            self.assertEqual(self.dit(), [])

    def test_ce_qui_empeche_d_y_travailler(self):
        refus = "fatal: detected dubious ownership in repository at '/srv/projet'"
        with mock.patch.object(prerequis, "_git", lambda m, *args: (128, "", refus)):
            (niveau, texte), = self.dit()
        self.assertEqual((niveau, "git config --global --add safe.directory" in texte), (prerequis.BLOQUE, True))  # et non « pas un dépôt »
        with mock.patch.object(reglages, "MAIN", "/srv/ailleurs"):
            os.makedirs(self.ici("/srv/ailleurs"))
            (niveau, texte), = self.dit()
        self.assertEqual((niveau, "n'est pas un dépôt git" in texte), (prerequis.BLOQUE, True))

    def test_un_projet_de_plus_garde_la_sienne(self):
        ecrit = projets.reglages_de("jeu", "Jeu", "/srv/jeu", "exemple/jeu", "trunk")
        self.assertIn('github = "exemple/jeu"\nbranche = "trunk"\n', ecrit)
        self.assertNotIn("\nbranche = ", projets.reglages_de("jeu", "Jeu", "/srv/jeu", "exemple/jeu"))


class Branche(unittest.TestCase):
    def test_un_depot_dont_la_branche_principale_n_est_pas_main(self):
        for nom in ("trunk", "développement"):
            with self.subTest(branche=nom), tempfile.TemporaryDirectory() as tmp:
                self.suivre(nom, os.path.realpath(tmp))

    def suivre(self, principale, t):
        env = {**os.environ, "HOME": t, "GIT_CONFIG_NOSYSTEM": "1", **{f"GIT_{qui}_{quoi}": x for qui in ("AUTHOR", "COMMITTER") for quoi, x in (("NAME", "t"), ("EMAIL", "t@example.invalid"))}}
        git = lambda *args, cwd=t: subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()  # noqa: E731
        git("init", "-q", "--bare", "-b", principale, "origine")
        for nom in ("depot", "ailleurs"):
            git("clone", "-q", "origine", nom)
            if nom == "depot":
                git("checkout", "-q", "-B", principale, cwd=f"{t}/depot")
            git("commit", "-q", "--allow-empty", "-m", f"depuis {nom}", cwd=f"{t}/{nom}")
            git("push", "-q", "origin", principale, cwd=f"{t}/{nom}")
        with open(f"{t}/projet.toml", "w", encoding="utf-8") as f:
            f.write(f'[projet]\ndepot = "{t}/depot"\nbranche = "{principale}"\n[machine]\ndomicile = "{t}"\n[outils]\nclaude = "/nulle/part/claude"\ncodex = "/nulle/part/codex"\n[chemins]\netat = "{t}/etat"\netat_discord = "{t}/discord"\n'
                    '[comptes.principal]\nconnecteur = "mistral"\n')  # fmt: skip
        fait = subprocess.run([sys.executable, "-B", "-c", PILOTE.replace("trunk", principale)], cwd=OUTIL, env={**env, "ATBOARD_CONFIG": f"{t}/projet.toml", "ATBOARD_PUSH_MAIN": "0"}, capture_output=True, text=True, timeout=120)
        self.assertEqual(fait.returncode, 0, fait.stderr)
        vu = json.loads(fait.stdout)
        self.assertEqual((vu["page"], vu["synchro"], vu["part"], vu["ici"], vu["pose"]), (principale, [0, True], ["tache/essai", True, True], 1, [None, True]))
        self.assertEqual(([code != 0 for code in vu["pousse"]], vu["tetes"]), ([True, False, False], 1))  # elle est gardée ; « main » n'est ici qu'un nom comme un autre
        self.assertEqual([(f"ne vise pas {principale}" in (dit or "")) for dit in vu["pr"]], [True, False])
        self.assertEqual([(f"ne vise pas {principale}" in dit) for dit in vu["a_essayer"]], [True, False])
        self.assertEqual((vu["a_decider"], vu["non_pousses"], f"En conflit avec {principale}" in vu["conflit"]), ([False, True], 1, True))
        self.assertEqual([(principale in dit, "main" in dit.split()) for dit in vu["dit"]], [(True, False)] * 2)

    def test_un_nom_que_rien_ne_peut_interpreter(self):
        self.assertEqual([nom for nom in ("main", "release/2.x", "développement", "a b", "-x", "a..b", "x.lock", "x/", "$(x)", "x\n", "", None) if reglages.branche_valide(nom)], ["main", "release/2.x", "développement"])

    def test_une_branche_refusee_arrete_tout_plutot_que_de_devenir_main(self):
        for faux in ('"a b"', '"-x"', '"x/"', '"a..b"', '"$(x)"', "3", "false", '["trunk"]'):
            fait = lance(LIRE, f"[projet]\nbranche = {faux}\n")
            self.assertNotEqual((fait.returncode, fait.stdout), (0, ""), faux)
            self.assertRegex(fait.stderr.strip(), r"^atboard : `\[projet\] branche` \(/\S+projet\.toml\) : l'outil ne sait pas suivre une branche nommée .+$", faux)
            self.assertEqual((fait.stdout, "Traceback" in fait.stderr), ("", False), faux)
        for ecrit, attendu in (("développement", "développement"), ("release/2.x", "release/2.x"), ("", "main")):
            r = charger(f'[projet]\nbranche = "{ecrit}"\n')
            self.assertEqual((r["BRANCHE"], r["ORIGINE"]), (attendu, f"origin/{attendu}"))

    def test_aucune_n_est_ecrite_dans_le_code(self):
        """« main » n'y est plus qu'une clé de ce que l'outil range ou lit, le réglage de ce nom, ou la vue de l'app que nginx appelle ainsi."""
        for chemin in [c for d in ("atboard", "installation") for c in glob.glob(f"{OUTIL}/{d}/**/*.py", recursive=True)]:
            with open(chemin, encoding="utf-8") as f:
                arbre = ast.parse(f.read())
            cles = {id(x) for n in ast.walk(arbre) for x in ([n.slice] if isinstance(n, ast.Subscript) else n.keys if isinstance(n, ast.Dict) else n.args if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_lu" else ())}
            docs = {id(n.body[0].value) for n in ast.walk(arbre) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr)}
            ecrits = [n.value for n in ast.walk(arbre) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in cles | docs and (n.value == "main" or "origin/main" in n.value or "heads/main" in n.value)]
            permis = ("socle/reglages.py", "outil/projets.py", "lab/visee.py", "impact/paquets.py", "impact/resoudre.py")  # sa valeur par défaut ; `X-Atboard-Vue`, le même pour toute branche ; la clé « main » d'un package.json
            self.assertEqual(set(ecrits), {"main"} if chemin.endswith(permis) else set(), chemin)


if __name__ == "__main__":
    unittest.main()
