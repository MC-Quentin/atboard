"""Le suivi des PR : la CI au terminal, les conversations à fermer, les relectures demandées, ce qui se dit dans Discord.

Discord est facultatif : sans salon ou sans jeton, rien n'est publié et rien n'échoue. Aucun test ne joint Discord
(`urllib.request.urlopen` est remplacé partout où un appel pourrait partir).

    python3 -m unittest discover -s tests -t .
"""

import contextlib
import datetime as dt
import io
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
from unittest import mock

from atboard.discord import annonces, api, brief, conso, journal, niveaux, organiser, publier
from atboard.jetons import journaux
from atboard.pr import decider, regles, suivi
from atboard.relecture import commandes, demandes, passe, relecteurs
from atboard.socle import commun, reglages
from tests import aides
from tests.test_pr import AUTRE, DEFAUT, P, T, regler

SALONS = {"taches": "1001", "alertes": "1002", "brief": "1003", "relecture": "1004", "idees": "1005"}  # des identifiants inventés


def muet(essai):
    """Ce que la commande écrit pendant l'essai : (sortie, erreurs)."""
    sortie, erreurs = io.StringIO(), io.StringIO()
    for flux in (contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(erreurs)):
        flux.__enter__()
        essai.addCleanup(flux.__exit__, None, None, None)
    return sortie, erreurs


class Ci(unittest.TestCase):
    def etat(self, *checks):
        return regles.ci_summary({"isDraft": False, "statusCheckRollup": [{"name": n, "conclusion": c, "status": s} for n, c, s in checks]})

    def test_meme_regle_que_la_page(self):
        regler(self, CI_REQUISE=P, CI_CONTROLES=(P, T))
        requis, types = (P, "SUCCESS", "COMPLETED"), T
        self.assertEqual(self.etat(requis, (types, "SUCCESS", "COMPLETED")), "CI ✓")
        self.assertEqual(self.etat(requis, (types, "SKIPPED", "COMPLETED")), "CI ✓")
        self.assertEqual(self.etat(requis, (types, "CANCELLED", "COMPLETED")), "CI ✗")
        self.assertEqual(self.etat(requis, (types, "", "IN_PROGRESS")), "CI en cours")
        self.assertEqual(self.etat(requis), "CI en attente")  # les tests ne sont pas encore nés : rien n'est vérifié
        self.assertEqual(self.etat((P, "SKIPPED", "COMPLETED")), "CI en attente")


class Cloture(unittest.TestCase):
    """pr/suivi.py : la conversation d'une tâche fusionnée se ferme."""

    FUSION = 1_000_000_000  # 2001-09-09T01:46:40Z

    def pr(self, branche="tache/t", etat="MERGED"):
        return {"headRefName": branche, "state": etat, "mergedAt": "2001-09-09T01:46:40Z" if etat == "MERGED" else None}

    def test_d_apres_l_etat(self):
        def noms(prs, ouverte=self.FUSION - 60, apres=60):
            return suivi.a_clore(prs, {"t": ouverte}, {"tache/t": "t", "tache/u": "u"}, self.FUSION + apres)

        self.assertEqual(noms([self.pr(), self.pr("tache/u"), self.pr("tache/sans-worktree")]), ["t"])
        self.assertEqual(noms([self.pr()], apres=90_000), [])  # plus de 24 h
        self.assertEqual(noms([self.pr()], ouverte=self.FUSION + 5), [])  # rouverte après la fusion : voulu
        self.assertEqual(noms([self.pr(etat="OPEN"), self.pr()]), [])  # une nouvelle PR sur la même branche
        self.assertEqual(noms([self.pr(etat="CLOSED")]), [])

    def clore(self, active="", essai=False, erreur=None):
        appels = []

        def run(cmd, **_):
            appels.append(tuple(cmd))
            if erreur and cmd[0] == erreur:
                raise RuntimeError("refusé")
            return {"tmux": f"{int(time.time()) - 600} t", "git": f"worktree {reglages.WT_ROOT}/t\nbranch refs/heads/tache/t",
                    "systemctl": active}.get(cmd[0], "")  # fmt: skip

        pr = {**self.pr(), "mergedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 60))}
        with mock.patch.object(commun, "run", run), mock.patch.object(annonces, "ESSAI", essai), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):  # fmt: skip
            suivi.clore_fusionnees([pr])
        return [a for a in appels if a[0] == "systemd-run"]

    def test_une_seule_unite_par_tache(self):
        lance = self.clore()[0]
        self.assertIn(f"--unit={reglages.PREFIXE}-clore-t", lance)
        self.assertEqual(lance[-6:], (sys.executable, suivi.ATBOARD, "clore", "t", "--attendre", "1800"))
        self.assertEqual(self.clore(active=f"{reglages.PREFIXE}-clore-t.service loaded active running"), [])
        self.assertEqual(self.clore(essai=True), [])
        for erreur in ("tmux", "git", "systemctl", "systemd-run"):  # n'arrête jamais le tour
            self.clore(erreur=erreur)

    def test_l_unite_recoit_ce_qu_elle_n_herite_pas(self):
        """Une unité lancée par systemd ne reçoit rien de l'environnement du suivi : son dossier personnel et les réglages de
        CETTE installation lui sont redits, et tout se nomme d'après le préfixe de l'installation."""
        lance = self.clore()[0]
        for attendu in (f"--slice={reglages.SLICE}", f"--setenv=HOME={reglages.DOMICILE}", f"--setenv=ATBOARD_CONFIG={reglages.CONFIG}"):
            self.assertIn(attendu, lance)
        regler(self, PREFIXE="autre", SLICE="autres.slice", DOMICILE="/home/autre", CONFIG=None)
        lance = self.clore()[0]
        self.assertTrue({"--unit=autre-clore-t", "--slice=autres.slice", "--setenv=HOME=/home/autre"} <= set(lance), lance)
        self.assertFalse([x for x in lance if "ATBOARD_CONFIG" in x])  # aucun fichier de réglages : rien à redire
        self.assertEqual(self.clore(active="autre-clore-t-1700000000.service loaded active running"), [])


class Veille(unittest.TestCase):
    def test_la_commande_de_ce_meme_code_et_jamais_une_erreur_pour_le_tour(self):
        muet(self)
        for essai, attendu in ((False, ("veille", "--oui")), (True, ("veille",))):
            with mock.patch.object(commun, "sh", return_value="") as sh, mock.patch.object(annonces, "ESSAI", essai):
                suivi.mettre_en_veille()
            sh.assert_called_once_with(sys.executable, suivi.ATBOARD, *attendu)
        with mock.patch.object(commun, "sh", side_effect=RuntimeError("refusé")):
            suivi.mettre_en_veille()


class Corrige(unittest.TestCase):
    def test_marquer_et_annuler(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(reglages, "RELECTURE", tmp), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):  # fmt: skip
            with self.assertRaises(SystemExit):
                commandes.cmd_corrige(["5", "R1"])  # jamais relue
            with open(f"{tmp}/5.json", "w") as f:
                f.write('{"remarques": [{"id": "R1"}, {"id": "R2"}]}')
            commandes.cmd_corrige(["#5", "r1,", "R2"])
            commandes.cmd_corrige(["5", "R2", "--annuler"])
            with self.assertRaises(SystemExit):
                commandes.cmd_corrige(["5", "R9"])
            with open(f"{tmp}/5.corriges.json") as f:
                self.assertEqual(list(json.load(f)), ["R1"])
            commandes.cmd_corrige(["5", "R2", "--en-cours"])
            self.assertEqual((list(commun.lire_json(f"{tmp}/5.en_cours.json")), list(commun.lire_json(f"{tmp}/5.corriges.json"))), (["R2"], ["R1"]))


class EchecsDeLaCI(unittest.TestCase):
    """GitHub ne montre que le dernier commit : l'échec d'avant se note, pour dire qu'il a été corrigé."""

    def test_un_echec_reste_note_apres_sa_correction(self):
        nom = T
        dite = lambda etat, status="COMPLETED": aides.pr(statusCheckRollup=[aides.check(P, "SUCCESS"), aides.check(nom, etat, status)], url="u", title="t", headRefName="b")  # noqa: E731
        notes = {"0": {}}
        with mock.patch.object(niveaux, "signaler"):
            for vue, attendu in ((dite("FAILURE"), []), (dite("", "IN_PROGRESS"), [{"nom": nom, "corrige": False}]), (dite("SUCCESS"), [{"nom": nom, "corrige": True}])):
                suivi.evenements([vue], notes)
                self.assertEqual(regles.echecs_passes(vue, notes["7"]["echecs"]), attendu)
            suivi.evenements([{**dite("SUCCESS"), "number": 8}], notes)
        self.assertNotIn("echecs", notes["8"])
        self.assertEqual(regles.echecs_notes(dite("CANCELLED"), None), [])  # un passage remplacé n'est pas une erreur


class Etape(unittest.TestCase):
    def test_ou_en_est_la_relecture(self):
        relecteur = next(iter(reglages.RELECTEURS))  # un relecteur de l'installation, quel qu'il soit
        with tempfile.TemporaryDirectory() as tmp, mock.patch.multiple(reglages, RELECTURE=tmp, DEMANDES=f"{tmp}/demandes", PAUSES=f"{tmp}/p.json"), \
                mock.patch.multiple(annonces, ESSAI=False, dire=mock.Mock()), \
                mock.patch.multiple(demandes, demandes=lambda prs: {5: relecteur}, demande_traitee=mock.Mock()):  # fmt: skip
            vu = []

            def relire(pr, relecteur):
                vu.append(commun.lire_json(f"{tmp}/5.etat.json"))
                if erreurs:
                    raise erreurs.pop(0)

            erreurs = [relecteurs.QuotaEpuise(time.time() - 1, "quota"), RuntimeError("délai")]
            with mock.patch.object(passe, "relire", relire):
                for attendu in ("attente", "echec", None):
                    demandes.relectures([{"number": 5}])
                    self.assertEqual(commun.lire_json(f"{tmp}/5.etat.json").get("etat"), attendu)
            self.assertEqual([(x["etat"], x["relecteur"]) for x in vu], [("en_cours", relecteur)] * 3)


class Annonces(unittest.TestCase):
    """Ce que le suivi dit des PR : des phrases que n'importe quel projet peut publier, avec SES relecteurs. À quel niveau : test_niveaux.py."""

    def dites(self, *vues):
        dit = []
        notes = {"0": {}}  # pas le premier tour : lui ne fait que relever l'état
        with mock.patch.object(niveaux, "signaler", lambda genre, texte: dit.append((genre, texte))):
            for vue in vues:
                suivi.evenements([aides.pr(url="https://github.com/exemple/projet/pull/7", title="Un titre", headRefName="tache/t", **vue)], notes)
        return dit, notes

    def test_ouverte_prete_verte_fusionnee(self):
        dit, notes = self.dites({"isDraft": True, "statusCheckRollup": []}, {}, {"state": "MERGED"})
        self.assertEqual([genre for genre, _ in dit], ["pr", "pr", "ci", "fusion"])
        ouverte, prete, verte, fusionnee = (texte for _, texte in dit)
        self.assertIn("brouillon", ouverte)
        self.assertIn(f"`atboard relire 7`, ou l'étiquette relire:{'|'.join(reglages.RELECTEURS)}", prete)
        self.assertIn("CI réussie", verte)
        self.assertEqual(fusionnee, "✅ PR #7 « Un titre » fusionnée dans main.")
        self.assertEqual(notes["7"]["etat"], "MERGED")

    def test_les_relecteurs_sont_ceux_de_l_installation(self):
        regler(self, RELECTEURS={"seul": "Claude (Seul)"})
        dit, _ = self.dites({"isDraft": True}, {})
        self.assertIn("l'étiquette relire:seul)", dit[1][1])
        regler(self, RELECTEURS={})  # personne ne sait relire ici : rien à proposer
        self.assertEqual(self.dites({"isDraft": True}, {})[0][1][1], "📝 PR #7 « Un titre » prête — https://github.com/exemple/projet/pull/7")

    def test_le_premier_tour_ne_dit_rien(self):
        with mock.patch.object(niveaux, "signaler", side_effect=AssertionError):
            notes = {}
            suivi.evenements([aides.pr(url="u", title="t", headRefName="b")], notes)
        self.assertEqual(notes["7"]["ci"], "ok")


class Discord(unittest.TestCase):
    """Le canal vers Discord : réglé par l'installation, muet sans elle."""

    JETON = "jeton-du-bot-invente"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        regler(self, DISCORD={**reglages.DISCORD, "serveur": "", "salons": {}}, DISCORD_ENV=f"{self.tmp}/discord.env", STATE=self.tmp, STATE_DISCORD=f"{self.tmp}/discord", A_DECIDER=f"{self.tmp}/a_decider.json", ATTENTES=f"{self.tmp}/attentes")
        for module, nom, valeur in ((annonces, "ESSAI", False), (brief, "STATE", f"{self.tmp}/discord"), (journal, "FICHIER", f"{self.tmp}/discord/journal.jsonl")):
            patch = mock.patch.object(module, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("DISCORD_BOT_TOKEN", None)
        self.reseau = mock.Mock(side_effect=AssertionError("aucun appel à Discord n'est attendu"))
        patch = mock.patch.object(api.urllib.request, "urlopen", self.reseau)
        patch.start()
        self.addCleanup(patch.stop)
        self.sortie, self.erreurs = muet(self)

    def regler_discord(self, salons=SALONS, jeton=JETON, serveur="2001"):
        regler(self, DISCORD={**reglages.DISCORD, "serveur": serveur, "salons": dict(salons)})
        if jeton:
            os.environ["DISCORD_BOT_TOKEN"] = jeton

    def repond(self, *reponses):
        """Discord répond ceci, dans l'ordre ; rend les requêtes reçues [(méthode, adresse, corps)]."""
        recues, suite = [], list(reponses)

        def urlopen(requete, timeout=None):
            recues.append((requete.get_method(), requete.full_url, json.loads(requete.data) if requete.data else None, dict(requete.header_items())))
            reponse = suite.pop(0) if suite else {"id": "9"}
            if isinstance(reponse, Exception):
                raise reponse
            return contextlib.closing(io.BytesIO(json.dumps(reponse).encode()))

        self.reseau.side_effect = urlopen
        return recues


class SansDiscord(Discord):
    def rien_ne_part(self):
        self.assertEqual(api.publier("taches", "un message"), [])
        self.assertIsNone(annonces.dire("taches", "un message"))
        with mock.patch.object(annonces.subprocess, "run", side_effect=AssertionError("aucun autre processus")):
            self.assertIsNone(annonces.publish("taches", "un message"))
        self.assertIsNone(publier.main(["taches", "un message"]))
        self.assertIn("rien publié", self.erreurs.getvalue())
        self.assertEqual(self.reseau.call_count, 0)

    def test_rien_de_regle_rien_n_est_publie_rien_n_echoue(self):
        self.assertIsNone(api.token())
        self.assertEqual([api.salon(cle) for cle in SALONS], [None] * 5)
        self.assertFalse(api.pret("taches"))
        self.rien_ne_part()

    def test_un_salon_sans_jeton_ou_un_jeton_sans_salon(self):
        self.regler_discord(jeton=None)
        self.assertEqual((api.salon("taches"), api.pret("taches")), ("1001", False))
        self.rien_ne_part()
        self.regler_discord(salons={"alertes": "1002"})
        self.assertEqual((api.token(), api.pret("taches"), api.pret("alertes")), (self.JETON, False, True))
        self.rien_ne_part()

    def test_le_bilan_ne_demande_rien_a_github(self):
        with mock.patch.object(suivi, "lister", side_effect=AssertionError("GitHub n'est pas interrogé")), mock.patch.object(sys, "argv", ["suivi", "--bilan"]):
            self.assertIsNone(suivi.main())

    def test_le_point_quotidien_ne_depense_aucun_jeton(self):
        with mock.patch.object(brief, "rediger", side_effect=AssertionError), mock.patch.object(brief, "sh", side_effect=AssertionError), \
                mock.patch.object(sys, "argv", ["brief"]):  # fmt: skip
            self.assertIsNone(brief.main())
        self.assertIn("rien à publier", self.erreurs.getvalue())
        self.assertFalse(os.path.exists(f"{self.tmp}/discord/brief"))
        self.assertEqual(brief.idees(), [])  # pas de salon des idées : aucune, et aucun appel

    def test_les_salons_ne_se_creent_pas_sans_serveur_ni_jeton(self):
        for serveur, jeton in (("", self.JETON), ("2001", None), ("un-nom", self.JETON)):
            os.environ.pop("DISCORD_BOT_TOKEN", None)
            self.regler_discord(salons={}, jeton=jeton, serveur=serveur)
            self.assertEqual(organiser.main([]), 0)
        self.assertIn("n'est pas réglé", self.sortie.getvalue())
        self.assertEqual(self.reseau.call_count, 0)

    def test_un_tour_de_suivi_entier(self):
        """Le suivi fait tout son travail sans Discord : l'état des PR se note, la relecture demandée part dans son unité, et le tour ne l'attend pas."""
        relecteur = next(iter(reglages.RELECTEURS))
        regler(self, SUIVI=f"{self.tmp}/suivi.json", RELECTURE=f"{self.tmp}/relecture", DEMANDES=f"{self.tmp}/demandes", PAUSES=f"{self.tmp}/pauses.json")
        vue = aides.pr(url="u", title="t", headRefName="tache/t", labels=[{"name": "risque:faible"}, {"name": f"relire:{relecteur}"}], mergedAt=None)
        commun.ecrire_json(reglages.SUIVI, {"7": {"etat": "OPEN", "brouillon": True, "sha": aides.TETE, "ci": None, "vu_sha": 1}})
        with mock.patch.object(suivi, "lister", return_value=[vue]), mock.patch.object(sys, "argv", ["suivi"]), mock.patch.object(suivi, "sessions_tmux", return_value={}), \
                mock.patch.object(decider, "taches", return_value=[]), mock.patch.object(decider, "pretes", return_value=[]), mock.patch.object(suivi, "mettre_en_veille") as veille, \
                mock.patch.object(passe, "relire", side_effect=AssertionError("dans son unité")), mock.patch.object(suivi, "en_marche", return_value=False), \
                mock.patch.object(suivi, "en_unite") as unite:  # fmt: skip
            suivi.main()
        unite.assert_called_once()
        self.assertEqual(unite.call_args.args, (f"{reglages.PREFIXE}-relecture-pr", "relecture-demandee", "7"))
        veille.assert_called_once_with()
        self.assertEqual(commun.lire_json(reglages.SUIVI)["7"]["brouillon"], False)
        self.assertEqual(self.reseau.call_count, 0)


class AvecDiscord(Discord):
    def test_le_jeton_de_l_environnement_sinon_du_fichier(self):
        with open(reglages.DISCORD_ENV, "w", encoding="utf-8") as f:
            f.write('# le bot du projet\nAUTRE=x\nDISCORD_BOT_TOKEN="du-fichier"\n')
        self.assertEqual(api.token(), "du-fichier")
        os.environ["DISCORD_BOT_TOKEN"] = " de-l-environnement "
        self.assertEqual(api.token(), "de-l-environnement")
        os.environ["DISCORD_BOT_TOKEN"] = " "
        self.assertEqual(api.token(), "du-fichier")
        with open(reglages.DISCORD_ENV, "w", encoding="utf-8") as f:
            f.write("DISCORD_BOT_TOKEN=\n")
        self.assertIsNone(api.token())

    def test_un_salon_est_une_cle_des_reglages_ou_un_identifiant(self):
        self.regler_discord(salons={**SALONS, "module": "3003", "faux": "12/../34", "large": "１２３"})
        self.assertEqual([api.salon(cle) for cle in ("taches", "module", "424242")], ["1001", "3003", "424242"])
        for cle in ("faux", "large", "inconnu", "", None, "../guilds/1"):  # jamais dans une adresse
            self.assertIsNone(api.salon(cle), cle)
            self.assertEqual(api.publier(cle, "x"), [])

    def test_publier_decoupe_et_ne_notifie_personne(self):
        self.regler_discord()
        recues = self.repond()
        texte = "\n".join(f"ligne {i} " + "x" * 90 for i in range(50))  # plus de 2 000 caractères
        self.assertEqual(len(api.publier("taches", texte)), 3)
        self.assertEqual({(methode, adresse) for methode, adresse, _, _ in recues}, {("POST", f"{api.API}/channels/1001/messages")})
        self.assertEqual("\n".join(corps["content"] for _, _, corps, _ in recues), texte)
        for _, _, corps, entetes in recues:
            self.assertLessEqual(len(corps["content"]), api.LIMIT)
            self.assertEqual(corps["allowed_mentions"], {"parse": []})
            self.assertEqual(entetes["Authorization"], f"Bot {self.JETON}")
        annonces.dire("alertes", "@everyone attention")
        self.assertEqual(recues[-1][1:3], (f"{api.API}/channels/1002/messages", {"content": "@everyone attention", "allowed_mentions": {"parse": []}}))

    def test_discord_refuse_ou_se_tait_le_suivi_continue(self):
        self.regler_discord()
        refus = lambda code, corps=b"{}": urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(corps))  # noqa: E731
        for panne in (refus(403, b'{"message": "Missing Access"}'), OSError("réseau coupé"), TimeoutError("délai dépassé")):
            self.repond(panne)
            with self.assertRaises(api.Erreur) as vu:
                api.publier("taches", "un message")
            self.assertNotIn(self.JETON, str(vu.exception))
            self.repond(panne)
            self.assertIsNone(annonces.dire("taches", "un message"))  # noté au journal, jamais levé
            self.assertIn("Discord (taches)", self.erreurs.getvalue())
            self.repond(panne)
            with self.assertRaises(SystemExit) as vu:
                publier.main(["taches", "un message"])  # la commande, elle, le dit à qui l'a lancée
            self.assertIn("Discord :", str(vu.exception.code))

    def test_trop_de_demandes_on_attend_ce_que_discord_demande(self):
        self.regler_discord()
        trop = lambda corps: urllib.error.HTTPError("u", 429, "x", {}, io.BytesIO(corps))  # noqa: E731
        with mock.patch.object(api.time, "sleep") as pause:
            recues = self.repond(trop(b'{"retry_after": 2.5}'), trop(b"<html>une page d'erreur</html>"), {"id": "7"})
            self.assertEqual(api.publier("taches", "un message"), [{"id": "7"}])
            self.assertEqual((len(recues), [round(a.args[0], 1) for a in pause.call_args_list]), (3, [2.7, 1.2]))
            self.repond(*[trop(b"{}")] * 5)
            with self.assertRaises(api.Erreur):
                api.publier("taches", "un message")

    def test_une_commande_publie_par_un_autre_processus_avec_les_reglages_de_l_installation(self):
        self.regler_discord()
        with mock.patch.object(annonces.subprocess, "run") as lance:
            annonces.publish("taches", "un message")
        (commande,), options = lance.call_args
        self.assertEqual(commande[1:], ["-m", "atboard.discord.publier", "taches", "un message"])
        self.assertEqual((options["cwd"], options["env"]["ATBOARD_CONFIG"], options["check"]), (reglages.OUTIL, reglages.CONFIG, False))
        with mock.patch.object(annonces.subprocess, "run", side_effect=OSError("plus de processus")):
            self.assertIsNone(annonces.publish("taches", "un message"))  # n'arrête jamais une tâche

    def test_le_bilan_du_jour(self):
        self.regler_discord()
        recues = self.repond()
        taches = [{"nom": "t", "pr": 7, "session": True}, {"nom": "u", "session": False}]
        prs = [aides.pr("moyen", title="Verte", labels=[{"name": "risque:moyen"}], mergedAt=None), aides.pr(number=8, title="Rouge", statusCheckRollup=[aides.check(T, "FAILURE")], mergedAt=None),
               aides.pr(number=9, title="Brouillon", isDraft=True, mergedAt=None), aides.pr(number=6, title="Fusionnée", state="MERGED", mergedAt=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 60)))]  # fmt: skip
        attend = {"questions": [], "prs": [{"numero": 7, "titre": "Verte", "depuis": time.time() - 7300, "lien": "https://example.org/#ouvrir=t", "a_faire": ["accord explicite"]}]}
        with mock.patch.object(suivi, "lister", return_value=prs), mock.patch.object(sys, "argv", ["suivi", "--bilan"]), mock.patch.object(decider, "attentes", return_value=attend), \
                mock.patch.object(commun, "run", return_value=json.dumps(taches)):  # fmt: skip
            suivi.main()
        (_, adresse, corps, _), = recues
        texte = corps["content"]
        self.assertEqual((adresse, texte.splitlines()[0]), (f"{api.API}/channels/1001/messages", "## Bilan du jour — 1 fusionnée(s) en 24 h, 3 PR ouverte(s)"))
        self.assertEqual(texte.splitlines()[1:3], ["**Ce qui t'attend**", "- #7 **Verte** prête à décider, depuis 2 h, accord explicite ([ouvrir](<https://example.org/#ouvrir=t>))"])
        for attendu in ("- #8 Rouge — CI en échec", "- #9 Brouillon (brouillon)", "**Tâches sans PR** : u", "1 session(s) active(s)"):
            self.assertIn(attendu, texte)
        self.assertEqual(texte.count("Verte"), 1)  # ce qui l'attend ne se redit pas plus bas
        self.assertTrue(texte.endswith("Go libres sur la machine."), texte.splitlines()[-1])


class Salons(Discord):
    """discord/organiser.py : il crée ce qui manque, sous des noms que le projet choisit, et n'écrit aucun fichier."""

    def test_le_plan_et_ses_noms(self):
        self.assertEqual(list(organiser.plan()), list(SALONS))
        choisi = organiser.plan(["taches=Agents du projet", "module=mon  salon"])
        self.assertEqual((choisi["taches"][0], choisi["module"], choisi["alertes"][0]), ("agents-du-projet", ("mon-salon", ""), "alertes"))
        self.assertEqual(choisi["taches"][1], organiser.plan()["taches"][1])  # le sujet reste
        for faux in ("taches", "=nom", "Tâches=nom", "taches=", "taches=" + "x" * 101):
            with self.assertRaises(SystemExit):
                organiser.plan([faux])

    def existants(self):
        return [{"id": "50", "type": organiser.CATEGORIE_DISCORD, "name": "AUTRE"}, {"id": "1001", "type": organiser.TEXTE, "name": "un-autre-nom"},
                {"id": "77", "type": organiser.TEXTE, "name": "alertes"}, {"id": "78", "type": 2, "name": "brief"}]  # fmt: skip

    def test_ce_qui_existe_est_repris_ce_qui_manque_est_cree(self):
        self.regler_discord(salons={"taches": "1001"})
        recues = self.repond(self.existants(), {"id": "60"}, {"id": "61"}, {"id": "62"}, {"id": "63"})
        trouves = organiser.organiser("2001", organiser.plan(), dire=lambda _: None)
        # Réglé : repris malgré son autre nom. Du même nom : repris. Un salon vocal du même nom n'est pas le salon voulu.
        self.assertEqual(trouves, {"taches": "1001", "alertes": "77", "brief": "61", "relecture": "62", "idees": "63"})
        self.assertEqual([(m, a.removeprefix(api.API)) for m, a, _, _ in recues], [("GET", "/guilds/2001/channels")] + [("POST", "/guilds/2001/channels")] * 4)
        categorie, *crees = (corps for _, _, corps, _ in recues[1:])
        self.assertEqual(categorie, {"name": organiser.CATEGORIE, "type": organiser.CATEGORIE_DISCORD})
        self.assertEqual([(c["name"], c["type"], c["parent_id"]) for c in crees], [("brief", 0, "60"), ("relecture", 0, "60"), ("idées", 0, "60")])
        self.assertTrue(all(c["topic"] for c in crees))

    def test_a_l_essai_rien_n_est_cree(self):
        self.regler_discord(salons={})
        recues = self.repond(self.existants())
        dit = []
        trouves = organiser.organiser("2001", organiser.plan(["idees=boite"]), essai=True, dire=dit.append)
        self.assertEqual((trouves["alertes"], trouves["taches"], len(recues)), ("77", None, 1))
        self.assertEqual(dit, ["à créer : #tâches (taches)", "à créer : #brief (brief)", "à créer : #relecture (relecture)", "à créer : #boite (idees)"])

    def test_la_commande_affiche_les_reglages_a_recopier_et_n_ecrit_rien(self):
        self.regler_discord(salons={})
        self.repond([{"id": str(1000 + i), "type": 0, "name": nom} for i, (nom, _) in enumerate(organiser.plan().values(), 1)])
        avant = sorted(os.listdir(self.tmp))
        self.assertEqual(organiser.main(["--essai"]), 0)
        bloc = self.sortie.getvalue().split(" :\n", 1)[1].strip()
        self.assertEqual(bloc, '[discord]\nserveur = "2001"\n\n[discord.salons]\n' + "\n".join(f'{cle} = "{ident}"' for cle, ident in SALONS.items()))
        self.assertEqual(sorted(os.listdir(self.tmp)), avant)
        self.repond(urllib.error.HTTPError("u", 403, "x", {}, io.BytesIO(b"{}")))
        with self.assertRaises(SystemExit) as vu:
            organiser.main([])
        self.assertIn("Discord :", str(vu.exception.code))


class PointQuotidien(Discord):
    """discord/brief.py et discord/conso.py : les faits de LA machine et de SES comptes, sous leurs noms des réglages."""

    def test_les_comptes_paraissent_sous_leur_nom_et_leur_abonnement(self):
        self.assertEqual([conso.nom_de(c) for c in reglages.PROFILS], [f"{reglages.NOMS_COMPTES[c]} ({reglages.ABONNEMENTS[c]})" for c in reglages.PROFILS])
        jour = conso.jour_de()
        debut, fin = conso.fenetre(jour)
        self.assertEqual((conso.jour_de(debut.timestamp()), conso.jour_de(fin.timestamp() - 1), conso.jour_de(fin.timestamp())), (jour, jour, jour + dt.timedelta(days=1)))

    def test_la_consommation_d_un_jour(self):
        regler(self, CODEX_ACTIF=True)
        usage = {"claude-sonnet-5": {"inputTokens": 1000, "outputTokens": 200}}
        for champs in ({"compte": AUTRE}, {"compte": "parti"}, {}):  # un compte retiré depuis, une ligne d'avant les comptes
            journal.noter("brief", ok=True, modeles=usage, **champs)
        journal.noter("pr", ok=True, relecteur=AUTRE, jetons=[{"modeles": usage}])
        journal.noter("pr", ok=True, relecteur="parti", jetons=[{"modeles": usage}])
        journal.noter("pr", ok=True, jetons=[{"input_tokens": 5000, "cached_input_tokens": 4000, "output_tokens": 300}])
        defaut, autre = reglages.NOMS_COMPTES[DEFAUT], reglages.NOMS_COMPTES[AUTRE]
        with mock.patch.object(reglages, "JOURNAL_DISCORD", journal.FICHIER), mock.patch.object(journaux, "conversations", lambda: []), mock.patch.object(journaux, "sessions_codex", lambda: []):
            vu = conso.resume(conso.jour_de())
            self.assertEqual(set(vu["claude"]), {conso.nom_de(AUTRE), f"Point quotidien ({autre})", f"Point quotidien ({defaut})"})
            self.assertEqual(vu["claude"][f"Point quotidien ({defaut})"]["executions"], 2)
            self.assertEqual((vu["claude"][conso.nom_de(AUTRE)]["requetes"], vu["claude"][conso.nom_de(AUTRE)]["jetons_traites"]), (1, 1200))
            self.assertEqual(vu["codex"], {"relectures": {"executions": 1, "entree": 5000, "dont_cache": 4000, "sortie": 300}})
            self.assertNotIn("autres", vu)
            regler(self, CODEX_ACTIF=False)
            self.assertNotIn("codex", conso.resume(conso.jour_de()))
            self.assertEqual(conso.resume(conso.jour_de() - dt.timedelta(days=3))["claude"], {})

    def test_les_comptes_des_autres_connecteurs_y_sont(self):
        """Un second compte ChatGPT se range avec Codex ; Mistral et Gemini, chacun sous son nom, en jetons."""
        regler(self, AUTRES={"gpt": "chatgpt", "gem": "gemini"}, NOMS_COMPTES={**reglages.NOMS_COMPTES, "gem": "Gem"}, ABONNEMENTS={**reglages.ABONNEMENTS, "gem": "Pro"})
        for relecteur in ("gpt", "gem"):
            journal.noter("pr", ok=True, relecteur=relecteur, jetons=[{"input_tokens": 50, "cached_input_tokens": 40, "output_tokens": 3}])
        with mock.patch.object(reglages, "JOURNAL_DISCORD", journal.FICHIER), mock.patch.object(journaux, "conversations", lambda: []), mock.patch.object(journaux, "sessions_codex", lambda: []):
            vu = conso.resume(conso.jour_de())
        self.assertEqual((vu["claude"], vu["codex"]["relectures"]["entree"]), ({}, 50))
        self.assertEqual(vu["autres"], {"Gem (Pro)": {"sessions": 0, "requetes": 1, "jetons_traites": 93}})

    def test_les_quotas_lus_sur_la_machine(self):
        etats = {compte: f"{self.tmp}/{compte}.json" for compte in reglages.PROFILS}
        regler(self, CLAUDE_STATE=etats, SESSIONS_CODEX=f"{self.tmp}/codex", CODEX_ACTIF=True)
        commun.ecrire_json(etats[AUTRE], {"cachedUsageUtilization": {"fetchedAtMs": 1_900_000_000_000, "utilization": {"seven_day": {"utilization": 41, "resets_at": "2030-01-20T08:00:00Z"}}}})
        vu = brief.quotas()
        self.assertEqual(vu, {"claude": {conso.nom_de(AUTRE): {"semaine_pct": 41, "reinitialisation": "2030-01-20T08:00", "releve_le": "2030-03-17T17:46+00:00"}}})
        os.makedirs(f"{self.tmp}/codex/2030/01/15")
        with open(f"{self.tmp}/codex/2030/01/15/s.jsonl", "w", encoding="utf-8") as f:
            f.write('{"payload": {"rate_limits": {"second\n' + json.dumps({"timestamp": "2030-01-15T10:00:00Z", "payload": {"rate_limits": {"secondary": {"used_percent": 12}}}}) + "\n" + '{"payload": {"rate_limits": {}}}\n')
        self.assertEqual(brief.quotas()["codex"], {"nom": f"Codex ({reglages.ABONNEMENTS['codex']})", "semaine_pct": 12, "releve_le": "2030-01-15T10:00"})
        regler(self, CODEX_ACTIF=False)
        self.assertNotIn("codex", brief.quotas())

    def faits(self):
        return {"date": "lundi 15/01/2030", "projet": reglages.PROJET, "git": {"commits_24h": [{"sha": "a", "auteur": "x", "sujet": "feat: y"}], "fichiers_non_commites": 2, "non_pousses": "0"},
                "taches_des_agents": [{"nom": "t", "pr": 7, "titre": "Un titre", "ci": "CI ✓", "a_faire": ["accord explicite"]}, {"nom": "u"}], "idees": [], "relecture_de_nuit": None,
                "machine": {"memoire_disponible_Go": 6.4, "memoire_totale_Go": 15.6, "disque_occupe_pct": 61, "charge_1_5_15": ["0.1", "0.2", "0.3"]}, "quotas": {"claude": {}},
                "consommation_hier": {"jour": "2030-01-14", "claude": {"Principal (Claude Max)": {"cout_usd_api": 12.4}}}}  # fmt: skip

    def test_les_faits_tels_quels_quand_personne_ne_les_met_en_forme(self):
        texte = brief.brut(self.faits())
        for attendu in ("1 PR en cours, 1 tâche(s) sans PR", "- #7 Un titre — CI ✓ — accord explicite", "1 commit(s) en 24 h, 2 fichier(s) non commité(s)",
                        "6.4 Go libres sur 15.6, disque 61 %.", "Principal (Claude Max) 12 $"):  # fmt: skip
            self.assertIn(attendu, texte)
        couts = {"A": {"cout_usd_api": 12.4, "cout_inconnu": ["neuf"]}, "B": {"cout_usd_api": None, "cout_inconnu": ["neuf"], "jetons_traites": 58_000_000}}
        self.assertIn("A plus de 12 $, B 58 M jetons.", brief.brut({**self.faits(), "consommation_hier": {"claude": couts}}))
        self.assertIn("(équivalent API) : Gem (Pro) 3 M jetons.", brief.brut({**self.faits(), "consommation_hier": {"claude": {}, "autres": {"Gem (Pro)": {"requetes": 4, "jetons_traites": 3_100_000}}}}))
        self.assertIn("2 processus tué(s) faute de mémoire", brief.brut({**self.faits(), "machine": {**self.faits()["machine"], "processus_tues_faute_de_memoire_24h": 2}}))

    def test_claude_met_en_forme_pour_le_compte_par_defaut(self):
        regler(self, PROJET="Mon projet", MODELES={**reglages.MODELES, DEFAUT: ("opus", "sonnet")})
        rendu = mock.Mock(returncode=0, stderr="", stdout=json.dumps({"result": " **Chez les agents** : rien. ", "usage": {"input_tokens": 9}, "modelUsage": {}, "total_cost_usd": 0.01}))
        la = mock.patch.object(brief.systeme, "programme", lambda voulu: "/chemin/de/claude" if voulu == "claude" else None)
        la.start()
        self.addCleanup(la.stop)
        with mock.patch.object(brief.subprocess, "run", return_value=rendu) as lance, mock.patch.object(brief.systeme, "claude_env", lambda compte: {"COMPTE": compte}), mock.patch.object(sys, "argv", ["brief"]):
            self.assertEqual(brief.rediger(self.faits()), "**Chez les agents** : rien.")
        (commande,), options = lance.call_args
        self.assertEqual((commande[0], commande[commande.index("--model") + 1], commande[commande.index("--tools") + 1]), ("/chemin/de/claude", "sonnet", ""))
        self.assertEqual((options["env"], options["cwd"]), ({"COMPTE": DEFAUT}, brief.STATE))  # hors du dépôt du projet : son contexte n'est pas chargé
        self.assertTrue(options["input"].startswith("Tu rédiges le point quotidien du projet « Mon projet »"))
        note = commun.lire_json(journal.FICHIER)  # une seule ligne : elle se lit comme un JSON
        self.assertEqual((note["tache"], note["compte"], note["ok"]), ("brief", DEFAUT, True))
        refus = mock.Mock(returncode=0, stderr="", stdout=json.dumps({"is_error": True, "result": "Limite atteinte"}))
        with mock.patch.object(brief.subprocess, "run", return_value=refus), mock.patch.object(brief.systeme, "claude_env", lambda compte: {}):
            self.assertIsNone(brief.rediger(self.faits()))  # un refus n'est pas un point à publier

    def test_un_compte_qui_n_accepte_pas_le_modele_le_moins_cher(self):
        regler(self, MODELES={**reglages.MODELES, DEFAUT: ("opus",)})
        with mock.patch.object(brief.subprocess, "run", side_effect=OSError("absent")) as lance, mock.patch.object(brief.systeme, "claude_env", lambda compte: {}):
            self.assertIsNone(brief.rediger(self.faits()))
        commande = lance.call_args.args[0]
        self.assertEqual(commande[commande.index("--model") + 1], reglages.DEFAUTS_COMPTES[DEFAUT]["modele"])

    def test_le_point_part_dans_son_salon(self):
        self.regler_discord()
        recues = self.repond([{"content": "une idée", "timestamp": commun.now_iso()}, {"content": "trop vieille", "timestamp": "2001-01-01T00:00:00+00:00"}], {"id": "1"})
        with mock.patch.object(brief, "rediger", return_value="**Chez les agents** : rien."), mock.patch.object(brief, "git", lambda: self.faits()["git"]), mock.patch.object(brief, "taches", lambda: []), \
                mock.patch.object(brief, "attend", lambda: {"questions": [], "prs": []}), \
                mock.patch.object(brief, "consommation", lambda: None), mock.patch.object(brief, "quotas", lambda: {"claude": {}}), mock.patch.object(brief, "machine", lambda: self.faits()["machine"]), \
                mock.patch.object(sys, "argv", ["brief"]):  # fmt: skip
            brief.main()
        (_, lues, _, _), (methode, adresse, corps, _) = recues
        self.assertEqual((lues, methode, adresse), (f"{api.API}/channels/1005/messages?limit=50", "POST", f"{api.API}/channels/1003/messages"))
        self.assertRegex(corps["content"], r"^## Brief du \w+ \d\d/\d\d\n\*\*Chez les agents\*\* : rien\.$")
        self.assertEqual(len(os.listdir(f"{self.tmp}/discord/brief")), 1)

    def test_la_machine_sans_rien_supposer_d_elle(self):
        with mock.patch.object(brief.shutil, "which", return_value=None), mock.patch.object(brief, "sh", side_effect=AssertionError("aucune commande")):
            self.assertEqual(set(brief.machine()), {"memoire_disponible_Go", "memoire_totale_Go", "disque_occupe_pct", "charge_1_5_15"})
        tues = "x earlyoom[1]: sending SIGTERM to process 7\ny earlyoom[1]: mem avail: 5 %\nz earlyoom[1]: sending SIGKILL to process 8"
        with mock.patch.object(brief.shutil, "which", return_value="/usr/bin/earlyoom"), mock.patch.object(brief, "sh", return_value=tues):
            self.assertEqual(brief.machine()["processus_tues_faute_de_memoire_24h"], 2)


if __name__ == "__main__":
    unittest.main()
