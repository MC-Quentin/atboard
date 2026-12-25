"""« Mettre à jour » par une PR, quand le dépôt du projet fixe la version de l'outil. Git est vrai, entre un « GitHub » et un dépôt inventés
le temps de l'essai ; ce que répond l'API de GitHub est faux. Rien n'est installé, aucune PR n'est ouverte.

    python3 -m unittest tests.test_maj_par_pr
"""

import json
import os
import re
import subprocess
import unittest
from unittest import mock

from atboard.outil import fixee, nouveaute, version
from atboard.socle import cache, commun, depot, reglages
from atboard.taches import depart, registre
from atboard.versions import echanges, maj_par_pr, parametres
from tests import test_page, test_sans_pr

V1, V2, V3, ENTRE = "1" * 40, "2" * 40, "3" * 40, "e" * 40
FICHIER = "outil/version"
TEXTE = f"# d'où vient l'outil\r\n\r\nhttps://github.com/exemple/atboard.git\r\n  {V1}\t\n# fin, sans retour à la ligne".encode()
ROUGE = [{"name": "Vérifications", "conclusion": "FAILURE", "detailsUrl": "https://ci.example.org/1"}]
VERTE = [{"name": nom, "conclusion": "SUCCESS"} for nom in ("Vérifications", "Tests et construction")]


class Fichier(unittest.TestCase):
    """Le fichier du projet : une adresse, un commit, des commentaires, et rien d'autre."""

    def setUp(self):
        for nom, valeur in (("OUTIL_INSTALLE", re.compile("^outil/")), ("OUTIL_FICHIER_VERSION", FICHIER)):
            p = mock.patch.object(reglages, nom, valeur)
            p.start()
            self.addCleanup(p.stop)

    def test_seul_le_commit_change_a_l_octet_pres(self):
        self.assertEqual(fixee.lire(TEXTE), ("exemple/atboard", V1))
        self.assertEqual(fixee.remplacer(TEXTE, V2), TEXTE.replace(V1.encode(), V2.encode()))
        for adresse in ("git@github.com:exemple/atboard", "ssh://git@github.com/exemple/atboard.git", "https://github.com/exemple/atboard/"):
            self.assertEqual(fixee.lire(f"{adresse}\n{V1}\n".encode()), ("exemple/atboard", V1), adresse)
        meme = f"# avant : {V1}\nhttps://github.com/exemple/atboard\n{V1}\n".encode()  # le même commit, cité dans un commentaire
        self.assertEqual(fixee.remplacer(meme, V2), f"# avant : {V1}\nhttps://github.com/exemple/atboard\n{V2}\n".encode())

    def test_un_fichier_mal_forme_se_refuse(self):
        adresse = "https://github.com/exemple/atboard"
        for texte in ("", "# rien\n", f"{V1}\n", f"{adresse}\n", f"{V1}\n{adresse}\n", f"{adresse}\n{V1[:39]}\n", f"{adresse}\n{V1}0\n", f"{adresse}\n{'A' * 40}\n", f"{adresse}\n{V1}\n{V2}\n",
                      f"{adresse}\n{V1} # note\n", f"https://example.org/exemple/atboard\n{V1}\n", f"{adresse}\nversion = {V1}\n", f"{adresse}/tree/main\n{V1}\n"):  # fmt: skip
            with self.assertRaisesRegex(fixee.Refus, "mal formé"):
                fixee.lire(texte.encode())
        for commit in (V2[:12], "v0.2.0", V2.upper().replace("2", "B")):
            with self.assertRaises(fixee.Refus):
                fixee.remplacer(TEXTE, commit)

    def test_le_chemin_reste_dans_le_depot_et_parmi_ceux_qui_s_installent(self):
        for chemin, dit in (("/etc/passwd", "fichier du dépôt"), ("outil/../secret", "fichier du dépôt"), ("-x", "fichier du dépôt"), ("outil//x", "fichier du dépôt"), ("docs/version", "n'installerait rien")):
            with mock.patch.object(reglages, "OUTIL_FICHIER_VERSION", chemin), self.assertRaisesRegex(fixee.Refus, dit):
                fixee.chemin()
        for change in ({"OUTIL_FICHIER_VERSION": ""}, {"OUTIL_INSTALLE": None}):
            with mock.patch.multiple(reglages, **change):
                self.assertFalse(fixee.reglee())


class ParPR(test_sans_pr.SansPR):
    def setUp(self):
        super().setUp()
        cache.vider()
        self.addCleanup(cache.vider)
        self.etiquettes, self.notes = {"v0.2.0": V2, "v0.1.0": V1}, {"v0.2.0": "- Trier par date (#12)"}
        self.etiquette, self.muet, self.posee, self.demandes, self.panne = {}, False, V1, [], None
        for nom, valeur in (("STATE", f"{self.tmp}/etat"), ("INSTALLE", True), ("ESSAI", False), ("OUTIL_INSTALLE", re.compile("^outil/")), ("OUTIL_FICHIER_VERSION", FICHIER),
                            ("OUTIL_DEPOT", "Exemple/atboard"), ("DEPOT_GITHUB", "exemple/projet"), ("CONTROLE", ()), ("TOUJOURS_PR", False)):  # fmt: skip
            self.remplacer(reglages, nom, valeur)
        self.remplacer(nouveaute, "posee", lambda: {"depot": "exemple/atboard", "commit": self.posee, "version": "0.1.0", "t": 5})
        self.remplacer(nouveaute, "services", lambda: [])
        self.remplacer(version, "constater", lambda: {"etat": "attente", "raison": None})
        self.remplacer(commun, "dire", lambda *_: None)
        self.remplacer(depot, "gh", self.gh)
        self.remplacer(maj_par_pr, "_github", self.api)
        self.fixer(TEXTE)

    def fixer(self, contenu, cwd=None, message="fixe la version"):
        os.makedirs(f"{cwd or self.main}/outil", exist_ok=True)
        with open(f"{cwd or self.main}/{FICHIER}", "wb") as f:
            f.write(contenu)
        self.git("add", "-A", cwd=cwd)
        self.git("commit", "-q", "-m", message, cwd=cwd)
        self.git("push", "-q", "origin", "HEAD", cwd=cwd)
        return self.git("rev-parse", "HEAD", cwd=cwd)

    def gh(self, *args, **_):
        """Ce que l'API dit du dépôt de l'outil, une fois passé par `--jq`."""
        route = args[1].removeprefix("repos/Exemple/atboard").partition("?")[0]
        if self.muet:
            return None
        if route == "/tags":
            return [{"nom": nom, "commit": commit} for nom, commit in self.etiquettes.items()]
        if route == "/releases":
            return [{"nom": nom, "date": 9, "notes": notes} for nom, notes in self.notes.items()]
        if route.startswith("/commits/tags/"):
            nom = route.removeprefix("/commits/tags/")
            return {"commit": self.etiquette.get(nom) or self.etiquettes.get(nom)}
        de, a = route.removeprefix("/compare/").split("...")
        ordre = [V1, ENTRE, V2, V3]
        return {"nombre": max(0, ordre.index(self.etiquettes[a]) - ordre.index(de)), "tete": "", "sujets": []}

    def api(self, methode, adresse, **champs):
        """Ouvrir une PR, ou changer son texte."""
        self.demandes.append((methode, adresse, champs))
        if self.panne:
            raise RuntimeError(self.panne)
        if methode == "POST":
            self.prs.insert(0, self.pr(20 + len(self.prs), champs["head"], title=champs["title"], baseRefName=champs["base"]))
        else:
            next(x for x in self.prs if adresse.endswith(f"/{x['number']}")).update(title=champs["title"])

    def pr(self, numero, branche, **plus):
        return {"number": numero, "headRefName": branche, "headRefOid": self.distante(branche), "state": "OPEN", "title": "x", "isDraft": False, "baseRefName": "main", "url": f"https://github.com/exemple/projet/pull/{numero}",
                "mergeable": "MERGEABLE", "statusCheckRollup": [], **plus}  # fmt: skip

    def distante(self, branche):
        return self.git("--git-dir", f"{self.tmp}/github", "rev-parse", f"refs/heads/{branche}")

    def branches(self):
        return self.git("--git-dir", f"{self.tmp}/github", "for-each-ref", "--format=%(refname:short)", "refs/heads").split()

    def suivre(self):
        """GitHub montre la tête d'aujourd'hui de chaque PR."""
        for pr in self.prs:
            pr["headRefOid"] = self.distante(pr["headRefName"])

    def toucher(self, numero="0.2.0", commit=V2):
        return parametres.mettre_a_jour({"version": numero, "commit": commit})

    def dit(self):
        return parametres.outil()["par_pr"]

    def paraitre(self):
        """La 0.3.0 sort."""
        self.etiquettes = {"v0.3.0": V3, **self.etiquettes}
        self.notes["v0.3.0"] = "- Plus neuf (#30)"


class Preparer(ParPR):
    def test_une_pr_qui_ne_change_que_le_commit_fixe(self):
        avant = self.distante("main")
        self.assertIsNone(self.toucher())
        self.assertEqual((self.distante("main"), self.branches()), (avant, ["main", "mise-a-jour-atboard-0.2.0"]))
        tete = self.distante("mise-a-jour-atboard-0.2.0")
        self.assertEqual((self.git("rev-parse", f"{tete}^"), self.git("diff", "--name-only", avant, tete)), (avant, FICHIER))
        self.assertEqual(fixee.fichier(tete), ("100644", TEXTE.replace(V1.encode(), V2.encode())))
        self.assertEqual((self.git("status", "--porcelain"), self.git("rev-parse", "HEAD"), self.git("branch", "--show-current")), ("", avant, "main"))  # aucun dossier de travail n'a bougé
        (methode, adresse, champs), = self.demandes
        self.assertEqual((methode, adresse, champs["title"], champs["head"], champs["base"]), ("POST", "repos/exemple/projet/pulls", "Mettre à jour Atboard : 0.2.0", "mise-a-jour-atboard-0.2.0", "main"))
        for attendu in ("de la 0.1.0 à la 0.2.0", V1, V2, "### 0.2.0", "- Trier par date ([#12](https://redirect.github.com/Exemple/atboard/pull/12))"):
            self.assertIn(attendu, champs["body"])
        self.assertNotIn("### 0.1.0", champs["body"])  # déjà en service

    def test_elle_vise_la_branche_principale_que_disent_les_reglages(self):
        self.git("branch", "-q", "-m", "main", "trunk")
        self.git("push", "-q", "origin", "trunk")
        self.git("--git-dir", f"{self.tmp}/github", "symbolic-ref", "HEAD", "refs/heads/trunk")  # sa branche par défaut : l'autre peut partir
        self.git("push", "-q", "origin", ":main")
        self.remplacer(reglages, "BRANCHE", "trunk")
        self.remplacer(reglages, "ORIGINE", "origin/trunk")
        self.assertEqual((self.dit()["etat"], self.dit()["fixee"]), ("possible", "0.1.0"))
        self.assertIsNone(self.toucher())
        self.assertEqual((self.demandes[-1][2]["base"], self.branches()), ("trunk", ["mise-a-jour-atboard-0.2.0", "trunk"]))
        self.prs[0].update(statusCheckRollup=VERTE, mergeable="CONFLICTING")
        vu, ouverte = self.dit(), {"pr": self.prs[0], "version": "0.2.0"}
        self.assertEqual((vu["pr"]["numero"], vu["raison"]), (20, "sa branche est en conflit avec trunk"))
        consigne = maj_par_pr._consigne(ouverte, vu["raison"])
        self.assertTrue("`origin/trunk` à intégrer" in consigne and "jamais sur trunk" in consigne and "main" not in consigne.split())
        self.prs[0]["baseRefName"] = "main"  # une branche comme une autre, ici
        self.assertEqual(self.dit()["etat"], "possible")

    def test_un_second_toucher_y_mene(self):
        self.assertIsNone(self.toucher())
        tete = self.distante("mise-a-jour-atboard-0.2.0")
        self.assertIsNone(self.toucher())
        self.assertEqual((len(self.demandes), len(self.prs), self.distante("mise-a-jour-atboard-0.2.0")), (1, 1, tete))
        self.assertEqual(self.dit()["pr"]["numero"], 20)

    def test_deux_touchers_en_meme_temps_n_en_font_qu_une(self):
        with maj_par_pr.GESTE.tenir():
            maj_par_pr.GESTE.noter("en_cours", "0.2.0")
            self.assertIsNone(self.toucher())  # la page suit le premier
            self.assertEqual((self.dit()["etat"], parametres.outil()["versions"]), ("preparation", None))
        self.assertEqual((self.demandes, self.branches()), ([], ["main"]))

    def test_une_version_plus_recente_reprend_la_meme_pr(self):
        self.toucher()
        premier = self.distante("mise-a-jour-atboard-0.2.0")
        self.paraitre()
        vu = self.dit()
        self.assertEqual((vu["version"], vu["pr"]["version"], vu["pr"]["notre"]), ("0.3.0", "0.2.0", True))
        self.assertIsNone(self.toucher("0.3.0", V3))
        self.suivre()
        tete = self.distante("mise-a-jour-atboard-0.2.0")
        self.assertEqual((len(self.prs), self.branches(), self.git("rev-parse", f"{tete}^")), (1, ["main", "mise-a-jour-atboard-0.2.0"], premier))  # un commit de plus, rien de forcé
        self.assertIn(V3.encode(), fixee.fichier(tete)[1])
        methode, adresse, champs = self.demandes[-1]
        self.assertEqual((methode, adresse, champs["title"]), ("PATCH", "repos/exemple/projet/pulls/20", "Mettre à jour Atboard : 0.3.0"))
        self.assertLess(champs["body"].index("### 0.3.0"), champs["body"].index("### 0.2.0"))  # toutes celles que main n'a pas
        self.assertEqual(self.dit()["pr"]["version"], "0.3.0")

    def test_un_commit_arrive_sur_la_pr_n_est_jamais_ecrase(self):
        self.toucher()
        self.paraitre()
        self.git("fetch", "-q", "origin")
        self.git("worktree", "add", "-q", "--detach", f"{self.tmp}/agent", "origin/mise-a-jour-atboard-0.2.0")
        sien = self.commit("corrige", {"b.txt": "b\n"}, cwd=f"{self.tmp}/agent")
        self.git("push", "-q", "origin", "HEAD:refs/heads/mise-a-jour-atboard-0.2.0", cwd=f"{self.tmp}/agent")
        self.assertIn("git push", self.toucher("0.3.0", V3))  # GitHub montrait encore l'ancienne tête
        self.assertEqual(self.distante("mise-a-jour-atboard-0.2.0"), sien)
        self.suivre()
        self.assertIsNone(self.toucher("0.3.0", V3))
        self.assertEqual(self.git("rev-parse", f"{self.distante('mise-a-jour-atboard-0.2.0')}^"), sien)

    def test_une_pr_fermee_en_laisse_ouvrir_une_autre(self):
        self.toucher()
        self.prs[0]["state"] = "CLOSED"
        self.assertEqual(self.dit()["etat"], "possible")
        self.assertIsNone(self.toucher())
        self.assertEqual((self.demandes[-1][2]["head"], len(self.prs)), ("mise-a-jour-atboard-0.2.0-2", 2))

    def test_une_branche_restee_sans_pr_est_reprise(self):
        self.panne = "GitHub refuse la PR : HTTP 502"
        self.assertIn("HTTP 502", self.toucher())
        tete, vu = self.distante("mise-a-jour-atboard-0.2.0"), self.dit()
        self.assertEqual((vu["etat"], vu["raison"]), ("possible", "GitHub refuse la PR : HTTP 502"))
        self.panne = None
        self.assertIsNone(self.toucher())
        self.assertEqual((self.branches(), self.prs[0]["headRefOid"]), (["main", "mise-a-jour-atboard-0.2.0"], tete))

    def test_celle_qu_un_autre_a_ouverte_se_montre_et_ne_se_touche_pas(self):
        path = self.tache("outil")
        tete = self.fixer(TEXTE.replace(V1.encode(), V2.encode()), cwd=path)
        self.prs = [self.pr(7, "tache/outil")]
        self.assertIsNone(self.toucher())
        vu = self.dit()
        self.assertEqual((vu["pr"]["numero"], vu["pr"]["notre"], vu["tache"]["nom"]), (7, False, "outil"))
        self.paraitre()
        self.assertIn("la PR #7, que l'outil n'a pas ouverte, met à jour vers la 0.2.0", self.toucher("0.3.0", V3))
        self.assertEqual((self.demandes, self.distante("tache/outil")), ([], tete))

    def test_les_pr_qui_ne_sont_pas_une_mise_a_jour_ne_comptent_pas(self):
        self.fixer(TEXTE + b" !", cwd=self.tache("commentaire"))  # le même fichier, le même commit
        self.fixer(TEXTE.replace(V1.encode(), V2.encode()), cwd=self.tache("fork"))
        self.fixer(TEXTE.replace(V1.encode(), V2.encode()), cwd=self.tache("ailleurs"))
        self.prs = [self.pr(7, "tache/commentaire"), self.pr(8, "tache/fork", isCrossRepository=True), self.pr(9, "tache/ailleurs", baseRefName="autre")]
        self.assertEqual(self.dit()["etat"], "possible")

    def test_un_commit_qui_n_est_pas_celui_de_l_etiquette_ne_part_pas(self):
        self.assertIn("ne mène pas au commit", self.toucher(commit=V3))  # la page en montrait un autre
        self.etiquette = {"v0.2.0": V3}  # l'étiquette, redemandée, a changé
        self.assertIn("ne mène pas au commit", self.toucher())
        for mauvais in (V2[:12], "", "v0.2.0", V2 + "\n"):
            self.assertIn("demande invalide", self.toucher(commit=mauvais))
        for mauvais in ("", "0.2", "../x", "0.2.0-rc1"):
            self.assertIn("demande invalide", self.toucher(mauvais))
        self.assertEqual((self.demandes, self.branches()), ([], ["main"]))

    def test_ce_qui_se_refuse_ne_pousse_rien(self):
        self.assertIn("plus la dernière", self.toucher("0.1.0", V1))
        self.muet = True
        self.assertIn("GitHub ne répond pas", self.toucher())
        self.muet, self.prs = False, None
        self.assertIn("GitHub ne répond pas", self.toucher())
        self.prs = []
        self.remplacer(reglages, "CONTROLE", ("false",))
        self.assertIn("contrôle du projet refuse", self.toucher())
        self.remplacer(reglages, "CONTROLE", ())
        self.fixer(b"https://github.com/exemple/autre\n" + V1.encode())
        self.assertIn("nomme le dépôt exemple/autre", self.toucher())
        self.assertEqual(self.dit()["etat"], "refus")
        self.fixer(b"version = 0.1.0\n")
        self.assertIn("mal formé", self.toucher())
        vu = self.dit()
        self.assertEqual((vu["etat"], "mal formé" in vu["raison"]), ("refus", True))
        self.git("rm", "-q", FICHIER)
        self.commit("sans fichier", {"b.txt": "b\n"})
        self.git("push", "-q", "origin", "main")
        self.assertIn("n'est pas un fichier", self.toucher())
        os.makedirs(f"{self.main}/outil", exist_ok=True)
        os.symlink("/etc/passwd", f"{self.main}/{FICHIER}")
        self.commit("un lien", {"b.txt": "c\n"})
        self.git("push", "-q", "origin", "main")
        self.assertIn("n'est pas un fichier", self.toucher())
        self.assertEqual((self.demandes, self.branches()), ([], ["main"]))

    def test_a_l_essai_ou_sans_le_reglage_rien_ne_change(self):
        for change in ({"ESSAI": True}, {"INSTALLE": False}):
            with mock.patch.multiple(reglages, **change):
                self.assertIn("à l'essai", self.toucher())
                self.assertIn("à l'essai", maj_par_pr.confier({"pr": 20})[1])
        with mock.patch.object(reglages, "OUTIL_FICHIER_VERSION", ""):
            self.assertEqual(self.toucher(), "la version est fixée par le dépôt du projet : c'est là qu'elle se change")
            self.assertIsNone(self.dit())
            self.assertIn("aucun réglage", maj_par_pr.confier({"pr": 20})[1])
        self.assertEqual((self.demandes, self.branches()), ([], ["main"]))

    def test_un_commit_entre_deux_versions_sait_lesquelles_il_n_a_pas(self):
        self.fixer(TEXTE.replace(V1.encode(), ENTRE.encode()))
        self.paraitre()
        self.assertEqual((self.dit()["fixee"], self.dit()["etat"]), (ENTRE[:8], "possible"))
        self.assertIsNone(self.toucher("0.3.0", V3))
        corps = self.demandes[-1][2]["body"]
        self.assertEqual(re.findall(r"^### (.*)$", corps, re.M), ["0.3.0", "0.2.0"])

    def test_les_notes_de_l_outil_ne_touchent_pas_aux_tickets_du_projet(self):
        self.notes["v0.2.0"] = "- Trier (#12)\n\nFixes #4, merci @ada ; voir autre/depot#9 et https://github.com/exemple/atboard/issues/5 &#39;"
        self.toucher()
        corps = self.demandes[-1][2]["body"]
        self.assertIn("Fixes [#4](https://redirect.github.com/Exemple/atboard/issues/4), merci @\u200bada ; voir autre/depot#\u200b9 et https://redirect.github.com/exemple/atboard/issues/5 &#39;", corps)
        self.assertNotIn("https://github.com/", corps)

    def test_un_texte_trop_long_pour_github_s_arrete_a_une_version_entiere(self):
        self.paraitre()
        self.notes["v0.2.0"] = "x" * 19000
        with mock.patch.object(maj_par_pr, "CORPS", 5000):
            self.toucher("0.3.0", V3)
        corps = self.demandes[-1][2]["body"]
        self.assertLess(len(corps), 5000)
        self.assertIn("Et 1 version(s) de plus", corps)


class OuOnEnEst(ParPR):
    def test_de_possible_a_en_service(self):
        vu = self.dit()
        self.assertEqual((vu["etat"], vu["version"], vu["commit"], vu["fixee"], vu["pr"], vu["installation"]), ("possible", "0.2.0", V2, "0.1.0", None, None))
        self.toucher()
        pr = self.prs[0]
        for change, attendu, raison in (({}, "tests", None), ({"statusCheckRollup": [{"name": "Vérifications", "status": "IN_PROGRESS"}]}, "tests", None), ({"statusCheckRollup": VERTE}, "prete", None),
                                        ({"isDraft": True}, "brouillon", None), ({"isDraft": False, "statusCheckRollup": ROUGE}, "echec", "la CI échoue : Vérifications"),
                                        ({"statusCheckRollup": VERTE, "mergeable": "CONFLICTING"}, "echec", "en conflit avec main")):  # fmt: skip
            pr.update(change)
            vu = self.dit()
            self.assertEqual((vu["etat"], vu["pr"]["numero"], vu["pr"]["branche"]), (attendu, 20, "mise-a-jour-atboard-0.2.0"))
            self.assertIn(raison, vu["raison"]) if raison else self.assertIsNone(vu["raison"])
        # Fusionnée : main fixe la 0.2.0, et c'est toujours la 0.1.0 qui tourne.
        self.git("fetch", "-q", "origin")
        self.git("merge", "-q", "--ff-only", "origin/mise-a-jour-atboard-0.2.0")
        self.git("push", "-q", "origin", "main")
        pr["state"] = "MERGED"
        vu = self.dit()
        self.assertEqual((vu["etat"], vu["fixee"], vu["pr"], vu["installation"]), ("a_jour", "0.2.0", None, {"etat": "attente", "raison": None}))
        self.remplacer(version, "constater", lambda: {"etat": "echec", "raison": "nginx refuse"})
        self.assertEqual(self.dit()["installation"], {"etat": "echec", "raison": "nginx refuse"})
        self.paraitre()  # une autre sort avant l'installation : les deux se disent
        self.assertEqual((self.dit()["etat"], self.dit()["installation"]["etat"]), ("possible", "echec"))
        self.posee = V2
        self.assertIsNone(self.dit()["installation"])

    def test_un_fichier_abime_dans_la_pr_se_dit(self):
        self.toucher()
        self.git("fetch", "-q", "origin")
        self.git("worktree", "add", "-q", "--detach", f"{self.tmp}/agent", "origin/mise-a-jour-atboard-0.2.0")
        self.commit("abîme", {FICHIER: "rien\n"}, cwd=f"{self.tmp}/agent")
        self.git("push", "-q", "origin", "HEAD:refs/heads/mise-a-jour-atboard-0.2.0", cwd=f"{self.tmp}/agent")
        self.suivre()
        self.assertEqual((self.dit()["etat"], "mal formé" in self.dit()["raison"]), ("echec", True))

    def test_un_silence_de_github_ne_se_retient_pas(self):
        self.fixer(TEXTE.replace(V1.encode(), ENTRE.encode()))
        publiees = nouveaute.versions()
        self.muet = True
        self.assertEqual((maj_par_pr.constater(publiees)["etat"], maj_par_pr.constater(None)["etat"]), ("inconnu", "inconnu"))
        self.muet = False
        self.assertEqual(maj_par_pr.constater(publiees)["etat"], "possible")
        self.prs = None
        self.assertEqual(self.dit()["etat"], "inconnu")

    def test_une_preparation_coupee_en_route_se_relance(self):
        commun.ecrire_json(f"{reglages.STATE}/mise-a-jour-par-pr.json", {"etat": "en_cours", "version": "0.2.0", "t": 5})  # le service a redémarré
        vu = self.dit()
        self.assertEqual((vu["etat"], vu["raison"]), ("possible", "le geste s'est interrompu : relance-le"))
        self.assertIsNone(self.toucher())
        self.assertEqual(self.dit()["etat"], "tests")


class Confier(ParPR):
    def setUp(self):
        super().setUp()
        self.partis = []
        self.remplacer(echanges, "launch_task", self.lancer)
        self.toucher()

    def lancer(self, consigne, compte, titre="", cle="", **_):
        self.partis.append((consigne, compte, titre, cle))
        self.tache("corrige", titre)
        depart.ouvrir("corrige", cle)
        return {"tache": "corrige", "titre": titre}, None

    def test_un_agent_corrige_dans_cette_pr_et_un_seul(self):
        self.assertIn("plus en échec", maj_par_pr.confier({"pr": 20})[1])
        self.prs[0]["statusCheckRollup"] = ROUGE
        self.assertIn("plus celle de la mise à jour", maj_par_pr.confier({"pr": 21})[1])
        attendu = {"tache": "corrige", "titre": "Corriger la mise à jour d'Atboard (PR #20)"}
        self.assertEqual(maj_par_pr.confier({"pr": 20}), (attendu, None))
        (consigne, compte, titre, _), = self.partis
        self.assertEqual(compte, reglages.COMPTE_DEFAUT)
        for mot in ("la version 0.2.0", "la CI échoue : Vérifications", "rejoindre 20`", "git push origin HEAD:mise-a-jour-atboard-0.2.0", "jamais sur main", FICHIER, "pr-attendre 20"):
            self.assertIn(mot, consigne)
        self.assertEqual(maj_par_pr.confier({"pr": 20}), (attendu, None))  # second toucher : la tâche qui part
        self.assertEqual((len(self.partis), self.dit()["tache"]), (1, {"nom": "corrige", "titre": titre, "branche": "tache/corrige"}))

    def test_elle_se_reconnait_une_fois_la_pr_rejointe(self):
        self.prs[0]["statusCheckRollup"] = ROUGE
        self.tache("ailleurs")
        registre.reg_write("ailleurs", {"rejointe": {"numero": 20, "branche": "mise-a-jour-atboard-0.2.0"}})
        self.assertEqual((self.dit()["tache"]["nom"], self.dit()["etat"]), ("ailleurs", "echec"))
        self.assertEqual((maj_par_pr.confier({"pr": 20})[0]["tache"], self.partis), ("ailleurs", []))


class Commande(unittest.TestCase):
    def test_ce_que_recoit_gh(self):
        fait = mock.Mock(returncode=0, stdout="{}", stderr="")
        with mock.patch.object(subprocess, "run", return_value=fait) as run:
            maj_par_pr._github("POST", "repos/exemple/projet/pulls", title="--x", body="@fichier")
            self.assertEqual(run.call_args.args[0], ["gh", "api", "-X", "POST", "repos/exemple/projet/pulls", "--input", "-"])
            self.assertEqual(json.loads(run.call_args.kwargs["input"]), {"title": "--x", "body": "@fichier"})  # rien de tout cela n'est une option
            fait.returncode, fait.stderr = 1, "HTTP 422: Validation Failed"
            with self.assertRaisesRegex(RuntimeError, "HTTP 422"):
                maj_par_pr._github("PATCH", "repos/exemple/projet/pulls/1", title="x")


class Routes(test_page.AvecService):
    def test_au_proprietaire_seul(self):
        recus = []
        with mock.patch.object(maj_par_pr, "confier", side_effect=lambda data: (recus.append(data), ({"tache": "corrige", "titre": "Corriger"}, None) if data.get("pr") == 20 else (None, "plus en échec"))[1]), \
                mock.patch.object(parametres, "mettre_a_jour", side_effect=recus.append):  # fmt: skip
            for route in ("mettre-a-jour", "corriger-mise-a-jour"):
                self.assertEqual(self.post(route, {"pr": 20}, "autre-admis-0123456789"), 403, route)
                self.assertEqual(self.post(route, {"pr": 20}, origin="https://ailleurs.example.org"), 403, route)
            self.assertEqual(recus, [])
            dire = lambda **corps: self.ask("POST", "corriger-mise-a-jour", body=json.dumps(corps), Origin=reglages.ORIGIN)  # noqa: E731
            self.assertEqual((dire(pr=20), dire(pr=3)), ((202, {"etat": "lancee", "tache": "corrige", "titre": "Corriger"}), (400, {"erreur": "plus en échec"})))


if __name__ == "__main__":
    unittest.main()
