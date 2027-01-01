"""Ce que la page règle : les comptes, les projets, la version de l'outil. Aucun vrai compte, aucun appel à GitHub, rien d'installé."""

import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest import mock

from atboard.outil import miseajour, nouveaute, projets
from atboard.socle import commun, comptes, connecteurs, declaration, depot, reglages, systeme, voisins
from atboard.versions import apercus, connexions, donnees, gardees, lancer, page, parametres, publication, quotas
from installation import crochets, retirer
from tests import NODE, OUTIL, lire, test_page
from tests.test_installation import Banc, contenu, ecrit, git


class Lire(unittest.TestCase):
    """socle/connecteurs.py : des réglages aux comptes."""

    def lire(self, ecrits, codex=None, **poses):
        return connecteurs.lire(ecrits, codex, poses, "/h")

    def test_quatre_connecteurs_et_plusieurs_comptes_chacun(self):
        c = self.lire({"un": {"nom": "Compte perso 1"}, "deux": {"nom": "Compte perso 2"}, "gpt": {"connecteur": "chatgpt"}, "mis": {"connecteur": "mistral"}, "gem": {"connecteur": "gemini"}, "autre": {"connecteur": "gemini"}}, {})
        self.assertEqual([(i, x.connecteur, x.dossier) for i, x in c.items()], [
            ("un", "claude", "/h/.claude"), ("deux", "claude", "/h/.claude-deux"), ("gpt", "chatgpt", "/h/.codex"), ("mis", "mistral", "/h/.vibe"), ("gem", "gemini", "/h/.gemini"), ("autre", "gemini", "/h/.gemini-autre")])  # fmt: skip
        self.assertEqual([x.sigle for x in c.values()], ["Cp1", "Cp2", "Gp2", "Mis", "Gem", "Aut"])  # « GPT » est au compte de `[codex]`
        self.assertEqual((c["un"].modeles, c["gpt"].modeles, c["un"].defaut, c["gem"].defaut), (("opus", "sonnet", "haiku"), (), {"modele": "opus", "effort": "high"}, {"modele": "", "effort": ""}))

    def test_le_defaut_de_la_page_passe_devant_celui_du_fichier_si_le_compte_l_accepte(self):
        ecrits = {"un": {"modeles": ["opus", "haiku"], "defaut": {"modele": "haiku", "effort": "low"}}, "gem": {"connecteur": "gemini", "modeles": ["a", "b"], "defaut": {"modele": "a"}}}
        for un, gem, voulu in (({}, {}, (("haiku", "low"), ("a", ""))), ({"modele": "opus"}, {"modele": "b", "effort": "max"}, (("opus", "low"), ("b", "max"))), ({"effort": "max"}, {"modele": ""}, (("haiku", "max"), ("", ""))),
                               ({"modele": "fable", "effort": "enorme"}, {"modele": "c", "effort": 3}, (("haiku", "low"), ("a", ""))), ({"modele": "", "effort": ""}, "x", (("haiku", "low"), ("a", "")))):  # fmt: skip
            c = self.lire(ecrits, retouches={"/h/.claude": {"defaut": un}, "/h/.gemini": {"defaut": gem}})
            self.assertEqual(tuple(tuple(c[i].defaut.values()) for i in ("un", "gem")), voulu)
        c = self.lire({"un": {"defaut": {"modele": "claude-opus-5-5", "effort": "enorme"}}, "deux": {"defaut": {"modele": "inconnu"}}})  # un nom complet : à Claude Code de dire
        self.assertEqual([tuple(x.defaut.values()) for x in c.values()], [("claude-opus-5-5", "high"), ("opus", "high")])

    def test_un_sigle_a_trois_caracteres_au_plus_et_n_est_qu_a_un_compte(self):
        self.assertEqual([connecteurs.sigle_valide(s) for s in ("Cp1", "é", "", "Cp12", "M 1", "<b>", None)], [True, True, False, False, False, False, False])
        c = self.lire({"a": {"nom": "Travail"}, "b": {"nom": "Travaux"}, "d": {"nom": "x", "sigle": "Tra"}})
        self.assertEqual([x.sigle for x in c.values()], ["Tr2", "Tr3", "Tra"])  # celui qui est choisi passe devant les déduits

    def test_ce_que_la_page_ajoute_passe_apres_le_fichier(self):
        poses = {"comptes": {"un": {"connecteur": "chatgpt"}, "copie": {"connecteur": "claude", "dossier": "/h/.claude"}, "codex": {"connecteur": "chatgpt"}, "faux": {"connecteur": "autre"},
                             "neuf": {"connecteur": "claude", "nom": "Neuf", "sigle": "N1", "dossier": "/h/.claude-neuf"}},
                 "retouches": {"/h/.claude": {"nom": "Renommé", "sigle": "R"}}}  # fmt: skip
        c = self.lire({"un": {"nom": "Premier"}}, **poses)
        self.assertEqual([(i, x.nom, x.sigle, x.source) for i, x in c.items()], [("un", "Renommé", "R", "fichier"), ("neuf", "Neuf", "N1", "page")])

    def test_des_reglages_abimes_ne_cassent_rien(self):
        for poses in ({"comptes": [], "retouches": 3}, {"comptes": {"a": 1, 2: {}}, "retouches": {"/h/.claude": "x"}}):
            self.assertEqual([*self.lire({}, None, **poses)], [])

    def test_le_dossier_que_personne_n_a_dit_tient_au_rang_du_compte(self):
        """Un dossier écrit pour le premier ne déplace pas le second : il travaillerait avec un autre abonnement, sans ses conversations."""
        c = self.lire({"un": {"dossier": "/srv/claude-pro"}, "deux": {}, "g1": {"connecteur": "gemini", "dossier": "/srv/gem"}, "g2": {"connecteur": "gemini"}})
        self.assertEqual([x.dossier for x in c.values()], ["/srv/claude-pro", "/h/.claude-deux", "/srv/gem", "/h/.gemini-g2"])

    def test_une_installation_n_a_que_les_comptes_qu_elle_ecrit_dans_leur_ordre(self):
        c = self.lire({"principal": {"connecteur": "mistral"}, "claude": {"connecteur": "gemini"}, "un": {}}, comptes={"claude2": {"connecteur": "chatgpt"}})
        self.assertEqual([(i, x.connecteur) for i, x in c.items()], [("principal", "mistral"), ("claude", "gemini"), ("un", "claude"), ("claude2", "chatgpt")])


class Comptes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = self.tmp.name
        for objet, nom, valeur in ((reglages, "COMPTES_POSES", f"{t}/comptes.json"), (reglages, "DOMICILE", f"{t}/maison"), (quotas, "redemander", lambda: None), (gardees, "expire_payload", lambda: None),
                                   (systeme, "processes", lambda: ([], False))):  # fmt: skip
            p = mock.patch.object(objet, nom, valeur)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.remettre)
        for ident, dossier in (("principal", ".claude"), ("second", ".claude-second")):  # dans cette maison-là
            p = mock.patch.dict(reglages._section("comptes")[ident], dossier=f"{t}/maison/{dossier}")
            p.start()
            self.addCleanup(p.stop)
        reglages.poser_comptes({})

    def remettre(self):
        os.path.exists(f"{self.tmp.name}/comptes.json") and os.unlink(f"{self.tmp.name}/comptes.json")
        reglages._POSES = 0
        reglages.poser_comptes({})

    def test_ajouter_renommer_retirer(self):
        a = parametres.regler_compte({"connecteur": "claude", "nom": " Compte  perso 2 ", "sigle": "Cp2", "dossier": "/etc"})
        self.assertEqual((a, comptes.nom(a), reglages.SIGLES[a], reglages.PROFILS[a]), ("cp2", "Compte perso 2", "Cp2", f"{self.tmp.name}/maison/.claude-cp2"))  # le dossier : jamais celui que dit la page
        self.assertEqual(os.stat(reglages.PROFILS[a]).st_mode & 0o777, 0o700)
        b = parametres.regler_compte({"connecteur": "mistral", "nom": "Mistral", "sigle": "M"})
        self.assertEqual((comptes.connecteur(b), comptes.dossier(b), b in reglages.RELECTEURS, reglages.RC_CAPACITY[a]), ("mistral", f"{self.tmp.name}/maison/.vibe", True, 0))
        self.assertEqual(parametres.regler_compte({"id": "principal", "nom": "Moi", "sigle": "Cp1"}), "principal")  # réglé par le fichier : son nom change quand même
        self.assertEqual((comptes.nom("principal"), reglages.SIGLES["principal"]), ("Moi", "Cp1"))
        self.assertNotIn("token", lire(reglages.COMPTES_POSES))
        parametres.retirer_compte(a)
        self.assertNotIn(a, comptes.tous())
        self.assertTrue(os.path.isdir(f"{self.tmp.name}/maison/.claude-cp2"))  # son dossier reste, connecté
        # Le même sigle, une autre fois : un autre nom, car les conversations et les fiches du compte parti sont rangées sous le sien.
        self.assertEqual(parametres.regler_compte({"connecteur": "gemini", "nom": "Encore", "sigle": "cp2"}), "cp22")
        os.makedirs(f"{self.tmp.name}/agents/g9")  # un compte ôté du fichier de réglages, lui
        with mock.patch.object(reglages, "AGENTS", f"{self.tmp.name}/agents"):
            self.assertEqual(parametres.regler_compte({"connecteur": "gemini", "nom": "Autre", "sigle": "G9"}), "g92")

    def test_le_modele_et_la_reflexion_par_defaut(self):
        def garde(ident="principal"):
            return commun.lire_json(reglages.COMPTES_POSES)["retouches"][comptes.dossier(ident)].get("defaut")

        moi = {"id": "principal", "nom": "Moi", "sigle": "Moi"}
        parametres.regler_compte({**moi, "modele": "opus", "effort": "xhigh"})  # ce que dit déjà le fichier : il continue d'en décider
        self.assertEqual((garde(), comptes.defaut("principal")), (None, {"modele": "opus", "effort": "xhigh"}))
        parametres.regler_compte({**moi, "modele": "fable", "effort": "xhigh"})
        self.assertEqual((garde(), comptes.defaut("principal"), comptes.defaut("second")), ({"modele": "fable"}, {"modele": "fable", "effort": "xhigh"}, {"modele": "opus", "effort": "medium"}))
        parametres.regler_compte({**moi, "modele": "fable", "effort": "low"})
        parametres.regler_compte({**moi, "nom": "Encore"})  # renommé par une page d'avant, qui n'en dit rien
        self.assertEqual((comptes.nom("principal"), garde()), ("Encore", {"modele": "fable", "effort": "low"}))
        self.assertEqual((declaration.pour_la_page()["comptes"]["principal"]["defaut"], connexions.identite("principal")["defaut"]), (garde(), garde()))
        for faux, dit in (({"modele": "gpt-6-sol"}, "Encore n'a pas ce modèle"), ({"effort": "enorme"}, "réflexion inconnue"), ({"modele": None}, "n'a pas ce modèle")):
            with self.assertRaisesRegex(ValueError, dit):
                parametres.regler_compte({**moi, **faux})
        self.assertEqual((comptes.nom("principal"), garde()), ("Encore", {"modele": "fable", "effort": "low"}))  # refusé : rien n'a changé
        gem = parametres.regler_compte({"connecteur": "gemini", "nom": "Gemini", "sigle": "Gem"})
        parametres.regler_compte({"id": gem, "nom": "Gemini", "sigle": "Gem", "effort": "high"})
        self.assertEqual(comptes.defaut(gem), {"modele": "", "effort": "high"})
        parametres.regler_compte({"id": gem, "nom": "Gemini", "sigle": "Gem", "effort": ""})  # hors de Claude, le programme sait choisir seul
        self.assertEqual(comptes.defaut(gem), {"modele": "", "effort": ""})

    def test_un_modele_que_codex_n_annonce_plus_ne_se_demande_plus(self):
        gpt = parametres.regler_compte({"connecteur": "chatgpt", "nom": "Deux", "sigle": "G2"})
        annonce = f"{comptes.dossier(gpt)}/models_cache.json"
        ecrit(annonce, json.dumps({"models": [{"slug": "gpt-a", "visibility": "list"}]}))
        parametres.regler_compte({"id": gpt, "nom": "Deux", "sigle": "G2", "modele": "gpt-a", "effort": "low"})
        self.assertEqual(comptes.defaut(gpt), {"modele": "gpt-a", "effort": "low"})
        ecrit(annonce, json.dumps({"models": [{"slug": "gpt-b", "visibility": "list"}]}))
        os.utime(annonce, (1, 1))  # une autre date : deux écritures de suite peuvent porter la même
        self.assertEqual(comptes.defaut(gpt), {"modele": "", "effort": "low"})

    def test_deux_projets_qui_reglent_leurs_comptes_en_meme_temps_n_en_perdent_aucun(self):
        """Le service de chaque projet est un processus : c'est le fichier qui se verrouille, et ce qu'il dit se relit une fois à soi."""
        faits, fil = [], threading.Thread(target=lambda: faits.append(parametres.regler_compte({"connecteur": "gemini", "nom": "Ici", "sigle": "Ici"})))
        with commun.verrou(self.tmp.name, ".comptes"):  # l'autre projet, en plein ajout
            fil.start()
            fil.join(0.3)
            self.assertEqual(faits, [])
            commun.ecrire_json(reglages.COMPTES_POSES, {"comptes": {"la": {"connecteur": "mistral", "nom": "Là", "sigle": "La", "dossier": "/x"}}})
        fil.join(10)
        self.assertEqual((faits, sorted(commun.lire_json(reglages.COMPTES_POSES)["comptes"])), (["ici"], ["ici", "la"]))

    def test_ce_qui_se_refuse(self):
        for data, dit in (({"connecteur": "claude", "nom": "", "sigle": "A"}, "un nom"), ({"connecteur": "claude", "nom": "A", "sigle": "Abcd"}, "trois lettres"), ({"connecteur": "x", "nom": "A", "sigle": "A"}, "connecteur"),
                          ({"connecteur": "claude", "nom": "A", "sigle": reglages.SIGLES["second"].upper()}, "déjà le sigle de Second"), ({"id": "personne", "nom": "A", "sigle": "A"}, "compte inconnu")):  # fmt: skip
            with self.assertRaisesRegex(ValueError, dit):
                parametres.regler_compte(data)
        with self.assertRaisesRegex(ValueError, "fichier de l'installation"):
            parametres.retirer_compte("second")
        a = parametres.regler_compte({"connecteur": "chatgpt", "nom": "Deux", "sigle": "G2"})
        with mock.patch.object(systeme, "processes", lambda: ([("/x", a, [])], False)), self.assertRaisesRegex(ValueError, "un agent travaille"):
            parametres.retirer_compte(a)

    def test_chaque_connecteur_a_sa_facon_de_se_connecter(self):
        ids = {c: parametres.regler_compte({"connecteur": c, "nom": c, "sigle": f"{c[0]}9"}) for c in ("chatgpt", "mistral", "gemini")}
        self.assertEqual([connexions.arguments(ids[c]) for c in ("chatgpt", "gemini")], [["login", "--device-auth"], ["login", "--no-browser"]])
        self.assertEqual(connexions.programme(ids["chatgpt"])[1]["CODEX_HOME"], comptes.dossier(ids["chatgpt"]))
        self.assertNotIn("VIBE_HOME", connexions.programme(ids["mistral"])[1])  # le premier : le dossier que Vibe prend de lui-même
        second = parametres.regler_compte({"connecteur": "mistral", "nom": "Encore", "sigle": "m8"})
        self.assertEqual(connexions.etat(second), {"connecte": False, "commande": f"VIBE_HOME={comptes.dossier(second)} vibe --setup"})
        ecrit(f"{comptes.dossier(second)}/.env", "x", 0o000)  # sa clé : vue, jamais lue
        self.assertTrue(connexions.etat(second, frais=True)["connecte"])
        with self.assertRaisesRegex(ValueError, "terminal"):
            connexions.demander(second)
        self.assertEqual({k: v for k, v in connexions.identite(second).items()}, {"nom": "Encore", "sigle": "m8", "defaut": {"modele": "", "effort": ""}, "retirable": True})


class Projets(unittest.TestCase):
    """Une vraie page, un vrai dossier de réglages ; GitHub et l'installateur sont faux."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = self.t = os.path.realpath(self.tmp.name)
        self.config = f"{t}/conf/porte.toml"
        ecrit(self.config, f'prefixe = "porte"\n[projet]\nnom = "Porte"\ndepot = "{t}/srv/porte"\ngithub = "exemple/porte"\n[comptes.principal]\ncapacite = 4\nmodeles = ["opus"]\ndefaut = {{ modele = "opus", effort = "low" }}\n[machine]\ntranche = "agents.slice"\nscripts = {{ "a.sh" = "tests" }}\n[outils]\ncodex = "/x/codex"\ncommande = "/x/porte"\n')
        self.lances, self.vu = [], {"nameWithOwner": "Exemple/Jeu.Neuf", "isEmpty": False, "defaultBranchRef": {"name": "main"}}
        for objet, nom, valeur in ((reglages, "DOSSIER_CONFIG", f"{t}/conf"), (reglages, "CONFIG", self.config), (reglages, "CHEZ", ""), (reglages, "PREFIXE", "porte"), (reglages, "MAIN", f"{t}/srv/porte"), (reglages, "STATE", f"{t}/etat"),
                                   (depot, "gh", lambda *_, **__: self.vu), (projets.subprocess, "run", self.lancer), (commun, "dire", lambda *_: None),
                                   (reglages, "COMPTES", connecteurs.lire({"principal": {}}, None, {}, t)), (reglages, "A_LUI", (f"{t}/lib/{{}}-taches",))):  # fmt: skip
            p = mock.patch.object(objet, nom, valeur)
            p.start()
            self.addCleanup(p.stop)
        self.rendu = mock.Mock(returncode=0, stdout="", stderr="")

    def lancer(self, cmd, **options):
        self.lances.append((cmd, options))
        if cmd[:3] == ["gh", "repo", "clone"]:
            os.makedirs(cmd[4])
            return mock.Mock(returncode=0, stderr="")
        return self.rendu

    def commande(self, *argv):
        with mock.patch("builtins.print"):
            try:
                return projets.cmd_projet(list(argv))
            except SystemExit as exc:
                return exc.code

    def test_ajouter_un_projet_puis_le_retirer(self):
        self.assertEqual(self.commande("ajouter", "exemple/jeu.neuf", "--nom", "Jeu"), 0)
        chemin = f"{self.t}/conf/jeu-neuf.toml"
        ecrits = projets.voisins.tomllib.loads(lire(chemin))
        self.assertEqual((ecrits["prefixe"], ecrits["projet"], ecrits["page"]), ("jeu-neuf", {"nom": "Jeu", "depot": f"{self.t}/srv/Jeu.Neuf", "github": "Exemple/Jeu.Neuf"}, {"chez": self.config}))
        self.assertEqual((ecrits["comptes"], ecrits["outils"]), ({"principal": {"capacite": 0, "modeles": ["opus"], "defaut": {"modele": "opus", "effort": "low"}}}, {"codex": "/x/codex"}))  # sa commande : la sienne
        self.assertEqual((ecrits["machine"], ecrits["chemins"]), ({"tranche": "agents.slice"}, {"verrou": reglages.VERROU}))  # la même machine : ses scripts à lui, non
        cmd, options = self.lances[-1]
        self.assertEqual((cmd[1], options["env"]["ATBOARD_CONFIG"], [k for k in options["env"] if k.startswith("ATBOARD_")]), (f"{OUTIL}/installation/installer.py", chemin, ["ATBOARD_CONFIG"]))
        self.assertEqual([tuple(p.values()) for p in projets.lister()], [("porte", "Porte", "/", f"{self.t}/srv/porte", "exemple/porte", False),
                                                                         ("jeu-neuf", "Jeu", "/__versions/?projet=jeu-neuf", f"{self.t}/srv/Jeu.Neuf", "Exemple/Jeu.Neuf", True)])  # fmt: skip
        self.assertEqual((projets.GESTE.dernier()["etat"], projets.GESTE.dernier()["projet"]), ("ok", "jeu-neuf"))
        with mock.patch.object(systeme, "processes", lambda: ([(f"{self.t}/srv/Jeu.Neuf-worktrees/x", "principal", [])], False)):
            self.assertEqual((self.commande("retirer", "jeu-neuf"), projets.GESTE.dernier()["raison"]), (1, "un agent y travaille encore : ferme sa conversation d'abord"))
        self.assertEqual(self.commande("retirer", "jeu-neuf"), 0)
        self.assertEqual((self.lances[-1][0][1], self.lances[-1][1]["env"]["ATBOARD_CONFIG"]), (f"{OUTIL}/installation/retirer.py", chemin))

    def test_celui_qui_a_sa_propre_adresse_ne_se_liste_ni_ne_se_regle_d_ici(self):
        ecrit(f"{self.t}/conf/loin.toml", f'{projets.MARQUE}\nprefixe = "loin"\n[projet]\nnom = "Loin"\ndepot = "/srv/loin"\ngithub = "exemple/loin"\ndomaine = "example.net"\n')
        self.assertEqual([p["id"] for p in projets.lister()], ["porte"])
        self.assertEqual((self.commande("retirer", "loin"), projets.GESTE.dernier()["raison"], self.lances), (1, "projet inconnu", []))

    def test_un_projet_neuf_n_herite_pas_d_un_projet_retire(self):
        """L'état reste sous le préfixe : ses demandes de relecture ne disent qu'un numéro de PR."""
        ecrit(f"{self.t}/conf/retires/jeu-neuf.toml", 'prefixe = "jeu-neuf"\n[projet]\ngithub = "Exemple/Jeu.Neuf"\n')
        os.makedirs(f"{self.t}/lib/jeu-neuf-2-taches")  # d'un autre, dont les réglages ne sont plus là
        self.assertEqual(projets._prefixe("exemple/jeu-neuf"), "jeu-neuf-3")
        self.assertEqual(projets._prefixe("exemple/jeu.neuf"), "jeu-neuf")  # le même dépôt, de retour : il retrouve son histoire
        ecrit(f"{self.t}/conf/jeu-neuf.toml", 'prefixe = "jeu-neuf"\n')
        self.assertEqual(projets._prefixe("exemple/jeu.neuf"), "jeu-neuf-3")

    def test_le_compte_que_personne_n_a_ecrit_n_a_pas_de_serveur_chez_le_nouveau(self):
        """Un fichier sans aucune table : le compte que l'installation s'est trouvé, chez le programme qu'a la machine."""
        for table, dits, attendu in (
            ("", {"principal": {"connecteur": "claude"}}, {"principal": {"connecteur": "claude", "dossier": f"{self.t}/.claude", "capacite": 0}}),
            ('[comptes.mis]\nconnecteur = "mistral"\n', {"mis": {"connecteur": "mistral"}}, {"mis": {"connecteur": "mistral", "capacite": 0}}),
        ):
            ecrit(self.config, f'prefixe = "porte"\n[projet]\ndepot = "{self.t}/srv/porte"\n{table}')
            with mock.patch.object(reglages, "COMPTES", connecteurs.lire(dits, {}, {"comptes": {"neuf": {"connecteur": "claude"}}}, self.t)):
                ecrits = projets.voisins.tomllib.loads(projets.reglages_de("jeu", "Jeu", "/x", "a/jeu"))["comptes"]
            self.assertEqual(ecrits, attendu)  # ni `[codex]`, ni ceux de la page

    def test_un_projet_de_plus_se_met_a_jour_comme_celui_qui_a_la_page(self):
        dits = []
        for voulu in (False, True):
            with mock.patch.object(reglages, "OUTIL_AUTOMATIQUE", voulu):
                dits.append(projets.voisins.tomllib.loads(projets.reglages_de("jeu", "Jeu", "/x", "a/jeu")).get("outil"))
        self.assertEqual(dits, [None, {"automatique": True}])

    def test_ce_qui_ne_s_ajoute_pas_ne_laisse_rien(self):
        avant = os.listdir(f"{self.t}/conf")
        for github, vu, dit in (("exemple", self.vu, "s'écrit"), ("../x", self.vu, "s'écrit"), ("Exemple/Porte", self.vu, "déjà un projet"), ("a/b", None, "introuvable"), ("a/b", {**self.vu, "isEmpty": True}, "vide"),
                                ("a/b", {**self.vu, "defaultBranchRef": {"name": "à moi"}}, "« à moi »")):  # fmt: skip
            self.vu = vu
            self.assertEqual(self.commande("ajouter", "--", github), 1, github)
            self.assertIn(dit, projets.GESTE.dernier()["raison"])
        self.assertEqual(self.lances, [])
        self.vu = {"nameWithOwner": "a/b", "defaultBranchRef": {"name": "main"}}
        self.rendu = mock.Mock(returncode=1, stdout="", stderr="✗ gh n'est pas connecté ; rien n'est changé.\n")
        self.assertEqual((self.commande("ajouter", "a/b"), projets.GESTE.dernier()["raison"]), (1, "gh n'est pas connecté ; rien n'est changé."))
        self.assertEqual(os.listdir(f"{self.t}/conf"), avant)
        os.makedirs(f"{self.t}/srv/c")
        self.vu = {**self.vu, "nameWithOwner": "a/c"}
        self.assertEqual((self.commande("ajouter", "a/c"), "n'est pas un clone" in projets.GESTE.dernier()["raison"]), (1, True))  # le dossier d'un autre

    def test_la_page_ne_retire_que_ce_qu_elle_a_ajoute(self):
        ecrit(f"{self.t}/conf/main.toml", f'prefixe = "main"\n[projet]\ndepot = "{self.t}/srv/main"\n[page]\nchez = "{self.config}"\n')
        self.assertEqual((self.commande("retirer", "main"), self.commande("retirer", "porte"), self.commande("retirer", "inconnu"), self.lances), (1, 1, 1, []))
        with mock.patch.object(reglages, "INSTALLE", True), mock.patch.object(reglages, "ESSAI", False), mock.patch.object(lancer, "in_unit", lambda *a, **_: self.lances.append(a)):
            self.assertIn("qu'elle a ajoutés", parametres.changer_projet({"retirer": "main"}))
            self.assertIn("compte/depot", parametres.changer_projet({"github": "--dossier=/etc"}))
            self.assertIsNone(parametres.changer_projet({"github": "https://github.com/a/b.git", "nom": "--dossier=/etc"}))
            self.assertEqual(self.lances[-1][1:], ("projet", "ajouter", "--nom=--dossier=/etc", "--", "a/b"))
            self.assertIn("déjà en train", parametres.changer_projet({"github": "a/d"}))
        self.assertIn("à l'essai", parametres.changer_projet({"github": "a/d"}))

    def test_un_geste_mort_en_route_se_dit(self):
        commun.ecrire_json(f"{reglages.STATE}/projets.json", {"etat": "en_cours", "projet": "x", "t": 5})
        self.assertEqual(projets.GESTE.dernier()["etat"], "echec")


class Retirer(Banc):
    def test_tout_ce_qui_est_pose_part_et_rien_d_autre(self):
        ecrit(f"{self.depot}/.claude/settings.json", json.dumps({"model": "opus", "hooks": {"Stop": [{"hooks": []}]}}))
        self.poser()
        config = f"{reglages.DOSSIER_CONFIG}/second.toml"
        ecrit(self.ici(config), 'prefixe = "atboard"\n')
        etat = self.ici(f"{reglages.STATE}/temoin")
        ecrit(etat, "x")
        with mock.patch.object(reglages, "CONFIG", config):
            m = self.machine()
            self.assertEqual(retirer.retirer(m), 0)
        self.assertEqual(os.listdir(self.ici(retirer.SYSTEMD)), [])
        self.assertEqual(json.loads(lire(f"{self.depot}/.claude/settings.json")), {"model": "opus", "hooks": {"Stop": [{"hooks": []}]}})
        self.assertEqual([os.path.lexists(self.ici(x)) for x in (reglages.ATBOARD, config, f"{reglages.MAIN}/.git/hooks/pre-push")], [False] * 3)
        self.assertEqual([os.path.exists(self.ici(x)) for x in (f"{reglages.DOSSIER_CONFIG}/retires/second.toml", f"{reglages.STATE}/temoin", f"{reglages.INSTALLATION}/courant")], [True] * 3)
        self.assertTrue(any(a.startswith("systemctl disable --now ") and "@." not in a for a in self.appels))

    def test_le_serveur_d_un_compte_que_les_reglages_n_ont_plus_part_aussi(self):
        """Resté activé, il manquerait son unité à chaque démarrage de la machine."""
        self.poser()
        ancien, config = reglages.RC_UNITE.format("ancien"), f"{reglages.DOSSIER_CONFIG}/second.toml"
        ecrit(self.ici(config), 'prefixe = "atboard"\n')
        ecrit(self.ici(f"{retirer.SYSTEMD}/multi-user.target.wants/{ancien}"), "")
        with mock.patch.object(reglages, "CONFIG", config):
            retirer.retirer(self.machine())
        self.assertEqual([ancien in a for a in self.appels if a.startswith("systemctl disable ") and "@" in a], [True])

    def appels_du_retour(self, m):
        debut = len(self.appels)
        return m.defaire(), [a for a in self.appels[debut:] if a.startswith("systemctl")]

    def test_un_retrait_rate_remet_les_services_comme_ils_etaient(self):
        self.poser()
        config, suivi, serveur = f"{reglages.DOSSIER_CONFIG}/second.toml", f"{reglages.PREFIXE}-suivi-pr", reglages.RC_UNITE.format("principal")
        ecrit(self.ici(config), 'prefixe = "atboard"\n')
        en_marche = (reglages.PAGE_UNITE, f"{suivi}.timer", serveur)
        self.pannes.update({f"systemctl {quoi} --quiet {nom}": (0, "", "") for quoi in ("is-enabled", "is-active") for nom in en_marche})
        self.pannes.update({"systemctl is-": (3, "", ""), "systemctl daemon-reload": (1, "", "refusé")})
        avant = contenu(self.tmp)
        with mock.patch.object(reglages, "CONFIG", config):
            m = self.machine()
            with self.assertRaises(retirer.machine.Refus):
                retirer.retirer(m)
        self.assertIn(f"systemctl disable {serveur}", self.appels)  # il repartirait seul au prochain démarrage de la machine
        del self.pannes["systemctl daemon-reload"]
        tout, appels = self.appels_du_retour(m)
        self.assertEqual((tout, contenu(self.tmp)), (True, avant))
        self.assertEqual([a.split()[:2] for a in appels], [["systemctl", x] for x in ("daemon-reload", "enable", "start")])
        for a in appels[1:]:
            self.assertEqual(sorted(a.split()[2:]), sorted(en_marche))  # ceux qui tournaient, eux seuls

    def test_ce_qui_ne_se_remet_pas_se_dit(self):
        self.poser()
        config = f"{reglages.DOSSIER_CONFIG}/second.toml"
        ecrit(self.ici(config), 'prefixe = "atboard"\n')
        with mock.patch.object(reglages, "CONFIG", config):
            m = self.machine()
            retirer.retirer(m)
        self.pannes["systemctl start"] = (1, "", "refusé")
        self.assertEqual(self.appels_du_retour(m)[0], False)
        self.assertIn("à relancer à la main : systemctl start", " ".join(self.lignes))

    def test_sans_place_pour_les_reglages_rien_ne_s_arrete(self):
        self.poser()
        config = f"{reglages.DOSSIER_CONFIG}/second.toml"
        ecrit(self.ici(config), 'prefixe = "atboard"\n')
        self.appels.clear()
        with mock.patch.object(reglages, "CONFIG", config), mock.patch.object(retirer.machine, "_ecrit", side_effect=OSError("disque plein")), self.assertRaises(OSError):
            retirer.retirer(self.machine())
        self.assertEqual([a for a in self.appels if " stop " in a or " disable " in a], [])

    def test_un_second_retrait_n_ecrase_pas_ce_que_gardait_le_premier(self):
        config = f"{reglages.DOSSIER_CONFIG}/second.toml"
        for texte in ('prefixe = "atboard"\n', 'prefixe = "atboard"\n# plus tard\n'):
            ecrit(self.ici(config), texte)
            with mock.patch.object(reglages, "CONFIG", config):
                retirer.retirer(self.machine())
        self.assertEqual([lire(self.ici(f"{reglages.DOSSIER_CONFIG}/retires/{nom}.toml")).count("plus tard") for nom in ("second", "second-2")], [0, 1])

    def test_root_n_ecrit_pas_la_ou_le_depot_d_un_projet_le_mene(self):
        """Un dépôt qu'on ajoute peut contenir n'importe quel lien ; celui que le propriétaire a posé lui-même se suit."""
        victime = self.ici("/etc/victime")
        ecrit(f"{victime}/settings.json", "{}")
        ecrit(self.ici("/etc/precieux"), "à garder")
        os.makedirs(f"{self.depot}/.claude")
        os.symlink(self.ici("/etc/precieux"), f"{self.depot}/.claude/settings.json.neuf")
        self.poser()
        self.assertEqual((lire(self.ici("/etc/precieux")), "hook-create" in lire(f"{self.depot}/.claude/settings.json")), ("à garder", True))
        shutil.rmtree(f"{self.depot}/.claude")
        os.symlink(victime, f"{self.depot}/.claude")
        self.assertIn(".claude/settings.json", crochets.prevoir(self.machine())[0][0][0])  # posé par lui : pas versionné
        git("add", ".claude", cwd=self.depot)
        with self.assertRaisesRegex(retirer.machine.Refus, "sort du dépôt"):
            crochets.prevoir(self.machine())
        ecrit(f"{victime}/settings.json", json.dumps(crochets.fusionner({})[0]))
        avant = lire(f"{victime}/settings.json")
        retirer._crochets(self.machine())
        self.assertEqual(lire(f"{victime}/settings.json"), avant)

    def test_celle_qui_a_la_page_d_autres_projets_reste(self):
        with mock.patch.object(voisins, "d_ici", lambda: ["a", "b"]), self.assertRaisesRegex(retirer.machine.Refus, "retire-les d'abord"):
            retirer.retirer(self.machine())

    def test_le_crochet_d_un_autre_reste(self):
        git("commit", "-q", "--allow-empty", "-m", "un", cwd=self.depot)
        ecrit(f"{self.depot}/.git/hooks/pre-push", "#!/bin/sh\n# à moi\n", 0o755)
        self.assertIsNone(crochets.garde_fou_pose(self.machine()))
        a_moi = {"hooks": {"WorktreeCreate": [{"hooks": [{"type": "command", "command": "a-moi"}]}]}}
        self.assertEqual(crochets.sans_les_notres(a_moi), a_moi)


class Routes(test_page.AvecService):
    """Ce que la page demande au service : au propriétaire seul, et une erreur dite."""

    def test_au_proprietaire_seul(self):
        for route in ("usage", "projets", "outil"):
            self.assertEqual(self.ask("GET", route, "autre-admis-0123456789")[0], 403, route)
        for route in ("compte", "projet", "mettre-a-jour", "publier"):
            self.assertEqual(self.post(route, {}, "autre-admis-0123456789"), 403, route)
            self.assertEqual(self.post(route, {}, origin="https://ailleurs.example.org"), 403, route)

    def test_la_page_ouverte_sait_qu_une_mise_a_jour_est_en_route_puis_faite(self):
        with mock.patch.object(donnees, "data_payload", return_value=b"{}"), mock.patch.object(apercus, "constater", return_value={}), mock.patch.object(miseajour.GESTE, "en_cours", lambda: True):
            vu = self.ask("GET", "donnees")[1]
        self.assertEqual((vu["mise_a_jour"], vu["version"]), (True, reglages.VERSION))
        self.assertIn(f'"version": "{reglages.VERSION}"', page.contenu()[1]["js/installation.js"].decode())  # ce à quoi la page le compare

    def test_la_version_qui_attend_d_etre_publiee_n_est_dite_qu_au_proprietaire(self):
        attend = {"publication": {"derniere": "0.4.2", "nombre": 1}}
        with mock.patch.object(donnees, "data_payload", return_value=json.dumps(attend).encode()), mock.patch.object(apercus, "constater", return_value={}):
            self.assertEqual(self.ask("GET", "donnees")[1]["publication"], attend["publication"])
            self.assertNotIn("publication", self.ask("GET", "donnees", "autre-admis-0123456789")[1])

    def test_mettre_a_jour_et_publier_passent_ce_que_la_page_a_montre(self):
        recus = []
        with mock.patch.object(parametres, "mettre_a_jour", lambda data: recus.append(data) or (None if data else "vide")), \
                mock.patch.object(publication, "publier", lambda data: recus.append(data) or (("0.2.0", None) if data else (None, "vide"))):  # fmt: skip
            corps = json.dumps({"version": "0.2.0"})
            self.assertEqual(self.ask("POST", "mettre-a-jour", body=corps, Origin=reglages.ORIGIN), (202, {"etat": "en_cours"}))
            self.assertEqual(self.ask("POST", "publier", body=corps, Origin=reglages.ORIGIN), (200, {"version": "0.2.0"}))
            self.assertEqual([self.post("mettre-a-jour", {}), self.post("publier", {})], [400, 400])
        self.assertEqual(recus, [{"version": "0.2.0"}] * 2 + [{}] * 2)

    def test_un_autre_compte_prend_la_suite(self):
        self.post("ecrire", {"tache": "route", "message": "prends la suite", "compte": "second"})
        self.assertEqual(self.calls, [("ecrire", "route", "prends la suite", "", "", "second")])

    def test_ce_qu_elles_rendent(self):
        ici = {"version": "0.2.0", "commit": "abcdef12", "date": 5}
        with mock.patch.object(nouveaute, "ici", lambda: ici), mock.patch.object(nouveaute, "services", lambda: []), mock.patch.object(nouveaute, "versions", lambda: []), \
                mock.patch.object(miseajour.GESTE, "dernier", lambda: None):  # fmt: skip
            self.assertEqual(self.ask("GET", "outil"), (200, {**ici, "versions": [], "services": [], "par_le_projet": bool(reglages.OUTIL_INSTALLE), "automatique": False, "installee": False, "geste": None, "par_pr": None}))
        self.assertEqual(sorted(self.ask("GET", "usage")[1]), ["jour", "jours", "releve"])
        self.assertEqual(self.ask("GET", "projets")[1]["ici"], reglages.PREFIXE)
        self.assertEqual([self.post("compte", {"connecteur": "claude", "nom": "A", "sigle": "trop"}), self.post("compte", {"retirer": "principal"}), self.post("projet", {"github": "x"})], [400, 400, 400])


@unittest.skipUnless(NODE, "node absent")
class DansLaPage(unittest.TestCase):
    def voir(self, parcours):
        fait = subprocess.run([NODE, os.path.join(os.path.dirname(__file__), "page_parametres.cjs"), f"{OUTIL}/page", parcours], capture_output=True, text=True, timeout=60)
        self.assertEqual(fait.returncode, 0, fait.stderr[-2000:])
        return json.loads(fait.stdout.replace("janv. 2026", "janv."))  # la page ajoute l'année dès qu'elle n'est plus la nôtre

    def test_les_comptes_par_connecteur(self):
        vu = self.voir("comptes")
        self.assertEqual(vu["pastille"], [True, "Réglages, nouvelle version"])
        self.assertEqual(vu["blocs"], [["Claude", ["Principal"], "Ajouter un compte"], ["ChatGPT", [], "Ajouter un compte"], ["Mistral", ["Mistral"], "Vibe n'est pas sur la machine"],
                                       ["Gemini", ["Gemini <b>"], "Ajouter un compte"], ["GitHub", ["GitHub"], None]])  # fmt: skip
        self.assertEqual((vu["commande"], vu["propose"], vu["garde"]), ("VIBE_HOME=/h/.vibe-mis vibe --setup", "Cp3", "Pri"))
        self.assertEqual(vu["refus"], ["« Pri » est déjà le sigle de Principal", "Compte perso 4", 0])  # ce qui est tapé reste
        self.assertEqual((vu["envois"][1], vu["relue"], vu["retire"]), ({"nom": "Compte perso 4", "sigle": "Cp4", "connecteur": "claude"}, [1, "#reglages=comptes"], {"retirer": "gem"}))

    def test_le_modele_et_la_reflexion_par_defaut_d_un_compte(self):
        vu, efforts = self.voir("defaut"), ["Faible", "Moyenne", "Élevée", "Très élevée", "Max"]
        self.assertEqual(vu["rangs"], ["Par défaut : Opus, réflexion très élevée", "Par défaut : GPT-6 Sol", "Par défaut : réflexion faible", None, None])
        self.assertEqual((vu["neuf"], vu["gem"]), ([], [["Réflexion par défaut", "", ["Antigravity choisit", *efforts]]]))  # aucun modèle annoncé : rien à choisir
        self.assertEqual(vu["codex"][0], ["Modèle par défaut", "gpt-6-sol", ["Codex choisit", "GPT-6 Sol", "GPT-6 Luna"]])
        self.assertEqual(vu["principal"], [["Modèle par défaut", "opus", ["Fable", "Opus", "Haiku"]], ["Réflexion par défaut", "xhigh", efforts]])
        self.assertEqual((vu["garde"], vu["envoi"]), ([True, "haiku", "low"], ["compte", {"id": "principal", "nom": "Principal", "sigle": "Pri", "modele": "haiku", "effort": "low"}]))
        self.assertEqual((vu["tache"], vu["choisi"]), (["GPT-6 Sol", "GPT-6 Luna"], "gpt-6-sol"))

    def test_la_consommation_jour_par_jour(self):
        vu = self.voir("usage")
        self.assertFalse(vu["pastille"])
        self.assertEqual(vu["trente"][:2], [["Principal", "> 11 $5,5 M jetons", 30, 2], ["Second", None, 0, 0]])
        self.assertEqual((vu["trente"][3], vu["haut"], vu["quatre"][3]), (["Gemini", "2,0 M", 30, 1], "10 $", 3))
        self.assertEqual(vu["table"], ["12 janv.2,50 $–500 k jetons", "10 janv.6,00 $2,00 $–"])  # une part sans prix : ses jetons
        self.assertTrue(vu["jour"].startswith("> 2,50 $12 janv."), vu["jour"])
        self.assertTrue(vu["jour"].endswith("500 k jetonsHors de ce projet"), vu["jour"])
        self.assertEqual(vu["sans"], [["Second", "5,0 M", 90, 1], "5,0 M", ["11 janv.4,0 M1,0 M–"]])  # aucun prix connu : tout en jetons

    def test_les_projets(self):
        vu = self.voir("projets")
        self.assertEqual(vu["rangs"], [["Un", "exemple/un", ["Ouvert ici"], None], ["Deux", "exemple/deux", ["Ouvrir", "Retirer"], "/__versions/?projet=deux"]])
        self.assertEqual(vu["ajustes"], [["pr", [["Valider", "1", "Par défaut"]]], ["taches", [["Archiver après", "2", "Par défaut"]]], ["lab", [["Allumé", "0", "Fichier de réglages"], ["Prêt", "60", "Par défaut"]]]])
        self.assertEqual(vu["regle"], [["ajuster", {"valeurs": {"pr.validation": False}}], 1, "#reglages=projets"])
        self.assertEqual((vu["pendant"], vu["apres"]), ("Ajout de exemple/trois : quelques minutes", [["projet", {"github": "exemple/trois", "nom": ""}], 1, "#reglages=projets"]))

    def test_toutes_les_versions_se_deroulent_et_se_mettre_a_la_derniere_recharge_la_page(self):
        vu = self.voir("version")
        self.assertEqual(vu["publiees"], [[True, "0.3.0", ["12 janv. · 2 nouveautés", "Nouvelle"], ["Neuf <i> (#3)", "Autre"]], [False, "0.2.0", ["1 janv. · 1 nouveauté", "En service"], ["Un seul"]],
                                          [False, "0.1.1", [], ["Cette version n'a pas de notes."]], [False, "0.1.0", [], ["La première version publiée."]]])  # fmt: skip
        self.assertEqual((vu["lien"], vu["boutons"], vu["onglet"], vu["reste"]), ("https://github.com/exemple/atboard/pull/3", ["Mettre à jour"], True, ["Version"]))
        self.assertEqual([s.split(" depuis")[0] for s in vu["services"]], ["PageEn marche", "MénageEn échec"])
        self.assertEqual((vu["envoi"], vu["pendant"]), (["mettre-a-jour", {"version": "0.3.0"}], ["Mise à jour vers la 0.3.0 : quelques minutes", 0, [True, True, False, False], 0]))
        self.assertEqual(vu["apres"], [1, "#reglages=version"])  # le service s'est tu en route : pas une erreur ; puis la page neuve, sur le même volet

    def test_une_mise_a_jour_ratee_dit_pourquoi_et_se_relance(self):
        vu = self.voir("ratee")
        self.assertEqual(vu, {"raison": "Mise à jour ratée : la page ne répond pas ; l'ancienne version est toujours en service", "bouton": "Réessayer", "relue": 0})

    def test_seule_le_volet_dit_ce_qui_va_se_passer(self):
        self.assertEqual(self.voir("seule"), ["Elle s'installe seule d'ici quelques minutes", "Nouvel essai sans toi demain", "La page redémarre, puis se recharge sur cette version",
                                              "Elle s'installera seule une fois les changements du projet installés", "Elle se prépare seule d'ici quelques minutes"])  # fmt: skip

    def test_ailleurs_que_sur_la_page_installee_rien_ne_se_met_a_jour(self):
        self.assertEqual(self.voir("fixee"), {"note": "La version est fixée par le dépôt du projet : c'est là qu'elle se change.", "boutons": [], "services": 2})

    def test_fixee_par_le_projet_une_pr_la_met_a_jour_et_le_volet_dit_ou_elle_en_est(self):
        vu = self.voir("parpr")
        cas = {nom: [x[0], x[1]] for nom, x in vu["cas"].items()}
        prete, voir = "Prépare une PR dans le dépôt du projet, qui fixe la version. Sa CI la teste, puis tu la fusionnes et tu l'installes.", "Voir la PR #43"
        self.assertEqual(cas, {
            "possible": [prete, ["Mettre à jour"]], "ratee": ["PR pas ouverte : GitHub <muet>", ["Réessayer"]], "preparation": ["PR en préparation, vers la 0.3.0", []],
            "tests": ["PR #43 : tests en cours", [voir]], "ailleurs": ["PR #9 : tests en cours", ["Voir la PR #9"]], "brouillon": ["PR #43 : encore en brouillon", [voir]],
            "prete": ["PR #43 : prête à fusionner", ["Fusionner", voir]], "echec": ["PR #43 : la CI échoue : Vérifications", ["Confier à un agent", voir]],
            "confiee": ["PR #43 : la CI échoue : Vérifications", ["Conversation", voir]], "retard": ["PR #43, vers la 0.2.5 : prête à fusionner", ["Passer la PR à la 0.3.0", voir]],
            "autrui": ["PR #43, vers la 0.2.5 : tests en cours", [voir]], "fusionnee": ["Fusionnée, pas encore installée", ["Installer"]], "installation": ["Installation en cours", []],
            "bloquee": ["Installation ratée : nginx refuse", ["Réessayer"]], "refus": ["outil/version est mal formé", []], "inconnu": ["Où en est la mise à jour ne se lit pas pour l'instant : rouvre ce volet dans un moment.", []],
        })  # fmt: skip
        self.assertEqual((vu["cas"]["confiee"][2], vu["cas"]["autrui"][2]), ("Un agent y travaille : « Corriger ».", "Fusionne-la ou ferme-la avant de passer à la 0.3.0."))
        self.assertEqual((vu["seule"], vu["geste"][1], vu["preparee"][0], vu["installe"]), (0, ["Mettre à jour"], "PR #43 : tests en cours", "Installation en cours"))
        self.assertEqual(vu["confiee"], ["Confiée à un agent : « Corriger »", "Un agent y travaille : « Corriger »."])
        self.assertEqual(vu["envois"], [["mettre-a-jour", {"version": "0.3.0", "commit": "c" * 40}], ["corriger-mise-a-jour", {"pr": 43}], ["installer", {}]])
        self.assertEqual((vu["fusion"], vu["relue"]), ("Fusionner #43 dans main", 0))  # la feuille de toutes les fusions

    def test_github_muet_la_liste_le_dit_et_les_services_restent(self):
        self.assertEqual(self.voir("muet"), {"note": "GitHub ne dit pas quelles versions sont publiées : rouvre ce volet dans un moment.", "boutons": [], "services": 2})

    def test_une_page_ouverte_avant_la_mise_a_jour_propose_de_se_recharger(self):
        self.assertEqual(self.voir("depassee"), {"pastille": True, "dit": "Mise à jour faite, cette page date d'avant", "boutons": ["Recharger la page"], "relue": 1})

    def test_une_tache_se_confie_a_chaque_compte(self):
        vu = self.voir("tache")
        self.assertEqual(vu["comptes"], ["Sec · Second", "Pri · Principal", "GPT · ChatGPT", "Gem · Gemini"])  # sans celui dont le programme manque
        self.assertEqual(vu["choisi"], ["Nouvelle conversation avec ChatGPT Voir ce qu'il saura", ["GPT", "Modèle par défaut", "Réflexion"], ["Modèle par défaut", "GPT-6 Sol", "GPT-6 Luna"]])
        self.assertEqual((vu["vide"], vu["envoi"]), (["Dis à ChatGPT quoi faire", 0], {"tache": "tri-colonnes", "message": "Finis les tests", "compte": "codex", "modele": "gpt-6-sol"}))
        self.assertEqual((vu["onglets"][3], vu["gemini"], vu["tache"]), (["gem", "Gem"], [False, "Réflexion"], {"consigne": "Corrige la page des réglages", "compte": "gem", "effort": "high"}))


if __name__ == "__main__":
    unittest.main()
