"""Le nom d'une tâche : ce que rend le modèle, et ce qui le remplace quand il se tait. Aucun modèle n'est appelé.

    python3 -m unittest tests.test_nommer
"""

import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from unittest import mock

from atboard.socle import commun, depot, reglages
from atboard.taches import liste, nommer, registre


class Nom(unittest.TestCase):
    def test_jamais_un_mot_coupe(self):
        self.assertEqual(commun.slug("Rouvrir la page sur l'onglet que le lecteur a quitté, au lieu de l'accueil"),
                         "rouvrir-la-page-sur-l-onglet-que-le-lecteur-a")  # fmt: skip
        self.assertEqual(len(commun.slug("x" * 80)), 48)
        self.assertEqual(commun.slug("…"), "tache")

    def test_decrire_la_tache_de_ce_worktree(self):
        ici = os.path.realpath(os.getcwd())
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(depot, "worktrees", return_value=[{"chemin": "/ailleurs", "nom": "b"}, {"chemin": ici, "nom": "a"}]), \
                mock.patch.object(reglages, "REGISTRE", tmp), contextlib.redirect_stdout(io.StringIO()) as sortie, contextlib.redirect_stderr(io.StringIO()):  # fmt: skip
            dite = lambda: tuple(registre.reg_read("a").get(k) for k in ("titre", "description"))  # noqa: E731
            for argv in (["court"], ["x" * 91], ["Titre correct", "x" * 301], []):
                with self.assertRaises(SystemExit):
                    liste.cmd_decrire(argv)
            self.assertEqual(dite(), (None, None))
            liste.cmd_decrire(["Bouton d'envoi grisé pendant l'envoi", "Il redevient\n actif après."])
            self.assertEqual(dite(), ("Bouton d'envoi grisé pendant l'envoi", "Il redevient actif après."))
            # Le titre est posé : seule la description suit le travail, et l'agent l'apprend.
            liste.cmd_decrire(["Envoi : tout autre chose", "Et la saisie aussi."])
            self.assertEqual(dite(), ("Bouton d'envoi grisé pendant l'envoi", "Et la saisie aussi."))
            self.assertIn("Elle garde ce titre, donné une fois pour toutes ; « Envoi : tout autre chose » n'est pas retenu.", sortie.getvalue())
            liste.cmd_decrire(["Seulement ceci."])
            self.assertEqual(dite(), ("Bouton d'envoi grisé pendant l'envoi", "Seulement ceci."))
            liste.cmd_decrire(["--titre", "Envoi : le nom que veut le propriétaire"])
            self.assertEqual(dite(), ("Envoi : le nom que veut le propriétaire", "Seulement ceci."))


class Repli(unittest.TestCase):
    def test_sans_ses_formules(self):
        for dite, attendu in {
            "Ok très bien, est-ce qu'on peut améliorer la page d'accueil ?": "Améliorer la page d'accueil",
            "Peux-tu corriger le tri de la liste": "Corriger le tri de la liste",
            "Peux tu analyser la façon dont tu gères les conversations": "Analyser la façon dont tu gères les conversations",
            "Bonjour ! Il faudrait que la page s'ouvre": "Que la page s'ouvre",
            "Est-ce qu’on peut trier la liste ?": "Trier la liste",
            "Corrige le tri": "Corrige le tri",
            "Bonsoir la compagnie": "Bonsoir la compagnie",  # « bon » n'est pas « bonsoir »
            "Ok merci": "Ok merci",  # il n'en resterait rien
            "On va-et-vient sans cesse": "On va-et-vient sans cesse",
        }.items():
            self.assertEqual(nommer.epurer(dite), attendu, dite)

    def test_le_nom_de_la_branche(self):
        self.assertEqual(nommer.base("Peux-tu corriger le tri ? Il saute."), "corriger-le-tri")
        self.assertEqual(nommer.base("Peux-tu corriger le tri ?", "Tri de la liste"), "tri-de-la-liste")
        self.assertEqual(nommer.base("…"), "tache")


class Modele(unittest.TestCase):
    def test_ce_qui_fait_un_titre(self):
        for dit, attendu in {
            "Tri de la liste\n": "Tri de la liste", "« tri de la liste. »": "Tri de la liste", '**"Tri  de la liste"**': "Tri de la liste",
            "": "", "Tri": "", "Voici un titre :\nTri de la liste": "", "x" * 91: "", "Tri\x1b[31m de la liste": "Tri[31m de la liste",
        }.items():  # fmt: skip
            self.assertEqual(nommer.propre(dit), attendu, dit)

    def appeler(self, retour=None, compte="second", root=True, **leve):
        fait = subprocess.CompletedProcess([], 0, json.dumps({"result": "Tri de la liste", "is_error": False}), "") if retour is None else retour
        with mock.patch.object(subprocess, "run", return_value=fait, **leve) as run, mock.patch.object(nommer.os, "geteuid", return_value=0 if root else 1000), \
                mock.patch.object(nommer.shutil, "which", return_value="/usr/bin/systemd-run"), mock.patch.object(commun, "dire") as dire:  # fmt: skip
            titre = nommer.nommer("SECRET : corrige le tri", compte)
        self.assertNotIn("SECRET", str(dire.mock_calls))  # la consigne ne va pas au journal du service
        return titre, run.call_args

    def test_le_compte_de_la_tache_sans_outil_ni_trace(self):
        titre, (args, options) = self.appeler()
        self.assertEqual(titre, "Tri de la liste")
        claude = args[0][args[0].index(reglages.CLAUDE) :]
        self.assertEqual(claude[claude.index("--tools") + 1], "")
        self.assertLessEqual({"--safe-mode", "--strict-mcp-config", "--no-session-persistence"}, set(claude))
        self.assertLessEqual({f"--setenv=CLAUDE_CONFIG_DIR={reglages.PROFILS['second']}", f"--slice={reglages.SLICE}"}, set(args[0]))  # hors du service de la page
        self.assertNotIn("SECRET", " ".join(args[0]))  # une ligne de commande se lit de toute la machine
        self.assertIn("SECRET", options["input"])
        _, (args, options) = self.appeler(root=False)
        self.assertEqual((args[0][0], options["env"]["CLAUDE_CONFIG_DIR"]), (reglages.CLAUDE, reglages.PROFILS["second"]))

    def test_rien_n_attend_ni_n_echoue_sans_lui(self):
        rate = lambda code, sortie: subprocess.CompletedProcess([], code, sortie, "")  # noqa: E731
        for retour in (rate(1, ""), rate(0, "pas du json"), rate(0, "[]"), rate(0, '{"is_error": true, "result": "Credit balance is too low"}'), rate(0, "{}")):
            self.assertEqual(self.appeler(retour)[0], "", retour.stdout)
        for erreur in (subprocess.TimeoutExpired("claude", 25), FileNotFoundError("claude")):
            self.assertEqual(self.appeler(side_effect=erreur)[0], "")
        titre, appel = self.appeler(compte="codex")  # la consigne ne va pas chez un autre que celui qui fera la tâche
        self.assertEqual((titre, appel), ("", None))


if __name__ == "__main__":
    unittest.main()
