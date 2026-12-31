"""Une PR s'essaie en brouillon, se valide, puis sa CI passe une fois (`[pr] validation` : pr/validation.py, pr/pousser.py, versions/valider.py).

Rien ne va sur GitHub : `gh` est remplacé, et les poussées des tests vont dans un dépôt du dossier du test."""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from atboard.discord import annonces, niveaux, point
from atboard.pr import annoncer, attendre, bilan, decider, github, pousser, regles, rendu, suivi, validation
from atboard.relecture import demandes
from atboard.socle import cache, commun, depot, reglages
from atboard.taches import lancement
from atboard.versions import donnees, gardees, valider
from installation import crochets
from tests import test_historique
from tests.aides import REQUIS, TETE, check, pr
from tests.faux_discord import AvecFaux
from tests.test_decider import VERTE, Etat
from tests.test_page import AvecService
from tests.test_pr import P, T, regler
from tests.test_rendu import Depot

SUITE = "b" * 40
GITHUB = f"https://github.com/{reglages.DEPOT_GITHUB}.git"  # l'adresse que git donne à son crochet
BROUILLON = {**VERTE, "isDraft": True, "statusCheckRollup": []}


def dit(fonction, *args):
    """(ce que rend la fonction ou son code de sortie, ce qu'elle a écrit)."""
    sortie = io.StringIO()
    with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(sortie):
        try:
            rendu_ = fonction(*args)
        except SystemExit as exc:
            rendu_ = exc.code
    return rendu_, sortie.getvalue()


class Fini(Etat):
    """Une tâche « tri » et son brouillon : l'agent s'est arrêté, tout est commité et poussé."""

    def setUp(self):
        super().setUp()
        self.reste = []
        regler(self, VALIDATION=True, STATE=os.path.dirname(reglages.SUIVI))
        for objet, nom, valeur in ((depot, "dirty_files", lambda _: self.reste), (commun, "dire", self.dit.append)):
            patch = mock.patch.object(objet, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)

    def pourquoi(self, **plus):
        return decider.pas_a_essayer(pr(**{**BROUILLON, **plus}), decider.taches())


class AEssayer(Fini):
    def test_un_brouillon_dont_le_travail_est_fini(self):
        self.assertIsNone(self.pourquoi())
        self.assertIsNone(self.pourquoi(labels=[], mergeable="CONFLICTING"))  # ni le risque, que la CI posera peut-être, ni un conflit
        for plus in ({"isDraft": False}, {"state": "CLOSED"}, {"isCrossRepository": True}, {"baseRefName": "autre"}, {"headRefName": "tache/ailleurs"}):
            self.assertTrue(self.pourquoi(**plus), plus)

    def test_pas_un_brouillon_encore_en_travail(self):
        for change in ({"etat": "travaille"}, {"detail": "autorisation"}, {"detail": "arriere_plan"}):
            with mock.patch.dict(self.vue, change):
                self.assertEqual(self.pourquoi(), "l'agent y travaille encore", change)
        with mock.patch.object(decider, "_non_pousses", lambda *_: 2):
            self.assertIn("pas poussés", self.pourquoi())
        self.reste = [" M app/x.ts"]
        with mock.patch.object(decider.os.path, "isdir", lambda _: True):
            self.assertIn("pas commitées", self.pourquoi())
        self.assertIsNone(self.pourquoi())  # le dossier a disparu, git le nomme encore : plus rien n'y attend

    def test_ni_quand_son_seuil_de_depense_l_a_arrete(self):
        """Son tour a été coupé, pas fini : ce qu'il a poussé ne s'essaie pas encore, et un échec de CI ne le relance pas."""
        with mock.patch.object(decider.seuils, "arret_de", lambda nom: {"etat": "arrete"} if nom == "tri" else None):
            self.assertIn("seuil de dépense", self.pourquoi())

    def test_ni_tant_qu_une_autre_tache_y_contribue(self):
        commun.ecrire_json(f"{reglages.REGISTRE}/aide.json", {"rejointe": {"numero": 7}})
        siennes = [*decider.taches(), ("aide", "tache/aide", True, {**self.vue, "etat": "travaille"})]
        self.assertEqual(decider.pas_a_essayer(pr(**BROUILLON), siennes), "l'agent y travaille encore")
        commun.ecrire_json(f"{reglages.REGISTRE}/aide.json", {"rejointe": {"numero": 8}})
        self.assertIsNone(decider.pas_a_essayer(pr(**BROUILLON), siennes))

    def test_ni_tant_qu_elle_garde_du_travail_pour_elle(self):
        """L'agent qui contribue s'est arrêté, mais ce qu'il a fait n'est pas dans la PR (relecture, R4)."""
        commun.ecrire_json(f"{reglages.REGISTRE}/aide.json", {"rejointe": {"numero": 7}})
        siennes, pour = [*decider.taches(), ("aide", "tache/aide", False, None)], lambda: decider.pas_a_essayer(pr(**BROUILLON), siennes)
        with tempfile.TemporaryDirectory() as dossier, mock.patch.object(depot, "worktrees", lambda: [{"nom": "tri", "branche": "tache/tri", "chemin": "/w/tri"}, {"nom": "aide", "branche": "tache/aide", "chemin": dossier}]):
            self.assertIsNone(pour())
            with mock.patch.object(decider, "_non_pousses", lambda branche, _: branche == "tache/aide"):
                self.assertEqual(pour(), "des commits ne sont pas poussés : « aide », qui y contribue, n'a pas fini")
            with mock.patch.object(depot, "dirty_files", lambda chemin: [" M x"] if chemin == dossier else []):
                self.assertEqual(pour(), "des modifications ne sont pas commitées : « aide », qui y contribue, n'a pas fini")

    def test_sans_le_reglage_aucun_ne_l_est(self):
        regler(self, VALIDATION=False)
        self.assertTrue(self.pourquoi())
        with mock.patch.object(depot, "dirty_files", side_effect=AssertionError("rien à demander à git")):
            self.assertEqual(decider.pretes([pr(**BROUILLON)], decider.taches()), [])

    def test_il_attend_le_proprietaire_puis_la_fusion_est_une_autre_decision(self):
        (essai,) = decider.pretes([pr(**BROUILLON)], decider.taches())
        self.assertEqual((essai["essai"], essai["sha"], essai["a_faire"]), (True, TETE, [rendu.CONSEIL]))
        with mock.patch.object(decider.time, "time", lambda: 1000):
            (element,) = decider.retenir(prs=[essai])
        self.assertEqual((element["genre"], element["pr"], element["depuis"]), ("essai", 7, 1000))
        self.assertEqual(set(element), {"genre", "tache", "titre", "pr", "depuis", "lien", "conseil", "reserves"})
        self.assertEqual([(p["essai"], p["a_faire"]) for p in decider.attentes()["prs"]], [(True, [])])
        with mock.patch.object(decider.time, "time", lambda: 2000):
            self.assertEqual([e["depuis"] for e in decider.retenir(prs=[essai])], [1000])  # le même : depuis la première fois
            (prete,) = decider.pretes([pr(**VERTE)], decider.taches())
            self.assertEqual([(e["genre"], e["depuis"]) for e in decider.retenir(prs=[prete])], [("pr", 2000)])

    def test_au_point_du_jour_et_au_bilan(self):
        attend = {"questions": [], "prs": [{"numero": 7, "titre": "Trier", "a_faire": [], "depuis": 0, "lien": "https://example.org", "essai": True}]}
        self.assertIn("#7 **Trier** à essayer, depuis 2 h", point.ce_qui_attend(attend, 7200)[0])
        self.assertEqual(bilan._agents([pr(**BROUILLON)], {7}), ([], []))


class SurDiscord(AvecFaux):
    def tour(self, vue, attend=True):
        fiches = [{**decider.fiche(vue, "tri"), "a_faire": [], **({"essai": True} if vue["isDraft"] else {})}] if attend else []
        annoncer.accorder([vue], fiches, [("tri", "tache/tri", False, None)])
        self.verbes()

    def test_une_sonnerie_par_version_a_essayer_puis_une_pour_la_fusion(self):
        annoncer.accorder([], [], [])  # le premier tour relève seulement
        vue = lambda **plus: pr(**{**BROUILLON, "title": "feat: trier", "headRefName": "tache/tri", "url": "https://example.org/pull/7", **plus})  # noqa: E731
        self.tour(vue(), attend=False)
        self.assertEqual((self.textes(), self.sonnent()), (["**#7 · Trier**\nBrouillon"], []))
        self.tour(vue())
        self.assertEqual(self.textes()[0], "**#7 · Trier**\nÀ essayer\n**À toi** : l'essayer, puis la valider, ou dire ce qui manque\nRéserves : pas relue")
        self.assertEqual(self.sonnent(), ["À toi : #7 « Trier » est à essayer ; réserves : pas relue"])
        messages = list(self.faux.messages)
        self.tour(vue())
        self.assertEqual(list(self.faux.messages), messages)
        self.tour(vue(), attend=False)  # il répond à une question : plus rien n'attend, et la même version ne sonne plus
        self.tour(vue())
        self.assertEqual(self.sonnent(), [])
        self.tour(vue(headRefOid=SUITE), attend=False)  # il repousse : sans bruit tant qu'il n'a pas fini
        self.assertEqual(self.sonnent(), [])
        self.tour(vue(headRefOid=SUITE))
        self.assertEqual(self.sonnent(), ["À toi : #7 « Trier » est à essayer ; réserves : pas relue"])
        prete = vue(headRefOid=SUITE, isDraft=False, statusCheckRollup=VERTE["statusCheckRollup"])
        self.tour(prete, attend=False)  # validée : sa CI passe
        self.assertEqual(self.sonnent(), [])
        self.tour(prete)
        self.assertEqual(self.sonnent(), ["À toi : #7 « Trier » est prête à décider ; réserves : pas relue, pas essayée"])

    def test_sans_controle_sa_ligne_ne_dit_pas_que_la_ci_a_reussi(self):
        """Un projet sans CI, une PR prête où l'agent travaille encore (relecture, R10)."""
        etape = lambda controles: annoncer._etape(pr(statusCheckRollup=controles), None)  # noqa: E731
        with mock.patch.multiple(reglages, CI_REQUISE="", CI_CONTROLES=()):
            self.assertEqual((etape([]), etape([check("Tests", "SUCCESS")])), ("Pas de CI", "CI réussie"))

    def test_un_brouillon_d_avant_le_reglage_se_propose_sans_sonner(self):
        """Le jour de la mise à jour : sa ligne dit « À essayer », son téléphone se tait ; la version d'après sonne."""
        annoncer.accorder([], [], [])
        vue = pr(**{**BROUILLON, "title": "feat: trier", "headRefName": "tache/tri", "url": "https://example.org/pull/7"})
        self.tour(vue, attend=False)
        muet = {**decider.fiche(vue, "tri"), "a_faire": [], "essai": True, "sans_bruit": True}
        annoncer.accorder([vue], [muet], [("tri", "tache/tri", False, None)])
        self.assertTrue(self.textes()[0].startswith("**#7 · Trier**\nÀ essayer"))
        self.tour(vue)  # au tour suivant, il n'est plus d'avant : la même version ne sonne pas pour autant
        self.assertEqual(self.sonnent(), [])
        self.tour({**vue, "headRefOid": SUITE})
        self.assertEqual(self.sonnent(), ["À toi : #7 « Trier » est à essayer ; réserves : pas relue"])


class Geste(Fini):
    """« Valider » : le commit qu'il a vu, et lui seul."""

    def setUp(self):
        super().setUp()
        self.pr, self.gestes, self.pendant, self.ouverts = pr(**{**BROUILLON, "headRefName": "tache/tri", "labels": []}), [], None, {}

        def gh(cmd, **_):
            geste = " ".join(cmd[2:4] + [x for x in cmd if x == "--undo"])
            if cmd[2] == "ready":
                self.gestes.append(geste)
                self.pr["isDraft"] = "--undo" in cmd
                if self.pendant:
                    self.pr["headRefOid"] = self.pendant
            return subprocess.CompletedProcess(cmd, 0, json.dumps(self.pr), "")

        for objet, nom, valeur in ((valider.subprocess, "run", gh), (valider.apercus, "previews_opened", lambda: self.ouverts), (gardees, "expire_payload", lambda: None), (cache, "oublier", lambda _: None)):
            patch = mock.patch.object(objet, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)

    def test_il_la_passe_en_prete_et_le_note_sans_exiger_le_risque(self):
        self.ouverts = {TETE: 1}
        self.assertIsNone(valider.valider(7, TETE))
        self.assertEqual(self.gestes, ["ready 7"])
        self.assertEqual({k: validation.de(7)[k] for k in ("branche", "sha", "vu")}, {"branche": "tache/tri", "sha": TETE, "vu": True})
        self.assertEqual(valider.valider(7, TETE), "cette PR n'est plus un brouillon")  # un second toucher ne refait rien
        self.assertEqual(self.gestes, ["ready 7"])

    def test_refuse_si_la_tete_a_change(self):
        for tete in (SUITE, TETE[:12], "", None):
            self.assertEqual(valider.valider(7, tete), valider.BOUGE, tete)
        for numero in (True, 0, "7", None):
            self.assertEqual(valider.valider(numero, TETE), "PR inconnue")
        self.assertEqual((self.gestes, validation.de(7)), ([], {}))

    def test_une_poussee_arrivee_pendant_le_geste_le_defait(self):
        self.pendant = SUITE
        self.assertEqual(valider.valider(7, TETE), valider.BOUGE)
        self.assertEqual((self.gestes, self.pr["isDraft"], validation.de(7)), (["ready 7", "ready 7 --undo"], True, {}))

    def test_refuse_un_travail_pas_fini(self):
        self.vue["etat"] = "travaille"
        self.assertEqual(valider.valider(7, TETE), "l'agent y travaille encore")
        self.assertEqual(self.gestes, [])

    def test_en_commande(self):
        ailleurs = mock.patch.object(valider, "_par_un_agent", lambda: False)
        with ailleurs:
            code, texte = dit(valider.cmd_valider, ["#7"])
            self.assertEqual((code, self.gestes), (0, []))  # il montre, il ne valide pas
            self.assertIn(f"valider 7 {TETE[:12]}", texte)
            self.assertEqual((dit(valider.cmd_valider, ["7", SUITE[:12]])[0], dit(valider.cmd_valider, ["7", "aaa"])[0], self.gestes), (1, 1, []))
            self.assertEqual(dit(valider.cmd_valider, ["7", TETE[:12]])[0], 0)
            self.assertEqual((self.gestes, validation.de(7)["sha"]), (["ready 7"], TETE))
            self.assertEqual(dit(valider.cmd_valider, [])[0], 2)

    def test_jamais_par_un_agent(self):
        with mock.patch.dict(os.environ, {"CLAUDECODE": "1"}):
            self.assertEqual(dit(valider.cmd_valider, ["7", TETE])[0], 1)
        with tempfile.TemporaryDirectory() as racine, mock.patch.dict(os.environ), mock.patch.object(reglages, "WT_PREFIXES", (racine + "/",)):
            os.environ.pop("CLAUDECODE", None)
            os.mkdir(f"{racine}/tri")
            with mock.patch.object(valider.os, "getcwd", lambda: f"{racine}/tri"):
                self.assertEqual(dit(valider.cmd_valider, ["7", TETE])[0], 1)
            with mock.patch.object(valider.os, "getcwd", lambda: "/"):
                self.assertFalse(valider._par_un_agent())
        self.assertEqual(self.gestes, [])


class Branche(Depot):
    """Un vrai dépôt : la branche d'une PR validée, et ce que ses poussées changent."""

    def setUp(self):
        super().setUp()
        regler(self, VALIDATION=True)
        self.heure = 1_700_000_000
        self.validee = self.travail("un", {"app/src/a.ts": "f(2);\n"})
        validation.noter(7, "tache/t", self.validee, True)
        self.github, self.gestes = {"number": 7, "state": "OPEN", "isDraft": False}, []
        self.ci("SUCCESS")
        self.remplacer(depot, "gh", lambda *_: self.github and dict(self.github))
        self.remplacer(commun, "sh", lambda *a, **_: self.gestes.append(" ".join(a[:5])))
        self.pousse = self.validee

    def travail(self, titre, fichiers, *options):
        """Un commit à lui, avec son heure : deux commits d'un test ne se confondent pas."""
        for chemin, texte in fichiers.items():
            os.makedirs(os.path.dirname(f"{self.ici}/{chemin}"), exist_ok=True)
            with open(f"{self.ici}/{chemin}", "w") as f:
                f.write(texte)
        self.heure += 60
        self.git("add", "-A")
        self.git("commit", "-q", "-m", titre, f"--date={self.heure} +0000", *options)
        return self.git("rev-parse", "HEAD")

    def main_avance(self, fichiers):
        self.git("checkout", "-q", "main")
        self.travail("sur main", fichiers)
        self.git("update-ref", "refs/remotes/origin/main", "main")
        self.git("checkout", "-q", "tache/t")

    def ci(self, etat):
        self.github["statusCheckRollup"] = [check(P, "SUCCESS"), check(T, *(("", "IN_PROGRESS") if etat == "en cours" else (etat,)))]

    def poussee(self):
        """Ce que fait le crochet avant cette poussée : vrai si la PR revient en brouillon."""
        self.gestes.clear()
        tete = self.git("rev-parse", "HEAD")
        with mock.patch.dict(os.environ, {"GIT_DIR": "/nulle/part"}):  # git en donne un à ses crochets
            code, self.dite = dit(pousser.cmd_hook_pousser, [GITHUB, "refs/heads/tache/t", self.pousse, tete])
        self.assertEqual(code, 0)  # il n'arrête jamais une poussée
        self.pousse = tete
        self.assertIn(self.gestes, ([], ["gh pr ready 7 --undo"]))
        return bool(self.gestes)


class Changement(Branche):
    def test_un_changement_remet_la_pr_en_brouillon(self):
        self.travail("deux", {"api/src/x.ts": "h(2);\n"})
        self.assertTrue(self.poussee())
        self.assertIn("revient en brouillon", self.dite)
        self.assertEqual(validation.de(7), {})
        self.travail("trois", {"api/src/x.ts": "h(3);\n"})  # la suite du même changement : GitHub n'est plus interrogé
        with mock.patch.object(depot, "gh", side_effect=AssertionError):
            self.assertFalse(self.poussee())

    def test_un_commit_amende_ou_retire_en_est_un(self):
        self.travail("un", {"app/src/a.ts": "f(3);\n"}, "--amend")
        self.assertTrue(self.poussee())
        validation.noter(7, "tache/t", self.pousse, True)
        self.git("reset", "-q", "--hard", "main")
        self.assertTrue(self.poussee())

    def test_les_mots_d_un_commit_n_en_sont_pas_un(self):
        self.git("commit", "-q", "--amend", "-m", "mieux dit")
        self.assertFalse(self.poussee())

    def test_main_reprise_ne_demande_pas_de_nouvelle_validation(self):
        self.main_avance({"app/src/b.ts": "g(9);\n"})
        self.git("merge", "-q", "--no-edit", "origin/main")
        self.assertFalse(self.poussee())
        self.main_avance({"sql/x.sql": "select 3;\n"})
        self.git("rebase", "-q", "origin/main")
        self.assertFalse(self.poussee())
        self.assertEqual(validation.de(7)["sha"], self.validee)

    def test_ni_un_conflit_regle_par_une_fusion_ou_un_rebase(self):
        for geste in (("merge", "-q", "--no-edit"), ("rebase", "-q")):
            self.main_avance({"app/src/a.ts": f"f(0); // {geste[0]}\n"})
            with self.assertRaises(subprocess.CalledProcessError):
                self.git(*geste, "origin/main")
            with open(f"{self.ici}/app/src/a.ts", "w") as f:
                f.write(f"f(2, 0); // {geste[0]}\n")
            self.git("add", "-A")
            self.git("-c", "core.editor=true", *(("commit", "-q", "--no-edit") if geste[0] == "merge" else ("rebase", "--continue")))
            self.assertFalse(self.poussee(), geste)
            self.git("reset", "-q", "--hard", self.validee)  # le rebase part d'une branche sans fusion
            self.pousse = self.validee
        self.main_avance({"app/src/a.ts": "f(7);\n"})  # toujours en conflit, mais main n'est pas reprise : c'est un changement
        self.travail("un", {"app/src/a.ts": "f(8);\n"}, "--amend")
        self.assertTrue(self.poussee())

    def test_une_etiquette_une_branche_retiree_une_autre_branche(self):
        with mock.patch.object(depot, "gh", side_effect=AssertionError):
            for ref, neuf in (("refs/tags/v1", SUITE), ("refs/heads/tache/t", "0" * 40), ("refs/heads/tache/autre", SUITE)):
                self.assertEqual(pousser.cmd_hook_pousser([GITHUB, ref, TETE, neuf]), 0)
            regler(self, VALIDATION=False)
            self.travail("deux", {"api/src/x.ts": "h(2);\n"})
            self.assertFalse(self.poussee())

    def test_github_muet_ou_qui_refuse_n_arrete_pas_la_poussee(self):
        self.travail("deux", {"api/src/x.ts": "h(2);\n"})
        garde, self.github = self.github, None
        self.assertFalse(self.poussee())
        self.assertIn("gh pr ready 7 --undo", self.dite)
        self.github, self.pousse = garde, self.validee
        with mock.patch.object(commun, "sh", side_effect=RuntimeError("refusé")):
            self.assertFalse(self.poussee())
        self.assertIn("n'a pas pu revenir en brouillon", self.dite)
        self.assertEqual(validation.couvertes(validation.de(7)), [self.validee])  # la note reste : le suivi voit que la tête n'est pas celle-là

    def test_deja_remise_en_brouillon_par_l_agent(self):
        self.github["isDraft"] = True
        self.travail("deux", {"api/src/x.ts": "h(2);\n"})
        self.assertFalse(self.poussee())
        self.assertEqual(validation.de(7), {})


class CiCorrigee(Branche):
    def test_sur_la_pr_prete_tant_que_ce_qu_il_a_essaye_ne_change_pas(self):
        self.ci("FAILURE")
        self.travail("les tests", {"app/src/a.test.ts": "x();\n"})
        self.assertFalse(self.poussee())
        self.ci("en cours")
        self.travail("un oubli", {"api/src/x.ts": "h(2);\n"})  # la même correction, en deux fois
        self.assertFalse(self.poussee())
        self.ci("SUCCESS")
        self.travail("autre chose", {"api/src/x.ts": "h(3);\n"})  # la CI est verte : ce n'est plus sa correction
        self.assertTrue(self.poussee())

    def test_une_correction_qui_change_le_site_repasse_par_lui(self):
        self.ci("FAILURE")
        self.travail("autrement", {"app/src/a.ts": "f(4);\n"})
        self.assertTrue(self.poussee())
        self.assertIn("change du code du site", self.dite)

    def test_l_apercu_ouvert_avant_de_valider_ne_se_conseille_plus(self):
        exige = lambda risque="eleve": regles.merge_requirements(risque, ["app/src/a.ts"], rendu.examiner({"number": 7, "headRefName": "tache/t"}, self.git("rev-parse", "HEAD")))  # noqa: E731
        self.assertEqual([exige()[k] for k in ("rendu", "accord", "essaye")], [False, True, True])  # l'accord du risque élevé, si
        self.travail("les tests", {"app/src/a.test.ts": "x();\n"})
        self.assertFalse(exige()["rendu"])
        self.travail("autrement", {"app/src/a.ts": "f(4);\n"})
        self.assertTrue(exige()["rendu"])
        validation.noter(7, "tache/t", self.git("rev-parse", "HEAD"), False)  # validée sans avoir ouvert l'aperçu
        self.assertTrue(exige()["rendu"])
        self.assertNotIn("essaye", exige())


class Crochet(Branche):
    def test_la_pr_revient_en_brouillon_avant_que_rien_ne_parte(self):
        """Une vraie poussée, avec le crochet que pose l'installation : la commande y est remplacée, et note ce que GitHub a à cet instant."""
        distant, journal = f"{os.path.dirname(self.ici)}/distant.git", f"{os.path.dirname(self.ici)}/journal"
        self.git("init", "-q", "--bare", distant)
        self.git("remote", "add", "origin", distant)
        self.git("push", "-q", "origin", "main", "tache/t")
        wt = f"{os.path.dirname(self.ici)}/tache"
        self.git("checkout", "-q", "main")
        self.git("worktree", "add", "-q", wt, "tache/t")
        faux = f'sh -c \'echo "$@" "$(git --git-dir={distant} rev-parse tache/t)" >> {journal}; exit 3\' hook-pousser'
        with mock.patch.object(crochets, "commande", lambda action: faux):
            (_, texte, _), notes = crochets._pre_push(mock.Mock(racine="", sonder=lambda cmd, **_: (1, "", "") if "config" in cmd else (0, ".git", ""), lire=lambda _: None))
        self.assertEqual(notes, [])
        with open(f"{self.ici}/.git/hooks/pre-push", "w") as f:
            f.write(texte)
        os.chmod(f"{self.ici}/.git/hooks/pre-push", 0o755)
        self.git("-C", wt, "commit", "-q", "--allow-empty", "-m", "deux")
        neuf = self.git("-C", wt, "rev-parse", "HEAD")
        self.git("-C", wt, "push", "-q", "origin", "HEAD")  # la commande a échoué : la poussée part quand même
        self.assertEqual(self.git(f"--git-dir={distant}", "rev-parse", "tache/t"), neuf)
        self.assertEqual(commun.lire(journal).split(), [distant, "refs/heads/tache/t", self.validee, neuf, self.validee])
        with self.assertRaises(subprocess.CalledProcessError) as refus:
            self.git("-C", wt, "push", "-q", "origin", "HEAD:main")
        self.assertIn("ne pousse jamais main", refus.exception.stderr)

    def test_un_depot_qui_a_ses_crochets_le_dit(self):
        machine = mock.Mock(racine="", sonder=lambda *_, **__: (0, ".husky", ""))
        self.assertIn("que quelques minutes après", crochets._pre_push(machine)[1][0])
        regler(self, VALIDATION=False)
        self.assertNotIn("quelques minutes après", crochets._pre_push(machine)[1][0])


class Suivi(Fini):
    """La CI d'une PR validée a échoué : son agent en est averti. Tout le reste la laisse en paix."""

    RATEE = {**VERTE, "headRefName": "tache/tri", "statusCheckRollup": [REQUIS, check("Tests et construction", "FAILURE")]}

    def setUp(self):
        super().setUp()
        self.lances = []
        for objet, nom, valeur in ((commun, "sh", lambda *a, **_: self.lances.append(a) or ""), (annonces, "ESSAI", False)):
            patch = mock.patch.object(objet, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)

    def tour(self, **plus):
        self.lances.clear()
        suivi.avertir_des_echecs([pr(**{**self.RATEE, **plus})])
        return self.lances

    def test_l_agent_est_averti_une_fois(self):
        self.assertEqual(self.tour(), [])  # pas validée ici (ouverte prête à la main) : comme sans le réglage
        validation.noter(7, "tache/tri", TETE, True)
        self.vue["etat"] = "travaille"
        self.assertEqual(self.tour(), [])  # il y est déjà : au tour suivant, s'il s'arrête sans l'avoir corrigée
        self.vue["etat"] = "attend"
        with mock.patch.object(suivi.seuils, "arret_de", lambda _: {"etat": "arrete"}):
            self.assertEqual(self.tour(), [])  # arrêté par son seuil de dépense : au tour qui suit l'accord du propriétaire
        lance = self.tour()[-1]
        self.assertEqual(lance[-7:-1], (sys.executable, suivi.ATBOARD, "avertir-ci", "tri", "7", TETE))
        for mot in ("La CI de la PR #7", "a échoué : Tests et construction", "qui reste prête", "pr-attendre 7", "gh pr ready 7 --undo"):
            self.assertIn(mot, lance[-1])
        with mock.patch.object(suivi, "en_marche", lambda *_: True):
            self.assertEqual(self.tour(), [])  # l'unité écrit encore : pas deux à la fois
        with mock.patch.object(lancement, "cmd_ecrire", side_effect=SystemExit(1)), self.assertRaises(SystemExit):
            lancement.cmd_avertir_ci(["tri", "7", TETE, "corrige"])
        self.assertIn("avertir-ci", self.tour()[-1])  # sa session n'a pas pris le message : il se redit (relecture, R5)
        with mock.patch.object(lancement, "cmd_ecrire", return_value=0) as ecrit:
            self.assertEqual(lancement.cmd_avertir_ci(["tri", "7", TETE, "corrige"]), 0)
        ecrit.assert_called_once_with(["tri", "--consigne=corrige"])
        self.assertEqual((self.tour(), self.tour(headRefOid=SUITE)), ([], []))  # ensuite, il attend sa CI lui-même

    def test_seulement_en_echec(self):
        validation.noter(7, "tache/tri", TETE, True)
        for plus in ({"statusCheckRollup": VERTE["statusCheckRollup"]}, {"isDraft": True}, {"state": "MERGED"}, {"isCrossRepository": True}):
            self.assertEqual(self.tour(**plus), [], plus)
        with mock.patch.object(commun, "sh", side_effect=RuntimeError("refusé")), contextlib.redirect_stderr(io.StringIO()):
            suivi.avertir_des_echecs([pr(**self.RATEE)])  # n'arrête jamais le tour
        self.assertIn("avertir-ci", self.tour()[-1])  # pas parti : il se redit

    def test_la_relecture_d_un_brouillon_part_avant_sa_ci(self):
        regler(self, RELECTURE=reglages.STATE, DEMANDES=f"{reglages.STATE}/demandes", PAUSES=f"{reglages.STATE}/pauses.json", RELECTEURS={"codex": "ChatGPT"})
        os.makedirs(reglages.DEMANDES)
        demandes.demander(7, "codex")
        with mock.patch.object(demandes.passe, "relire") as relire:
            demandes.relectures([pr(**BROUILLON)])
        self.assertEqual([(a.args[0]["isDraft"], a.args[1]) for a in relire.call_args_list], [(True, "codex")])

    def test_une_question_ne_change_rien(self):
        """Il demande, l'agent répond sans rien pousser : la PR reste prête et validée, rien n'est demandé à GitHub."""
        validation.noter(7, "tache/tri", TETE, True)
        avant, verte = validation.de(7), pr(**{**VERTE, "headRefName": "tache/tri"})
        for etat in ("travaille", "attend"):
            self.vue["etat"] = etat
            with mock.patch.object(niveaux, "signaler"), mock.patch.object(annoncer, "accorder"), mock.patch.object(suivi.questions, "accorder"), mock.patch.object(suivi, "relever_production"):
                suivi.ce_qui_attend([verte], {"7": {}})
            suivi.avertir_des_echecs([verte])
        self.assertEqual((validation.de(7), self.lances), (avant, []))
        self.assertEqual([e["genre"] for e in decider.lire()["elements"]], ["pr"])  # il lui reste à fusionner


class Page(AvecService):
    def test_valider_est_le_geste_du_proprietaire(self):
        demande = {"pr": 7, "tete": TETE}
        with mock.patch.object(valider, "valider", side_effect=[None, valider.BOUGE]) as geste:
            self.assertEqual((self.post("valider", demande, "autre-admis-0123456789"), self.post("valider", demande, origin="https://ailleurs.example")), (403, 403))
            geste.assert_not_called()
            reponses = [self.ask("POST", "valider", body=json.dumps(demande), Origin=reglages.ORIGIN) for _ in range(2)]
        geste.assert_called_with(7, TETE)
        self.assertEqual(reponses, [(200, {"etat": "validee"}), (400, {"erreur": valider.BOUGE})])


class Donnees(unittest.TestCase):
    def test_la_carte_dit_ce_qui_est_a_essayer_et_ce_qui_est_valide(self):
        test_historique.Donnees.setUp(self)
        regler(self, VALIDATION=True, STATE=f"{self.local}/etat", WT_LIENS=())
        tete = depot.git("rev-parse", "origin/tache/x")
        self.tache.update(session=True, conversation={"etat": "attend", "detail": None, "question": None, "attentes": [], "dernier": 1})
        vue = pr(**{**BROUILLON, "headRefName": "tache/x", "headRefOid": tete})
        with mock.patch.object(github, "github_prs", lambda: [vue]), mock.patch.object(depot, "worktrees", lambda: [{"nom": "x", "chemin": self.local, "branche": "tache/x"}]):
            carte = lambda: next(b for b in donnees.build_data()["branches"] if b["nom"] == "tache/x")  # noqa: E731
            essai = carte()
            self.assertEqual([essai["a_essayer"], essai["a_decider"], essai["pr"]["validee"], [e["genre"] for e in decider.lire()["elements"]]], [True, False, None, ["essai"]])
            self.tache["conversation"]["etat"] = "travaille"
            self.assertEqual([carte()["a_essayer"], decider.lire()["elements"]], [False, []])
            self.tache["conversation"]["etat"] = "attend"
            validation.noter(7, "tache/x", tete, False)
            vue.update(isDraft=False, statusCheckRollup=VERTE["statusCheckRollup"])
            prete = carte()
            self.assertEqual([prete["a_essayer"], prete["a_decider"], prete["pr"]["validee"]], [False, True, tete])


class Consignes(unittest.TestCase):
    def test_l_agent_laisse_sa_pr_en_brouillon(self):
        textes = lambda: (lancement.accueil("t"), lancement.contexte("t", "tache/t", None, "/w/t"), lancement.contexte("t", "tache/t", {"number": 7}, "/w/t"),  # noqa: E731
                          lancement.contexte("t", "tache/t", None, "/w/t", rejointe={"numero": 12, "branche": "tache/liste"}))  # fmt: skip
        with mock.patch.object(reglages, "VALIDATION", False):
            self.assertNotIn("la valide", "".join(textes()))
        for texte in textes():
            self.assertEqual((texte.count("sans gh pr ready"), texte.count("gh pr ready --undo"), "\n" in texte), (1, 1, False))
            self.assertNotIn("gh pr ready ensuite", texte)
            self.assertIn("le propriétaire fusionne", texte.lower())

    def test_pr_attendre_sur_un_brouillon(self):
        lance = lambda: dit(attendre.cmd_pr_attendre, ["7"])  # noqa: E731
        with mock.patch.object(commun, "run", return_value=json.dumps(pr(**BROUILLON))):
            with mock.patch.object(reglages, "VALIDATION", False):
                code, avant = lance()
            self.assertEqual((code, "quand elle est FINIE" in avant), (2, True))
            code, texte = lance()
        self.assertEqual((code, "essayée et validée" in texte, "Ne lance pas `gh pr ready`" in texte), (2, True, True))

    def test_pr_attendre_ne_dit_en_echec_que_ce_qui_l_est(self):
        """Deux workflows ont chacun leur « Tests » : l'un réussit, l'autre non (relecture, R11)."""
        deux = [{**check("Tests", etat), "workflowName": nom, "detailsUrl": f"https://example.org/{nom}"} for nom, etat in (("site", "SUCCESS"), ("api", "FAILURE"))]
        with mock.patch.object(commun, "run", return_value=json.dumps(pr(**{**VERTE, "statusCheckRollup": deux}))), mock.patch.object(attendre, "dire_rendu", return_value=None):
            _, texte = dit(attendre.cmd_pr_attendre, ["7"])
        self.assertEqual([l.strip() for l in texte.splitlines() if l.startswith("  ✗")], ["✗ Tests : FAILURE — https://example.org/api"])


if __name__ == "__main__":
    unittest.main()
