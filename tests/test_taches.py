"""Les tâches : lancer, reprendre, écrire, fermer, retirer un worktree sans rien perdre.

    python3 -m unittest discover -s tests -t .
"""

import contextlib
import io
import json
import os
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from atboard import commandes, conversations
from atboard.apercu import etat
from atboard.conversations import transcription
from atboard.discord import annonces, niveaux
from atboard.memoire import epingles, notes
from atboard.moteurs import ecriture
from atboard.pr import github
from atboard.socle import commun, connecteurs, depot, modules, reglages, systeme
from atboard.taches import depart, lancement, menage, nommer, registre, trouver, worktrees


class Consigne(unittest.TestCase):
    def test_une_liste_n_est_pas_une_option(self):
        self.assertFalse(lancement.as_prompt("- corrige ceci").startswith("-"))
        self.assertEqual(lancement.as_prompt("corrige ceci"), "corrige ceci")
        for commande in ("/compact", "!ls", "# note", "&va"):
            self.assertTrue(lancement.as_prompt(commande).startswith("Consigne :"))


class Conversations(unittest.TestCase):
    """Le module est remplacé : ni tmux, ni Claude, ni GitHub."""

    def setUp(self):
        self.module = mock.Mock(**{"journal.return_value": None, "envoyer.return_value": None, "joignable.return_value": True,
                                   "regler.return_value": None, "resume.return_value": None, "recit.return_value": "",
                                   "avec_jointes.side_effect": lambda nom, texte, noms: (f"{texte} + {noms}" if noms else texte, None)})  # fmt: skip
        self.vivante = self.en_route = False
        self.inscrit, self.prs = "principal", {}  # le compte de sa fiche ; les PR ouvertes
        for module, nom, valeur in (
            (lancement, "conversations", self.module), (trouver, "find_task", lambda nom: {"nom": "t", "chemin": "/w/t", "branche": "tache/t"}),
            (systeme, "session_alive", lambda chemin: self.vivante), (lancement, "launch_hidden", mock.Mock()), (niveaux, "signaler", mock.Mock()),
            (lancement, "tmux", mock.Mock()), (registre, "reg_read", lambda nom: {"compte": self.inscrit}), (github, "prs", lambda: self.prs), (commun, "dire", mock.Mock()),
            (depart, "en_route", lambda nom: self.en_route),
        ):  # fmt: skip
            patch = mock.patch.object(module, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)

    def lance(self, commande, *argv):
        with contextlib.redirect_stdout(io.StringIO()) as sortie:
            return commande(list(argv)), sortie.getvalue()

    def compte(self, *argv):
        self.lance(lancement.cmd_reprendre, "t", *argv)
        return lancement.launch_hidden.call_args.args[3]

    def test_reprendre_sous_le_compte_de_la_derniere_conversation(self):
        self.assertEqual(self.compte(), "principal")
        self.module.journal.return_value = ("second", "/f", 1, 1)
        self.assertEqual(self.compte(), "second")
        self.assertEqual(self.compte("--compte", "principal"), "principal")

    def test_sans_conversation_le_compte_de_sa_fiche_s_il_est_encore_de_l_installation(self):
        self.inscrit = "second"
        self.assertEqual(self.compte(), "second")
        for inscrit in ("parti", None):  # un compte retiré des réglages depuis ; une tâche née sans fiche
            self.inscrit = inscrit
            self.assertEqual(self.compte(), reglages.COMPTE_DEFAUT)
        niveaux.signaler.assert_not_called()  # sans consigne, rien à annoncer
        self.lance(lancement.cmd_reprendre, "t", "--compte", "second", "--consigne", "corrige")
        niveaux.signaler.assert_called_once_with("tache", f"↻ Tâche « t » reprise ({reglages.NOMS_COMPTES['second']}) : corrige", detache=True)

    def test_une_session_neuve_recoit_le_contexte_de_la_tache_avant_la_consigne(self):
        self.lance(lancement.cmd_reprendre, "t", "--consigne", "- corrige")
        commande = lancement.launch_hidden.call_args.args[2]
        self.assertEqual(commande[-1], lancement.contexte("t", "tache/t", None, "/w/t") + "\n\n- corrige")
        self.assertNotIn("--continue", commande)  # rien à continuer dans ce dossier
        self.prs = {"tache/t": {"number": 7}}
        self.lance(lancement.cmd_reprendre, "t")
        dit = lancement.launch_hidden.call_args.args[2][-1]
        self.assertTrue(dit.startswith(lancement.contexte("t", "tache/t", {"number": 7}, "/w/t") + "\n\nFais le point"))
        self.assertIn("PR #7", dit)

    def test_un_autre_compte_commence_une_conversation_neuve_avec_ce_qui_s_est_dit(self):
        """Même s'il a déjà travaillé sur la tâche : son ancien fil en est resté à ce qu'il savait alors."""
        self.module.recit.return_value = "<echanges>\nConsigne de départ :\nun\n</echanges>"
        with tempfile.TemporaryDirectory() as t, mock.patch.object(reglages, "PROFILS", {c: f"{t}/{c}" for c in reglages.PROFILS}):
            for compte in reglages.PROFILS:
                os.makedirs(f"{t}/{compte}/projects/-w-t")
                open(f"{t}/{compte}/projects/-w-t/avant.jsonl", "w").close()
            self.module.journal.return_value = ("principal", "/f", 1, 1)
            self.lance(lancement.cmd_reprendre, "t", "--compte", "second", "--consigne", "applique la deuxième")
            commande = lancement.launch_hidden.call_args.args[2]
            self.assertNotIn("--continue", commande)
            self.assertEqual(commande[-1], f"{lancement.contexte('t', 'tache/t', None, '/w/t')}\n{self.module.recit.return_value}\n\napplique la deuxième")
            self.lance(lancement.cmd_reprendre, "t", "--consigne", "continue")  # le même compte : sa conversation reprend
            commande = lancement.launch_hidden.call_args.args[2]
            self.assertEqual(("--continue" in commande, commande[-1]), (True, "continue"))
        with mock.patch.object(reglages, "AUTRES", {"gpt": "chatgpt"}), mock.patch.object(reglages, "COMPTES", connecteurs.lire({"principal": {}, "gpt": {"connecteur": "chatgpt"}}, None, {}, "/h")), \
                mock.patch.object(ecriture, "derniere", return_value=("avant", {})), mock.patch.object(lancement, "lancer_agent") as lance, mock.patch.dict(reglages.NOMS_COMPTES, gpt="Gpt"):  # fmt: skip
            self.lance(lancement.cmd_reprendre, "t", "--compte", "gpt", "--consigne", "applique la deuxième")
        self.assertEqual((lance.call_args.kwargs["neuve"], "Consigne de départ" in lance.call_args.args[3]), (True, True))

    def test_ecrire(self):
        self.lance(lancement.cmd_ecrire, "t", "--consigne=- corrige")
        self.module.envoyer.assert_not_called()
        self.assertIn("- corrige", lancement.launch_hidden.call_args.args[2][-1])
        lancement.launch_hidden.reset_mock()
        self.vivante = True
        self.assertEqual(self.lance(lancement.cmd_ecrire, "t", "--consigne", "corrige")[0], 0)
        self.module.envoyer.assert_called_once_with("t", "corrige")
        lancement.launch_hidden.assert_not_called()
        self.module.envoyer.return_value = "un dialogue"
        with self.assertRaises(SystemExit):
            self.lance(lancement.cmd_ecrire, "t", "--consigne", "corrige")

    def options(self, *argv):
        """Les options de modèle et de réflexion de la session rouverte."""
        self.lance(lancement.cmd_reprendre, "t", *argv)
        commande = lancement.launch_hidden.call_args.args[2]
        return [x for k, x in enumerate(commande) if x in ("--model", "--effort") or commande[k - 1] in ("--model", "--effort")]

    def test_une_reprise_garde_la_reflexion_de_la_derniere_reponse(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(reglages, "PROFILS", {c: f"{t}/{c}" for c in reglages.PROFILS}):
            os.makedirs(f"{t}/principal/projects/-w-t")
            open(f"{t}/principal/projects/-w-t/avant.jsonl", "w").close()
            self.module.journal.return_value = ("principal", "/f", 1, 1)
            self.assertEqual(self.options(), [])  # le défaut du compte n'est pas pour une conversation commencée
            self.module.resume.return_value = {"effort": "max"}
            self.assertEqual(self.options(), ["--effort", "max"])  # le modèle, Claude Code le garde de lui-même
            self.assertEqual(self.options("--modele", "fable", "--effort", "low"), ["--model", "fable", "--effort", "low"])
            self.assertEqual(self.options("--compte", "second"), ["--model", "opus", "--effort", "medium"])  # une autre conversation : le défaut de l'autre compte
            self.assertEqual(self.options("--compte", "second", "--modele", "haiku"), ["--model", "haiku", "--effort", "medium"])

    def test_un_modele_que_le_compte_refuse_ne_lance_rien(self):
        self.module.journal.return_value = ("second", "/f", 1, 1)
        for argv in (("--modele", "fable"), ("--modele", "gpt")):
            with self.assertRaises(SystemExit):
                self.lance(lancement.cmd_reprendre, "t", *argv)
        lancement.launch_hidden.assert_not_called()
        self.assertEqual(self.options("--modele", "claude-opus-5-5"), ["--model", "claude-opus-5-5", "--effort", "medium"])  # un nom complet : à l'outil de dire

    def test_ecrire_regle_la_session_avant_le_message(self):
        self.lance(lancement.cmd_ecrire, "t", "--consigne=go", "--modele=opus", "--effort=max")  # arrêtée : par les options
        self.assertEqual(lancement.launch_hidden.call_args.args[2][-5:-1], ["--model", "opus", "--effort", "max"])
        self.module.regler.assert_not_called()
        self.vivante = True
        self.lance(lancement.cmd_ecrire, "t", "--consigne", "go", "--effort", "max")
        self.assertEqual([x[0] for x in self.module.method_calls][-3:], ["journal", "regler", "envoyer"])
        self.module.regler.assert_called_once_with("t", None, "max")
        self.module.envoyer.reset_mock()
        self.lance(lancement.cmd_ecrire, "t", "--modele", "opus")  # le réglage seul
        self.module.regler.return_value = "un dialogue"
        with self.assertRaises(SystemExit):  # pas réglée : le message ne part pas avec l'ancien modèle
            self.lance(lancement.cmd_ecrire, "t", "--consigne", "go", "--modele", "opus")
        self.module.envoyer.assert_not_called()
        with self.assertRaises(SystemExit):
            self.lance(lancement.cmd_ecrire, "t")

    def test_ecrire_joint_les_fichiers_de_la_machine(self):
        self.module.joindre_fichier.side_effect = lambda nom, chemin: ("0123.csv", None) if chemin == "/x/a.csv" else (None, "illisible")
        self.vivante = True
        self.lance(lancement.cmd_ecrire, "t", "--joindre", "/x/a.csv")  # un fichier seul suffit
        self.module.envoyer.assert_called_once_with("t", " + ['0123.csv']")
        with self.assertRaises(SystemExit):
            self.lance(lancement.cmd_ecrire, "t", "--consigne", "lis", "--joindre", "/x/b.csv")
        self.module.envoyer.assert_called_once()

    def test_une_tache_qui_demarre_ne_se_reprend_pas(self):
        self.en_route = True  # la reprendre fermerait la session qui prépare son worktree
        with self.assertRaises(SystemExit):
            self.lance(lancement.cmd_reprendre, "t")
        lancement.launch_hidden.assert_not_called()
        self.vivante = True  # dans son worktree : le message y va, comme d'habitude
        self.assertEqual(self.lance(lancement.cmd_ecrire, "t", "--consigne", "go")[0], 0)

    def test_clore(self):
        for etat, code in (("close", 0), ("absente", 0), ("occupee", 1)):
            self.module.fermer.return_value = etat
            self.assertEqual(self.lance(lancement.cmd_clore, "t", "--attendre", "9")[0], code)
        self.module.fermer.assert_called_with("t", 9)


class Dossiers(unittest.TestCase):
    """`atboard tache`, dans un dossier à lui : ni tmux, ni Claude, ni dépôt."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp, self.ecran, self.morte, self.annonces, self.touches = tmp.name, "", "0", [], []
        self.lancees, self.nait, self.nom_rendu, self.nommees = [], True, "", []
        os.mkdir(f"{self.tmp}/wt")
        for nom in ("REGISTRE", "DEPARTS", "JOINTES", "BROUILLONS"):
            self.remplacer(reglages, nom, f"{self.tmp}/{nom.lower()}")
        for module, nom, valeur in (
            (reglages, "WT_ROOT", f"{self.tmp}/wt"), (reglages, "PROFILS", {"principal": f"{self.tmp}/principal", "second": f"{self.tmp}/second"}), (lancement, "launch_hidden", self.lancer),
            (lancement, "tmux", self.tmux), (annonces, "publish", lambda salon, texte: self.annonces.append(texte)), (commun, "dire", self.annonces.append),
            (niveaux, "signaler", lambda genre, texte, detache=False: self.annonces.append(texte)),
            (commun, "run", lambda *a, **k: "tache/prise"), (time, "sleep", lambda s: None), (nommer, "_demander", self.modele),
        ):  # fmt: skip
            self.remplacer(module, nom, valeur)

    def remplacer(self, module, nom, valeur):
        patch = mock.patch.object(module, nom, valeur)
        patch.start()
        self.addCleanup(patch.stop)

    def lancer(self, nom, dossier, commande, compte):
        self.lancees.append((nom, commande, compte))
        if self.nait:
            os.mkdir(f"{self.tmp}/wt/{nom}")

    def modele(self, consigne, compte):  # ce qui nomme les tâches : muet, sauf dans son test
        self.nommees.append((consigne, compte))
        return self.nom_rendu

    def tmux(self, *args, check=True):
        self.touches.append(args[0])
        return {"display-message": self.morte, "capture-pane": self.ecran}.get(args[0], "")

    def tache(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()):
            return lancement.cmd_tache(list(argv))


class Lancer(Dossiers):
    def test_les_notes_epinglees_et_la_facon_de_demander_y_sont_une_fois_sans_la_gonfler(self):
        longues = [(f"docs/n{k}.md", notes.lire(f"docs/n{k}.md", "", b"# Une note"), "Une ligne.\n" * 900) for k in range(epingles.NOTES)]
        with mock.patch.object(epingles, "transmis", lambda: epingles.composer(longues, "a" * 40)):
            self.tache("--", "Trie la liste")
            prompt = self.lancees[0][1][-1]
            suite = lancement.passer({"nom": "t", "chemin": f"{self.tmp}/wt/t", "branche": "tache/t"}, {})
        for texte, mot in ((prompt, "Trie la liste"), (f"{suite}\n\ncorrige", "corrige")):
            with self.subTest(mot=mot):
                self.assertEqual([texte.count(x) for x in ('demander "<question>"', "<notes>", "</notes>")], [1, 1, 1])
                self.assertLess(texte.index('demander "<question>"'), texte.index("<notes>"))  # ses règles d'abord, les notes dans leur bloc
                self.assertLess(len(texte.replace(lancement.commande(), "atboard")), 2000 + epingles.PLACE + 1500)
                self.assertEqual(transcription.humain(texte), mot)  # la conversation ne montre que les mots du propriétaire
        self.assertLess(len(lancement.accueil("t").replace(lancement.commande(), "atboard")), 2000)

    def test_le_fichier_joint_suit_la_consigne(self):
        with open(f"{self.tmp}/profil.json.gz", "wb") as f:
            f.write(b"\x1f\x8b" + b"x" * 2048)
        self.tache("--joindre", f"{self.tmp}/profil.json.gz", "--compte", "second", "--", "- Analyse ce profil : où part le temps ?")
        nom, commande, compte = self.lancees[0]
        self.assertEqual((nom, compte), ("analyse-ce-profil-ou-part-le-temps", "second"))
        self.assertRegex(commande[-1], rf"(?s)^Consigne :\n- Analyse ce profil : où part le temps \?\n\nFichiers joints .*\n- {reglages.JOINTES}/{nom}/\w+\.gz \(« profil\.json\.gz », 2 ko\)\n\n\(Tâche « ")
        self.assertTrue(commande[-1].endswith("\n\n" + lancement.accueil(nom)))  # les règles de l'outil viennent après ses mots
        self.assertEqual(registre.reg_read(nom)["consigne"], "- Analyse ce profil : où part le temps ?")  # sans la liste
        self.assertEqual(depart.pris(), set())
        self.assertTrue(self.annonces[0].startswith(f"▶ Tâche « {nom} » lancée ({reglages.NOMS_COMPTES['second']}) : "))

    def test_son_nom_est_donne_au_lancement_et_partout_le_meme(self):
        consigne, self.nom_rendu = "Ok très bien, est-ce qu'on peut corriger le tri de la liste ?", "Tri de la liste\n"
        with mock.patch.object(lancement, "lancer_tache", lambda name, *a: self.assertEqual(registre.reg_read(name)["titre"], "Tri de la liste") or f"{self.tmp}/wt/{name}"):
            self.tache(consigne, "--compte", "second")  # sa fiche est écrite avant son worktree : la carte naît avec son nom
        self.assertEqual(self.nommees, [(consigne, "second")])
        self.tache(consigne)
        nom, commande, _ = self.lancees[0]
        self.assertEqual((nom, registre.reg_read(nom)["titre"]), ("tri-de-la-liste", "Tri de la liste"))
        self.assertIn("Elle s'appelle « Tri de la liste », du début à la fin", commande[-1])
        self.tache(consigne, "--titre", "Le mien, tel quel")
        registre.reg_write("de-la-page", {"titre": "Une tâche d'avant, du même nom", "veille": "2026-01-05T08:00:00Z"})
        self.tache("--reserve", "--nom", "de-la-page", consigne)
        self.assertEqual(([x[0] for x in self.lancees[1:]], len(self.nommees)), (["le-mien-tel-quel", "de-la-page"], 2))  # aucun autre nom cherché
        self.assertNotIn("titre", registre.reg_read("de-la-page"))  # l'agent le donnera, une fois
        self.nait, self.morte = False, "1"
        with self.assertRaises(SystemExit):
            self.tache("--nom", "ratee", consigne)
        self.assertEqual(registre.reg_read("ratee"), {})

    def test_sans_choix_le_compte_par_defaut_de_l_installation(self):
        self.tache("corrige la page")
        with mock.patch.object(reglages, "COMPTE_DEFAUT", "second"):  # le premier des réglages, quel que soit son nom
            self.tache("corrige la page")
        self.assertEqual([(nom, compte) for nom, _, compte in self.lancees], [("corrige-la-page", "principal"), ("corrige-la-page-2", "second")])
        self.assertEqual([registre.reg_read(nom)["compte"] for nom, _, _ in self.lancees], ["principal", "second"])

    def test_sans_choix_le_modele_et_la_reflexion_par_defaut_du_compte(self):
        self.tache("corrige la page", "--compte", "second")
        self.tache("corrige la page", "--effort", "low")
        with mock.patch.dict(reglages.DEFAUTS_COMPTES, principal={"modele": "haiku", "effort": "max"}):  # réglé dans la page
            self.tache("corrige la page")
        dits = [commande[commande.index("--model") :][:4] for _, commande, _ in self.lancees]
        self.assertEqual(dits, [["--model", "opus", "--effort", "medium"], ["--model", "opus", "--effort", "low"], ["--model", "haiku", "--effort", "max"]])

    def test_son_brouillon_ne_part_qu_avec_elle(self):
        nom = conversations.joindre(conversations.BROUILLON, io.BytesIO(b"a;b"), 3, "a.csv")[0]
        for ident in ("b" * 16, "a" * 16):
            version = conversations.brouillons.enregistrer({"id": ident, "version": 0, "texte": "corrige la carte", "compte": "principal", "fichiers": [nom]})[0]["version"]
        gardes, argv = lambda: [b["id"][0] for b in conversations.brouillons.lister()], ("--brouillon", f"{'a' * 16}:{version}", "--joindre", f"{reglages.BROUILLONS}/{nom}", "corrige la carte")
        lancement.reserver("carte", "", f"{'a' * 16}:{version}")
        self.assertEqual(depart.brouillons_partis(), {f"{'a' * 16}:{version}"})
        self.nait, self.morte = False, "1"
        with self.assertRaises(SystemExit):
            self.tache("--reserve", "--nom", "carte", *argv)
        self.assertEqual((depart.brouillons_partis(), sorted(gardes())), (set(), ["a", "b"]))  # pas partie : il revient dans la liste
        self.nait, self.morte = True, "0"
        self.tache(*argv)
        self.assertEqual(gardes(), ["b"])
        self.assertTrue(os.path.exists(f"{reglages.BROUILLONS}/{nom}"))  # l'autre brouillon tient encore ce fichier

    def test_une_retouche_faite_sur_un_autre_appareil_survit_au_lancement(self):
        fiche = {"id": "a" * 16, "version": 0, "texte": "Premier jet, corrige la carte", "compte": "principal"}
        version = conversations.brouillons.enregistrer(fiche)[0]["version"]
        conversations.brouillons.enregistrer({**fiche, "version": version, "texte": "La suite, écrite sur le Mac"})
        self.tache("--brouillon", f"{'a' * 16}:{version}", "Premier jet, corrige la carte")  # lancé de l'iPhone, resté sur la première version
        self.assertEqual([b["texte"] for b in conversations.brouillons.lister()], ["La suite, écrite sur le Mac"])

    def test_un_brouillon_reenregistre_apres_son_envoi_part_quand_meme(self):
        fiche = {"id": "a" * 16, "version": 0, "texte": "corrige la carte", "compte": "principal"}
        version = conversations.brouillons.enregistrer(fiche)[0]["version"]
        nom = lancement.reserver("carte", "envoi-1", f"{'a' * 16}:{version}")
        conversations.brouillons.enregistrer({**fiche, "version": version, "cle": "envoi-1", "titre": "Carte"})  # la réponse du lancement s'était perdue
        self.tache("--reserve", "--nom", nom, "--brouillon", f"{'a' * 16}:{version}", "corrige la carte")
        self.assertEqual(conversations.brouillons.lister(), [])

    def test_un_nom_pris_ou_retenu_n_est_jamais_donne_deux_fois(self):
        self.assertEqual([lancement.reserver("carte") for _ in range(3)], ["carte", "carte-2", "carte-3"])
        self.assertEqual(lancement.reserver("prise"), "prise-2")  # la branche existe déjà
        self.tache("--nom", "carte", "corrige la carte")
        self.tache("--reserve", "--nom", "carte-2", "--livraison", "corrige la carte")  # celui que la page a retenu
        self.assertEqual([(x[0], registre.reg_read(x[0]).get("livraison")) for x in self.lancees], [("carte-4", None), ("carte-2", True)])

    def test_un_depart_manque_dit_pourquoi_et_ne_laisse_rien(self):
        with open(f"{self.tmp}/a.csv", "w", encoding="utf-8") as f:
            f.write("a;b")
        self.nait, self.morte, self.ecran = False, "1", "\nInvalid API key · Please run /login\n\nPane is dead (status 1, Mon Jan  5)\n"
        with self.assertRaises(SystemExit):
            self.tache("--nom", "carte", "--joindre", f"{self.tmp}/a.csv", "corrige la carte")
        self.assertEqual({k: v for k, v in depart.constater("carte").items() if k != "t"},
                         {"etat": "echec", "erreur": "la session s'est arrêtée (Invalid API key · Please run /login)", "worktree": False})  # fmt: skip
        self.assertEqual(os.listdir(reglages.JOINTES), [])
        self.assertIn("kill-session", self.touches)
        self.assertIn("✗ Tâche « carte » non lancée", self.annonces[0])
        self.nait, self.morte = True, "0"
        self.tache("--nom", "carte", "corrige la carte")  # le même nom resert
        self.assertEqual(self.lancees[-1][0], "carte")

    def test_un_fichier_refuse_ne_lance_rien(self):
        with self.assertRaises(SystemExit):
            self.tache("--joindre", f"{self.tmp}/absent.csv", "corrige la carte")
        self.assertEqual(self.lancees, [])
        self.assertNotIn("kill-session", self.touches)  # aucune session n'est à lui
        self.assertIn("« absent.csv » pas joint", depart.constater("corrige-la-carte")["erreur"])


class Depart(Dossiers):
    """Ce que la page montre entre l'envoi et le premier message."""

    def etape(self, nom="t"):
        vu = depart.constater(nom)
        return vu and (vu["etat"], vu.get("etape") or vu.get("erreur"))

    def test_ses_etapes(self):
        joignable = mock.patch.object(depart.conversations, "joignable", lambda nom: self.la)
        joignable.start()
        self.addCleanup(joignable.stop)
        self.la = True
        self.assertIsNone(self.etape())  # une tâche née ailleurs
        dossier = f"{self.tmp}/principal/projects/{self.tmp.replace('/', '-').replace('_', '-')}-wt-t"
        os.makedirs(dossier)
        with open(f"{dossier}/ancien.jsonl", "w", encoding="utf-8") as f:
            f.write("{}\n")
        os.utime(f.name, (time.time() - 900,) * 2)  # la conversation d'une tâche retirée, du même nom
        depart.ouvrir("t", "cle-1")
        self.assertEqual((self.etape(), depart.en_route("t")), (("demarre", "worktree"), True))
        os.mkdir(f"{self.tmp}/wt/t")
        depart.noter("t", "lancee")
        self.assertEqual(self.etape(), ("demarre", "dependances"))
        registre.reg_write("t", {"cree": commun.now_iso()})
        self.assertEqual(self.etape(), ("demarre", "session"))
        self.la = False
        self.assertEqual((self.etape(), depart.en_route("t")), (("echec", "la session s'est fermée avant de répondre"), False))
        with open(f"{dossier}/neuf.jsonl", "w", encoding="utf-8") as f:
            f.write('{"type": "mode", "mode": "normal"}\n')
        os.utime(f.name, (time.time() + 1,) * 2)
        self.assertEqual(self.etape()[0], "echec")  # un journal sans message ne prouve rien : fermée, la consigne n'est pas arrivée
        self.la = True
        self.assertEqual(self.etape(), ("demarre", "session"))
        with open(f.name, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "user", "uuid": "u1", "timestamp": commun.now_iso(), "origin": {"kind": "human"}, "message": {"content": "corrige"}}) + "\n")
        os.utime(f.name, (time.time() + 2,) * 2)
        self.assertIsNone(self.etape())  # elle parle : la conversation fait foi
        self.la = False
        os.unlink(f.name)
        self.assertIsNone(self.etape())  # et pour de bon

    def test_une_consigne_renvoyee_peut_manquer_encore(self):
        joignable = mock.patch.object(depart.conversations, "joignable", lambda nom: self.la)
        joignable.start()
        self.addCleanup(joignable.stop)
        os.mkdir(f"{self.tmp}/wt/t")
        depart.ouvrir("t", "cle-1")
        depart.noter("t", "echec", erreur="fermée", t=time.time() - 90000)
        depart.menage()
        self.assertEqual(self.etape(), ("echec", "fermée"))  # une journée après, sa consigne peut encore être renvoyée
        os.makedirs(dossier := f"{self.tmp}/principal/projects/{self.tmp.replace('/', '-').replace('_', '-')}-wt-t")
        with open(f"{dossier}/x.jsonl", "w", encoding="utf-8") as f:
            f.write('{"type": "mode"}\n')  # un journal, aucun message : « --continue » n'aurait rien à continuer
        self.la, self.nait, tache = True, False, {"nom": "t", "chemin": f"{self.tmp}/wt/t", "branche": "tache/t"}
        with mock.patch.object(trouver, "find_task", lambda nom: tache), mock.patch.object(systeme, "session_alive", lambda chemin: False), \
                mock.patch.object(github, "prs", dict), contextlib.redirect_stdout(io.StringIO()):  # fmt: skip
            lancement.cmd_reprendre(["t", "--consigne=corrige"])
        self.assertNotIn("--continue", self.lancees[-1][1])
        self.assertEqual(self.etape(), ("demarre", "session"))
        self.la = False
        self.assertEqual(self.etape(), ("echec", "la session s'est fermée avant de répondre"))

    def test_un_lancement_coupe_ne_demarre_pas_pour_toujours(self):
        depart.ouvrir("t")
        depart.noter("t", "demarre", t=time.time() - 200)
        self.assertEqual(self.etape(), ("echec", "lancement interrompu"))
        depart.noter("t", "demarre", t=time.time() - 90000)
        depart.menage()
        self.assertIsNone(self.etape())

    def test_le_meme_envoi_refait_retrouve_sa_tache(self):
        nom = lancement.reserver("carte", "cle-1")
        self.assertEqual((depart.deja("cle-1"), depart.deja("cle-2"), depart.deja("")), (nom, None, None))
        depart.noter(nom, "echec", erreur="x")
        self.assertIsNone(depart.deja("cle-1"))  # manqué : il a le droit de repartir
        coupe = lancement.reserver("route", "cle-3")
        depart.noter(coupe, "demarre", t=time.time() - 200)  # `atboard tache` interrompu : personne n'a écrit d'échec
        self.assertIsNone(depart.deja("cle-3"))
        os.mkdir(f"{self.tmp}/wt/{coupe}")  # son worktree est là : c'est elle qu'on reprend, pas une seconde
        self.assertEqual(depart.deja("cle-3"), coupe)


class Consignes(unittest.TestCase):
    def test_douze_mille_caracteres_arrivent_entiers(self):
        """Le vrai script de lancement, lu par un vrai `sh` ; tmux, qui refuse au-delà de 12 Ko, n'en voit que l'adresse."""
        consigne = ("« Été » à l'heure\n\n  \"$HOME\" `id` ${x} \\n %s 日本 🙂 !! #\n" * 400)[:12000] + "\n\n"
        with tempfile.TemporaryDirectory() as tmp:
            with open(f"{tmp}/claude", "w", encoding="utf-8") as f:
                f.write(f"#!/bin/sh\nprintf '%s\\0' \"$@\" > {tmp}/recu\n")
            os.chmod(f.name, 0o755)
            with mock.patch.object(reglages, "SOCK_DIR", tmp), mock.patch.object(commun, "run") as run:
                lancement.launch_hidden("t", "/", [f"{tmp}/claude", "-w", "t", consigne], "second")
            commande = run.call_args[0][0][-1]
            self.assertLess(len(commande), 200)
            self.assertEqual(os.stat(f"{tmp}/t.lancement").st_mode & 0o777, 0o600)
            subprocess.run(["sh", "-c", commande], check=True, env={"PATH": os.environ["PATH"], "LC_ALL": "C"})
            with open(f"{tmp}/recu", encoding="utf-8", newline="") as f:
                self.assertEqual(f.read().split("\0"), ["-w", "t", consigne, ""])
            self.assertFalse(os.path.exists(f"{tmp}/t.lancement"))  # il ne reste pas à côté des sockets


class Menage(unittest.TestCase):
    """Un vrai dépôt jetable : ce que GitHub n'a pas ne disparaît jamais avec le worktree d'une PR fusionnée."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        env = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
               "GIT_CONFIG_GLOBAL": "/dev/null"}  # fmt: skip
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        self.wt = f"{self.tmp}/wt"
        self.git("init", "-q", "--bare", f"{self.tmp}/origin", cwd=self.tmp)
        self.git("init", "-q", "-b", "main", self.wt, cwd=self.tmp)
        self.git("remote", "add", "origin", f"{self.tmp}/origin")
        self.commit("base")
        self.git("push", "-q", "origin", "main")
        self.git("checkout", "-q", "-b", "tache/t")
        self.commit("poussé")
        self.git("push", "-q", "origin", "HEAD:refs/pull/7/head")  # la branche, elle, est supprimée à la fusion
        # L'état de l'outil dans ce dossier aussi : le ménage n'a rien à lire, ni à effacer, sur la machine qui lance les tests.
        etats = [(reglages, nom, f"{self.tmp}/etat/{nom.lower()}") for nom in ("REGISTRE", "DEPARTS", "JOINTES", "BROUILLONS", "CAPTURES")]
        for module, nom, valeur in (*etats, (github, "prs", lambda: {"tache/t": {"number": 7, "state": "MERGED"}})):
            patch = mock.patch.object(module, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)

    def git(self, *args, cwd=None):
        return commun.run(["git", *args], cwd=cwd or self.wt, quiet=True)

    def commit(self, message):
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def menage(self, argv=("--oui",)):
        retires, sortie = [], io.StringIO()
        with mock.patch.object(depot, "worktrees", lambda: [{"chemin": self.wt, "branche": "tache/t", "nom": "t"}]), \
                mock.patch.object(systeme, "processes", lambda: ([], False)), mock.patch.object(worktrees, "remove_worktree", lambda path, **_: retires.append(path)), \
                mock.patch.object(reglages, "MAIN", self.wt), contextlib.redirect_stdout(sortie):  # fmt: skip
            menage.cmd_menage(list(argv))
        return retires, sortie.getvalue()

    def test_tout_est_sur_github(self):
        self.assertEqual(worktrees.commits_only_here(self.wt), 0)
        self.assertEqual(self.menage()[0], [self.wt])

    def test_les_modules_du_projet_font_leur_menage_avec_lui(self):
        with mock.patch.object(modules, "appeler") as appele:
            retires, dit = self.menage(argv=())
            self.assertEqual((retires, dit), ([], "À retirer (à blanc ; --oui pour le faire) : t — PR fusionnée\n"))
            appele.assert_not_called()  # à blanc, rien ne s'efface : ni ici, ni chez eux
            self.menage()
        appele.assert_called_once_with("menage")

    def test_un_commit_jamais_pousse_garde_le_worktree(self):
        self.commit("local")
        self.assertEqual(worktrees.commits_only_here(self.wt), 1)
        retires, dit = self.menage()
        self.assertEqual(retires, [])
        self.assertIn("1 commit(s) jamais poussé(s)", dit)
        self.assertEqual(worktrees.unpushed_work(self.wt), ["1 commit(s) non poussé(s)"])  # même règle à la fermeture de la session

    def test_sans_reponse_de_github_on_garde(self):
        self.git("remote", "set-url", "origin", f"{self.tmp}/absent")
        self.assertEqual(self.menage()[0], [])


class Accueil(unittest.TestCase):
    """Ce que l'outil ajoute aux mots du propriétaire : ses règles à lui, rien du dépôt qu'il sert. La conversation retire ces
    textes pour ne montrer que ses mots (conversations/transcription.py) : leur début ne change pas sans elle."""

    def setUp(self):
        for nom, valeur in (("INSTALLE", True), ("ATBOARD", "/quelque/part/bin/atboard")):
            patch = mock.patch.object(reglages, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)

    def test_une_tache_neuve(self):
        texte = lancement.accueil("ma-tache")
        self.assertRegex(texte, r"^\(Tâche « ma-tache », lancée par `atboard tache`\. [^\n]*\)$")  # un paragraphe, entre parenthèses
        for attendu in ("sur la branche tache/ma-tache du projet, jamais sur main", "sans commit ni PR", "un commit sur ta branche, poussé (git push -u origin HEAD), sans PR",
                        "(atboard rejoindre <numéro>)", "la suite entière passe une fois", "gh pr create --draft", "(atboard pr-attendre)", "Le propriétaire fusionne, jamais toi.",
                        "Les règles que le projet se donne passent avant celles-ci.", 'atboard decrire "<titre précis, qui ne changera plus>" "<une phrase>"'):  # fmt: skip
            self.assertIn(attendu, texte)
        nommee = lancement.accueil("ma-tache", titre="Tri de la liste (enfin)")
        self.assertRegex(nommee, r"^\(Tâche « ma-tache », lancée par `atboard tache`\. [^\n]*\)$")
        self.assertIn("Elle s'appelle « Tri de la liste (enfin) », du début à la fin : si elle a sa PR, donne-lui ce nom", nommee)
        self.assertIn('atboard decrire "<une phrase>".)', nommee)
        self.assertEqual(transcription.ATBOARD_APRES.sub("", "ma consigne\n\n" + nommee), "ma consigne")
        self.assertIn("PR #7, nommée « Tri »), dans son worktree", lancement.contexte("t", "tache/t", {"number": 7}, "/w/t", "Tri"))

    def test_une_tache_reprise(self):
        avec, sans = (lancement.contexte("ma-tache", "tache/ma-tache", pr, "/w/ma-tache") for pr in ({"number": 7}, None))
        self.assertTrue(avec.startswith("Tu reprends la tâche « ma-tache » (branche tache/ma-tache, PR #7), dans son worktree /w/ma-tache. "))
        self.assertIn("gh pr view 7 --comments, puis atboard pr-attendre 7.", avec)
        self.assertTrue(sans.startswith("Tu reprends la tâche « ma-tache » (branche tache/ma-tache), dans son worktree /w/ma-tache. "))
        self.assertIn("git log origin/main..HEAD et git status.", sans)
        self.assertIn("sans PR ; le propriétaire le pose sur main depuis la page", sans)  # elle peut encore finir sans PR
        rejointe = lancement.contexte("ma-tache", "tache/ma-tache", None, "/w/ma-tache", rejointe={"numero": 12, "branche": "tache/liste"})
        self.assertIn("(branche tache/ma-tache, PR #12)", rejointe)
        self.assertIn("gh pr view 12 --comments", rejointe)
        self.assertIn("pousse par git push origin HEAD:tache/liste, jamais sur main", rejointe)
        for texte in (avec, sans):
            self.assertNotIn("\n", texte)  # un seul paragraphe : la consigne commence après la première ligne vide
            self.assertIn("le propriétaire fusionne", texte)

    def test_toujours_une_pr_aucun_commit_sans_elle_n_est_propose(self):
        avant = lancement.accueil("t"), lancement.contexte("t", "tache/t", None, "/w/t")
        with mock.patch.object(reglages, "TOUJOURS_PR", True):
            textes = lancement.accueil("t"), lancement.contexte("t", "tache/t", None, "/w/t")
        for eteint, texte in zip(avant, textes, strict=True):
            self.assertIn("Du code, même un petit changement : toujours une PR", texte)
            self.assertIn("Une question, une analyse : réponds ici, sans commit ni PR.", texte)
            for mot in ("sans PR", "pose sur main", "petit changement sûr"):
                self.assertNotIn(mot, texte)
                self.assertIn(mot, eteint)
            for mot in ("pr-attendre)", "rejoindre <numéro>)", "--draft"):
                self.assertIn(mot, texte)
        self.assertEqual(transcription.ATBOARD_APRES.sub("", "ma consigne\n\n" + textes[0]), "ma consigne")

    def test_rien_n_est_suppose_du_depot(self):
        for texte in (lancement.accueil("t"), lancement.contexte("t", "tache/t", {"number": 7}, "/w/t"), lancement.contexte("t", "tache/t", None, "/w/t")):
            for mot in ("CLAUDE.md", "AGENTS.md", "§", "npm", "aperçu", "relecture"):
                self.assertNotIn(mot, texte)
            self.assertIn("les règles que le projet se donne passent avant celles-ci", texte.lower())

    def test_la_commande_porte_le_nom_que_lui_donne_l_installation(self):
        """Une seconde installation (`atboard-<préfixe>`), ou un projet qui a donné son nom à la commande : c'est ce nom que
        l'outil dit, et la conversation reconnaît toujours ce qu'il a écrit autour des mots du propriétaire."""
        with mock.patch.object(reglages, "NOM", "mon-outil"), mock.patch.object(reglages, "INSTALLE", True):
            texte = lancement.accueil("ma-tache")
            self.assertRegex(texte, r"^\(Tâche « ma-tache », lancée par `mon-outil tache`\. [^\n]*\)$")
            self.assertIn("(mon-outil pr-attendre)", texte)
            self.assertIn('mon-outil decrire "<titre précis, ', texte)
            self.assertNotIn("atboard", texte)
            self.assertEqual(transcription.ATBOARD_APRES.sub("", "ma consigne\n\n" + texte), "ma consigne")
            self.assertIn("puis mon-outil pr-attendre 7.", lancement.contexte("t", "tache/t", {"number": 7}, "/w/t"))
            # ce que l'outil écrit lui-même (une aide, un usage) ; jamais un chemin, un fichier, une unité ni un module
            self.assertEqual(commun.nommer("atboard taches — `atboard deps` (/etc/atboard/x.toml, atboard-suivi-pr.service, atboard.socle, bin/atboard)"),
                             "mon-outil taches — `mon-outil deps` (/etc/atboard/x.toml, atboard-suivi-pr.service, atboard.socle, bin/atboard)")
            aide = commandes.aide()
            self.assertNotRegex(aide, r"(?m)^  atboard ")
            colonne = lambda texte, debut, dit: next(x for x in texte.split("\n") if x.startswith(debut)).index(dit)  # noqa: E731
            aide_nue = commandes.__doc__
            for usage, dit in (("taches [--json]", "état de chaque tâche"), ("interrompre <nom>", "arrête l'agent"), ("jetons", "ce que chaque compte")):
                self.assertEqual(colonne(aide, f"  mon-outil {usage}", dit), colonne(aide_nue, f"  atboard {usage}", dit), usage)  # les colonnes sont gardées
            with self.assertRaises(SystemExit), mock.patch.object(commun, "dire") as dit:
                commun.die("rien à faire")
            dit.assert_called_once_with("mon-outil : rien à faire")
        self.assertEqual(commun.nommer("atboard taches"), "atboard taches")
        self.assertIn("  atboard taches [--json]", commandes.aide())

    def test_a_l_essai_la_commande_est_celle_de_ce_dossier(self):
        with mock.patch.object(reglages, "INSTALLE", False):  # la version installée, plus ancienne peut-être, ne connaît pas ce qu'on essaie
            self.assertEqual(lancement.commande(), reglages.COMMANDE)
            self.assertIn(f"{reglages.COMMANDE} decrire ", lancement.accueil("t"))
            self.assertIn(f"{reglages.COMMANDE} pr-attendre 7.", lancement.contexte("t", "tache/t", {"number": 7}, "/w/t"))


if __name__ == "__main__":
    unittest.main()
