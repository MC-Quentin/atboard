"""Changer la mémoire depuis la page (atboard/memoire/) : un vrai commit, sur un « GitHub » inventé, par les vraies adresses du service.

    python3 -m unittest tests.test_memoire_poser
"""

import json
import os
import subprocess
import time
from unittest import mock

from atboard.contexte import archives, fiche
from atboard.memoire import ecrire, etat, index, origines, propositions
from atboard.pr import github
from atboard.socle import cache, commun, reglages
from atboard.versions import poser
from tests.test_page_memoire import AvecMemoire

CARBURANT, FUSEE = "docs/carburant.md", "docs/fusee.md"


class AvecGitHub(AvecMemoire):
    def setUp(self):
        AvecMemoire.setUp(self)
        self.dossier = os.path.dirname(self.racine)
        self.prs = []
        for cible, nom, valeur in (
            (poser, "_suivre", lambda: None), (github, "github_prs", lambda: self.prs), (propositions, "_reunis", cache.Recents(200)), (origines, "_arrivees", cache.Recents(200)),
            (origines, "_passages", cache.Recents(50)), (archives, "_FINIES", cache.Recents(50)), (reglages, "TOUJOURS_PR", False), (reglages, "REGISTRE", f"{self.dossier}/registre"),
            (reglages, "CONTEXTES", f"{self.dossier}/contextes"), (reglages, "WT_RACINES", (self.taches.rstrip("/"),)), (reglages, "WT_ROOT", self.taches.rstrip("/")),
        ):  # fmt: skip
            patch = mock.patch.object(cible, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)
        os.makedirs(self.taches)  # sans lui, aucune tâche ne passe pour finie (depot.sans_worktree)
        self.github = f"{self.dossier}/github"
        self.git("init", "-q", "--bare", "-b", reglages.BRANCHE, self.github)
        self.git("remote", "add", "origin", self.github)
        self.envoi()

    def envoi(self):
        self.git("push", "-q", "-u", "origin", reglages.BRANCHE)

    def ailleurs(self, fichiers, sujet="Un autre travail"):
        """La branche principale avance sur GitHub, sans que ce dépôt le sache."""
        clone = f"{self.dossier}/ailleurs-{time.monotonic_ns()}"
        subprocess.run(["git", "clone", "-q", self.github, clone], check=True, capture_output=True)
        for cle, valeur in (("user.name", "Autre"), ("user.email", "autre@example.org")):
            self.git("config", cle, valeur, ou=clone)
        self.enregistrer(fichiers, sujet, ou=clone)
        self.git("push", "-q", ou=clone)

    def sur_github(self, chemin):
        return subprocess.run(["git", "--git-dir", self.github, "show", f"{reglages.BRANCHE}:{chemin}"], check=True, capture_output=True).stdout.decode()

    def commits(self):
        return self.git("--git-dir", self.github, "log", "--format=%s", reglages.BRANCHE).splitlines()

    def finir(self, nom, titre, *decisions, **fin):
        for texte in decisions:
            fiche.ajouter(nom, "decision", texte, "un-agent")
        fiche.changer(nom, lambda f: f.update(fin={"t": time.time(), "titre": titre, "pr": None, "commit": None, **fin}))


class Modifier(AvecGitHub):
    def comparee(self, texte, **ou):
        code, vue = self.envoyer("comparer", texte=texte, **(ou or {"chemin": CARBURANT}))
        self.assertEqual(code, 200, vue)
        return vue

    def poser(self, texte, vue, **plus):
        return self.envoyer("poser", **{"chemin": CARBURANT, "texte": texte, "commit": vue["commit"], "avant": vue["avant"], **plus})

    def test_ecrire_voir_la_difference_puis_confirmer(self):
        code, brute = self.lire("brute", chemin=CARBURANT)
        self.assertEqual((code, brute["texte"]), (200, self.NOTES[CARBURANT]))
        texte = brute["texte"].replace("Kérosène", "Méthane")
        vue = self.comparee(texte)
        self.assertEqual([x for x in vue["lignes"] if x[0]], [["-", "Cité par la fusée. Kérosène."], ["+", "Cité par la fusée. Méthane."]])
        self.assertEqual((self.commits(), vue["avant"]), (["Les notes"], brute["avant"]))  # comparer n'écrit rien
        arbre_de_travail = self.git("status", "--porcelain")
        code, dit = self.poser(texte, vue)
        self.assertEqual((code, self.sur_github(CARBURANT), self.commits()), (200, texte, ["Mémoire : Le carburant", "Les notes"]), dit)
        self.assertEqual(self.git("--git-dir", self.github, "show", "--format=", "--name-only", dit["commit"]), CARBURANT)  # ce fichier, et lui seul
        self.assertEqual((self.git("status", "--porcelain"), self.git("rev-parse", "HEAD")), (arbre_de_travail, vue["commit"]))  # aucun dossier de travail n'a bougé
        self.assertIn("Méthane", self.lire("note", chemin=CARBURANT)[1]["texte"])

    def test_la_branche_a_bouge_rien_ne_part(self):
        texte = self.NOTES[CARBURANT] + "\nUne ligne.\n"
        vue = self.comparee(texte)
        self.ailleurs({"outils/pompe.py": "pompe = 9\n"})
        code, dit = self.poser(texte, vue)
        self.assertEqual((code, dit["bouge"], self.commits()), (409, True, ["Un autre travail", "Les notes"]))
        self.assertIn("rien n'est parti", dit["erreur"])
        self.assertEqual(self.poser(texte, self.comparee(texte))[0], 200)  # comparée de nouveau, elle part
        self.assertEqual(self.poser(texte + "x", {**vue, "commit": self.lire("index")[1]["commit"]})[0], 409)  # l'objet montré n'est plus celui-là

    def test_github_muet_ou_qui_refuse(self):
        texte = "# Le carburant\n"
        vue = self.comparee(texte)
        with open(f"{self.github}/hooks/pre-receive", "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\necho branche protégée >&2\nexit 1\n")
        os.chmod(f.name, 0o755)
        code, dit = self.poser(texte, vue)
        self.assertEqual((code, "GitHub a refusé" in dit["erreur"], self.commits()), (400, True, ["Les notes"]))
        self.git("remote", "set-url", "origin", f"{self.dossier}/absent")
        self.assertEqual(self.poser(texte, vue), (400, {"erreur": "GitHub ne répond pas : rien n'est parti"}))

    def test_un_projet_qui_passe_toujours_par_une_pr(self):
        vue = self.comparee("# Autre\n")
        with mock.patch.object(reglages, "TOUJOURS_PR", True):
            self.assertEqual(self.poser("# Autre\n", vue), (400, {"erreur": ecrire.TOUJOURS_PR}))
            self.assertEqual(self.lire("brute", chemin=CARBURANT)[0], 400)
            self.assertEqual(poser.pousser(vue["commit"]), "ce projet passe toujours par une PR")
        self.assertEqual(self.commits(), ["Les notes"])

    def test_un_chemin_fabrique_n_ecrit_rien(self):
        vue = self.comparee("# Autre\n")
        for ou in ({"chemin": "../x.md"}, {"chemin": "/etc/passwd"}, {"chemin": "LISEZMOI.md"}, {"chemin": "outils/pompe.py"}, {"chemin": "docs/absente.md"}, {"chemin": ["docs"]}, {"chemin": ""},
                   {"chemin": "", "dossier": "..", "titre": "x"}, {"chemin": "", "dossier": "outils", "titre": "x"}, {"chemin": "", "dossier": "docs", "titre": "../"}, {"chemin": "", "dossier": "docs", "titre": "Carburant"}):  # fmt: skip
            with self.subTest(ou=ou):
                self.assertEqual(self.poser("# Autre\n", vue, **ou)[0], 400)
                self.assertEqual(self.envoyer("comparer", texte="# Autre\n", **ou)[0], 400)
        for texte in ("", "  \n", None, 3, "a\0b", "\ud800", "x" * (ecrire.OCTETS_ECRITS + 1), self.NOTES[CARBURANT]):
            with self.subTest(texte=str(texte)[:9]):
                self.assertEqual(self.poser(texte, vue)[0], 400)
        self.assertEqual(self.commits(), ["Les notes"])

    def test_une_note_neuve_prend_un_nom_sur(self):
        vue = self.comparee("# Où ça ?\n", dossier="docs/plans", titre="../../Étage n°2 ; rm -rf $(x)")
        self.assertRegex(vue["chemin"], r"^docs/plans/[a-z0-9-]+\.md$")
        self.assertEqual((vue["geste"], vue["avant"]), ("ajoute", ""))
        code, _ = self.poser("# Où ça ?\n", vue, chemin="", dossier="docs/plans", titre="../../Étage n°2 ; rm -rf $(x)")
        self.assertEqual((code, self.sur_github(vue["chemin"])), (200, "# Où ça ?\n"))

    def test_la_forme_du_fichier_ne_change_pas(self):
        with open(f"{self.racine}/{CARBURANT}", "wb") as f:
            f.write(b"\xef\xbb\xbf# Titre\r\n\r\nUn.\r\n")
        os.chmod(f.name, 0o755)
        self.git("commit", "-qam", "Windows")
        self.envoi()
        texte = self.lire("brute", chemin=CARBURANT)[1]["texte"]
        self.assertEqual(texte, "# Titre\n\nUn.\n")
        vue = self.comparee(texte + "Deux.\n")
        self.assertEqual([x for x in vue["lignes"] if x[0]], [["+", "Deux."]])
        self.assertEqual(self.poser(texte + "Deux.\n", vue)[0], 200)
        self.assertEqual(self.sur_github(CARBURANT), "\ufeff# Titre\r\n\r\nUn.\r\nDeux.\r\n")
        self.assertTrue(self.git("--git-dir", self.github, "ls-tree", reglages.BRANCHE, CARBURANT).startswith("100755"))

    def test_un_titre_ne_commande_rien_a_github(self):
        texte = "# fixes #12 @quelqu-un [skip ci] $(touch /tmp/x)\n"
        self.assertEqual(self.poser(texte, self.comparee(texte))[0], 200)
        self.assertEqual(self.commits()[0], "Mémoire : fixes 12 quelqu-un skip ci $(touch /tmp/x)")

    def test_rien_ne_se_cache_dans_la_difference(self):
        with self.assertRaises(ValueError):
            ecrire.ouvrir("un\rcaché\ndeux\n".encode())
        vue = self.comparee(self.NOTES[CARBURANT] + "vu\rpas vu\n")
        self.assertEqual([x for x in vue["lignes"] if x[0]], [["+", "vu"], ["+", "pas vu"]])


class Trancher(AvecGitHub):
    def test_accepter_une_note_et_elle_seule(self):
        self.tache("methane", {CARBURANT: self.NOTES[CARBURANT].replace("Kérosène", "Méthane"), "docs/neuve.md": "# Neuve\n", "outils/pompe.py": "pompe = 3\n"})
        tete = self.git("rev-parse", "tache/methane")
        vue = self.lire("proposition", tache="methane", chemin=CARBURANT)[1]
        self.assertEqual(vue["empeche"], "")
        code, dit = self.envoyer("accepter", tache="methane", chemin=CARBURANT, apres=vue["apres"], commit=vue["commit"])
        self.assertEqual((code, "Méthane" in self.sur_github(CARBURANT), self.sur_github("outils/pompe.py")), (200, True, "pompe = 1\n"), dit)
        self.assertEqual((self.git("rev-parse", "tache/methane"), self.git("status", "--porcelain", ou=f"{self.taches}methane")), (tete, ""))  # la tâche n'a rien vu
        self.assertEqual([n["chemin"] for n in self.lire("propositions")[1]["taches"][0]["notes"]], ["docs/neuve.md"])
        self.assertEqual(self.lire("origine", chemin=CARBURANT)[1]["commits"][dit["commit"]]["tache"]["nom"], "methane")

    def test_les_deux_ont_change_la_note(self):
        long = "# Le carburant\n\n" + "".join(f"Ligne {n}.\n" for n in range(12))
        self.enregistrer({CARBURANT: long})
        self.envoi()
        self.tache("methane", {CARBURANT: long.replace("Ligne 1.", "Méthane.")})
        self.ailleurs({CARBURANT: long.replace("Ligne 10.", "Hydrogène.")})
        self.git("fetch", "-q", "origin")
        vue = self.lire("proposition", tache="methane", chemin=CARBURANT)[1]
        self.assertEqual(([x for x in vue["lignes"] if x[0] in ("+", "-")], vue["main_aussi"], vue["empeche"]), ([["-", "Ligne 1."], ["+", "Méthane."]], True, ""))
        self.assertEqual(self.envoyer("accepter", tache="methane", chemin=CARBURANT, apres=vue["apres"], commit=vue["commit"])[0], 200)
        self.assertEqual(self.sur_github(CARBURANT), long.replace("Ligne 1.", "Méthane.").replace("Ligne 10.", "Hydrogène."))
        self.assertEqual(self.lire("propositions")[1]["taches"], [])

    def test_ce_qui_a_change_depuis_ne_s_accepte_pas(self):
        self.tache("methane", {CARBURANT: "# Méthane\n"})
        vue = self.lire("proposition", tache="methane", chemin=CARBURANT)[1]
        self.enregistrer({CARBURANT: "# Autre chose\n"}, "Encore", ou=f"{self.taches}methane")
        demande = {"tache": "methane", "chemin": CARBURANT, "apres": vue["apres"], "commit": vue["commit"]}
        self.assertEqual((self.envoyer("accepter", **demande)[0], self.envoyer("refuser", **demande)[0]), (409, 409))
        self.assertEqual(self.commits(), ["Les notes"])

    def test_retirer(self):
        self.tache("menage", {"docs/vieux.md": None})
        vue = self.lire("proposition", tache="menage", chemin="docs/vieux.md")[1]
        self.assertEqual((vue["geste"], vue["apres"]), ("retire", ""))
        self.assertEqual(self.envoyer("accepter", tache="menage", chemin="docs/vieux.md", apres="", commit=vue["commit"])[0], 200)
        self.assertNotIn("docs/vieux.md", self.git("--git-dir", self.github, "ls-tree", "-r", "--name-only", reglages.BRANCHE))

    def test_refuser_vaut_pour_cette_version(self):
        self.tache("methane", {CARBURANT: "# Méthane\n"})
        vue = self.lire("proposition", tache="methane", chemin=CARBURANT)[1]
        demande = {"tache": "methane", "chemin": CARBURANT, "apres": vue["apres"]}
        refusee = lambda: self.lire("propositions")[1]["taches"][0]["notes"][0]["refusee"]  # noqa: E731
        self.assertEqual((self.envoyer("refuser", **demande)[0], refusee(), self.commits()), (200, True, ["Les notes"]))
        self.assertEqual((self.envoyer("refuser", annuler=True, **demande)[0], refusee()), (200, False))
        self.envoyer("refuser", **demande)
        self.enregistrer({CARBURANT: "# Méthane, mieux\n"}, "Encore", ou=f"{self.taches}methane")
        self.assertFalse(refusee())
        self.assertEqual(self.lire("index")[1]["avis"][1:], [])
        self.enregistrer({CARBURANT: "# Méthane\n"}, "La PR arrive quand même")
        self.envoi()
        self.assertIn({"chemin": CARBURANT, "genre": "refus", "apres": vue["apres"], "quoi": "methane"}, self.lire("index")[1]["avis"])
        self.envoyer("refuser", annuler=True, **demande)
        self.assertNotIn("refus", {x["genre"] for x in self.lire("index")[1]["avis"]})


class Decisions(AvecGitHub):
    def test_une_decision_devient_une_note(self):
        self.finir("tri", "Trier la liste", "On trie par date, pas par nom", "Rien en base", pr=7)
        (vue,) = self.lire("propositions")[1]["finies"]
        self.assertEqual((vue["titre"], vue["pr"], [d["texte"] for d in vue["decisions"]]), ("Trier la liste", 7, ["On trie par date, pas par nom", "Rien en base"]))
        code, prete = self.envoyer("preparer", tache="tri", points=[vue["decisions"][0]["id"]], chemin="", dossier="")
        self.assertEqual((code, prete["dossier"], "On trie par date" in prete["texte"], "Rien en base" in prete["texte"], "PR #7" in prete["texte"]), (200, "docs", True, False, True))
        self.assertEqual((self.commits(), len(self.lire("propositions")[1]["finies"])), (["Les notes"], 1))  # préparer n'écrit rien
        ou = {"dossier": prete["dossier"], "titre": prete["titre"], "texte": prete["texte"]}
        comparee = self.envoyer("comparer", **ou)[1]
        code, dit = self.envoyer("poser", commit=comparee["commit"], avant="", tache="tri", **ou)
        self.assertEqual((code, self.sur_github("docs/trier-la-liste.md"), self.lire("propositions")[1]["finies"]), (200, prete["texte"], []), dit)
        self.assertIn("Décisions de la tâche « Trier la liste », PR #7.", self.git("--git-dir", self.github, "log", "-1", "--format=%b"))
        self.assertEqual(self.lire("tache", nom="tri")[1]["notes"], [{"chemin": "docs/trier-la-liste.md", "titre": "Trier la liste", "geste": "ajoute", "presente": True}])

    def test_a_la_suite_d_une_note_ou_nulle_part(self):
        self.finir("tri", "Trier la liste", "On trie par date")
        self.finir("vide", "Rien décidé")
        (vue,) = self.lire("propositions")[1]["finies"]
        prete = self.envoyer("preparer", tache="tri", points=[vue["decisions"][0]["id"]], chemin=CARBURANT)[1]
        self.assertTrue(prete["texte"].startswith(self.NOTES[CARBURANT].rstrip() + "\n\n## Trier la liste\n\n- On trie par date\n"))
        for refusee in ({"points": []}, {"points": ["D9"]}, {"points": "D1"}, {"tache": "absente"}, {"tache": "../tri"}):
            with self.subTest(refusee=refusee):
                self.assertEqual(self.envoyer("preparer", **{"tache": "tri", "points": [vue["decisions"][0]["id"]], **refusee})[0], 400)
        self.assertEqual((self.envoyer("ecarter", tache="tri")[0], self.lire("propositions")[1]["finies"], self.commits()), (200, [], ["Les notes"]))
        self.assertEqual(len(fiche.ouverts(fiche.lire("tri"), "decision")), 1)  # elle reste dans la fiche

    def test_sans_memoire_rien_ne_se_propose(self):
        self.finir("tri", "Trier la liste", "On trie par date")
        self.enregistrer({chemin: None for chemin in self.NOTES if chemin.startswith("docs/")}, "Plus de notes")
        self.envoi()
        self.assertEqual(self.lire("propositions")[1], {"taches": [], "finies": [], "lieux": []})
        self.assertEqual(self.lire("index")[1]["epingles"], [])


class Origine(AvecGitHub):
    def pr(self, numero, branche, commit, **plus):
        return {"number": numero, "title": "Le méthane", "state": "MERGED", "headRefName": branche, "headRefOid": "", "mergeCommit": {"oid": commit}, "isCrossRepository": False, **plus}

    def test_de_la_note_a_la_pr_et_a_la_tache(self):
        self.enregistrer({CARBURANT: self.NOTES[CARBURANT] + "\nLe méthane se liquéfie.\n"}, "Le méthane (#31)")
        self.envoi()
        fusion = self.git("rev-parse", "HEAD")
        self.prs = [self.pr(31, "tache/methane", fusion)]
        self.finir("methane", "Passer au méthane", pr=31)
        vue = self.lire("origine", chemin=CARBURANT)[1]
        passage = next(x for x in vue["passages"] if "liquéfie" in x["texte"])
        self.assertEqual((passage["sha"], len(vue["passages"]), len(vue["histoire"])), (fusion, 2, 2))
        self.assertEqual(vue["commits"], {fusion: {"pr": {"numero": 31, "titre": "Le méthane"}, "tache": {"nom": "methane", "titre": "Passer au méthane", "finie": True, "branche": ""}}})
        self.assertEqual([(n["chemin"], n["geste"]) for n in self.lire("tache", nom="methane")[1]["notes"]], [(CARBURANT, "change")])

    def test_une_fusion_ordinaire_garde_les_commits_de_la_branche(self):
        self.git("checkout", "-q", "-b", "travail")
        self.enregistrer({"docs/neuve.md": "# Neuve\n"}, "Une note")
        self.git("checkout", "-q", reglages.BRANCHE)
        self.enregistrer({"outils/pompe.py": "pompe = 4\n"}, "Entre-temps")
        self.git("merge", "-q", "--no-ff", "-m", "Merge", "travail")
        self.envoi()
        self.prs = [self.pr(32, "travail", self.git("rev-parse", "HEAD"))]
        (dit,) = self.lire("origine", chemin="docs/neuve.md")[1]["commits"].values()
        self.assertEqual((dit["pr"]["numero"], dit["tache"]), (32, None))

    def test_une_tache_finie_dont_le_worktree_est_encore_la(self):
        self.tache("posee", {"docs/neuve.md": "# Neuve\n"})
        self.assertEqual(self.lire("tache", nom="posee"), (200, {"notes": []}))  # rien d'elle n'est encore arrivé
        self.enregistrer({"docs/neuve.md": "# Neuve\n"}, "Posé d'un geste")
        os.makedirs(reglages.REGISTRE, exist_ok=True)
        with open(f"{reglages.REGISTRE}/posee.json", "w", encoding="utf-8") as f:
            json.dump({"nom": "posee", "posee": {"commit": self.git("rev-parse", "HEAD")}}, f)
        self.tache("fusionnee", {"outils/pompe.py": "pompe = 5\n"})
        self.enregistrer({CARBURANT: "# Méthane\n"}, "Le méthane (#33)")
        self.envoi()
        self.prs = [self.pr(33, "tache/fusionnee", self.git("rev-parse", "HEAD")), self.pr(34, "tache/fusionnee", "", state="OPEN")]
        self.assertEqual([[(n["chemin"], n["geste"]) for n in self.lire("tache", nom=nom)[1]["notes"]] for nom in ("posee", "fusionnee")], [[("docs/neuve.md", "ajoute")], [(CARBURANT, "change")]])

    def test_une_tache_inconnue_ou_sans_note(self):
        self.finir("ailleurs", "Autre chose", pr=99)
        self.assertEqual((self.lire("tache", nom="ailleurs"), self.lire("tache", nom="../x")[0], self.lire("tache")[0]), ((200, {"notes": []}), 404, 404))


class Corriger(AvecGitHub):
    def test_la_correction_se_montre_puis_se_confirme(self):
        self.assertEqual(self.lire("correction", chemin=FUSEE)[0], 404)  # la PR n'est pas fusionnée : rien à corriger
        self.prs = [{"number": 12, "state": "MERGED", "title": "Le moteur", "headRefName": "moteur"}]
        vue = self.lire("correction", chemin=FUSEE)[1]
        self.assertEqual(([x for x in vue["lignes"] if x[0] in ("+", "-")], vue["prs"]), ([["-", "La PR #12 est encore en brouillon."], ["+", "La PR #12 est fusionnée."]], [12]))
        demande = {"chemin": FUSEE, "commit": vue["commit"], "avant": vue["avant"]}
        self.assertEqual([self.envoyer("corriger", prs=prs, **demande)[0] for prs in ([], "12", [True], [12, 13])], [400, 400, 400, 409])
        self.assertEqual(self.envoyer("corriger", prs=[12], **demande)[0], 200)
        self.assertEqual((self.sur_github(FUSEE), self.lire("index")[1]["prs"]), (self.NOTES[FUSEE].replace("encore en brouillon", "fusionnée"), []))

    def test_github_muet_ne_corrige_rien(self):
        self.prs = None
        self.assertEqual(self.lire("correction", chemin=FUSEE)[0], 400)


class Epingler(AvecGitHub):
    def test_epingler_dit_ce_qui_est_transmis(self):
        self.assertEqual(self.lire("transmis")[1]["texte"], "")
        self.assertEqual(self.envoyer("epingler", chemin=CARBURANT, voulu=True), (200, {"epingles": [CARBURANT]}))
        vue = self.lire("transmis")[1]
        self.assertEqual([(x["chemin"], x["etat"]) for x in vue["notes"]], [(CARBURANT, "entiere")])
        self.assertIn("Kérosène", vue["texte"])
        self.assertEqual([self.envoyer("epingler", chemin=chemin, voulu=True)[0] for chemin in ("../x.md", "outils/pompe.py", "", None)], [400] * 4)
        self.assertEqual(self.envoyer("epingler", chemin=CARBURANT, voulu=False)[1], {"epingles": []})

    def test_a_l_essai_rien_ne_se_garde(self):
        with mock.patch.object(reglages, "ESSAI", True):
            self.assertEqual(self.envoyer("epingler", chemin=CARBURANT, voulu=True)[0], 400)
        self.assertEqual((etat.lire("epingles", list), index.courant().commit), ([], self.git("rev-parse", "HEAD")))
        self.assertEqual(commun.lire_json(f"{reglages.STATE}/memoire.json"), {})
