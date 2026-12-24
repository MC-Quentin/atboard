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

from atboard.socle import reglages
from tests import OUTIL

PILOTE = """
import json, os
from atboard.apercu import ouverts
from atboard.pr import regles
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
vu["pr"] = [regles.merge_refusal({**pr, "baseRefName": base}, "y", None, None, [], []) for base in ("main", "trunk")]
vu["dit"] = [lancement.accueil("essai"), consignes.PROMPT.format(n=1, titre="", sha="", base="", corps="", projet="", precedentes="", portee="", regles="", branche=reglages.BRANCHE)]
vu["tetes"] = len(ouverts.tetes_de_main())
print(json.dumps(vu))
"""


class Branche(unittest.TestCase):
    def test_un_depot_dont_la_branche_principale_n_est_pas_main(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = os.path.realpath(tmp)
            env = {**os.environ, "HOME": t, "GIT_CONFIG_NOSYSTEM": "1", **{f"GIT_{qui}_{quoi}": x for qui in ("AUTHOR", "COMMITTER") for quoi, x in (("NAME", "t"), ("EMAIL", "t@example.invalid"))}}
            git = lambda *args, cwd=t: subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()  # noqa: E731
            git("init", "-q", "--bare", "-b", "trunk", "origine")
            for nom in ("depot", "ailleurs"):
                git("clone", "-q", "origine", nom)
                if nom == "depot":
                    git("checkout", "-q", "-B", "trunk", cwd=f"{t}/depot")
                git("commit", "-q", "--allow-empty", "-m", f"depuis {nom}", cwd=f"{t}/{nom}")
                git("push", "-q", "origin", "trunk", cwd=f"{t}/{nom}")
            with open(f"{t}/projet.toml", "w", encoding="utf-8") as f:
                f.write(f'[projet]\ndepot = "{t}/depot"\nbranche = "trunk"\n[machine]\ndomicile = "{t}"\n[outils]\nclaude = "/nulle/part/claude"\ncodex = "/nulle/part/codex"\n[chemins]\netat = "{t}/etat"\netat_discord = "{t}/discord"\n'
                        '[comptes.principal]\nconnecteur = "mistral"\n')  # fmt: skip
            fait = subprocess.run([sys.executable, "-B", "-c", PILOTE], cwd=OUTIL, env={**env, "ATBOARD_CONFIG": f"{t}/projet.toml", "ATBOARD_PUSH_MAIN": "0"}, capture_output=True, text=True, timeout=120)
        self.assertEqual(fait.returncode, 0, fait.stderr)
        vu = json.loads(fait.stdout)
        self.assertEqual((vu["page"], vu["synchro"], vu["part"], vu["ici"], vu["pose"]), ("trunk", [0, True], ["tache/essai", True, True], 1, [None, True]))
        self.assertEqual(([code != 0 for code in vu["pousse"]], vu["tetes"]), ([True, False, False], 1))  # « trunk » est gardée ; « main » n'est ici qu'un nom comme un autre
        self.assertEqual([("ne vise pas trunk" in (dit or "")) for dit in vu["pr"]], [True, False])
        self.assertEqual([("trunk" in dit, "main" in dit.split()) for dit in vu["dit"]], [(True, False)] * 2)

    def test_un_nom_que_rien_ne_peut_interpreter(self):
        self.assertEqual([nom for nom in ("main", "release/2.x", "développement", "a b", "-x", "a..b", "x.lock", "x/", "$(x)", "x\n", "", None) if reglages.branche_valide(nom)], ["main", "release/2.x"])

    def test_aucune_n_est_ecrite_dans_le_code(self):
        """« main » n'y est plus qu'une clé de ce que l'outil range, ou le réglage de ce nom."""
        for chemin in [c for d in ("atboard", "installation") for c in glob.glob(f"{OUTIL}/{d}/**/*.py", recursive=True)]:
            with open(chemin, encoding="utf-8") as f:
                arbre = ast.parse(f.read())
            cles = {id(x) for n in ast.walk(arbre) for x in ([n.slice] if isinstance(n, ast.Subscript) else n.keys if isinstance(n, ast.Dict) else n.args if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_lu" else ())}
            docs = {id(n.body[0].value) for n in ast.walk(arbre) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr)}
            ecrits = [n.value for n in ast.walk(arbre) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in cles | docs and (n.value == "main" or "origin/main" in n.value or "heads/main" in n.value)]
            self.assertEqual(set(ecrits), {"main"} if chemin.endswith(("socle/reglages.py", "outil/projets.py")) else set(), chemin)  # sa valeur par défaut


if __name__ == "__main__":
    unittest.main()
