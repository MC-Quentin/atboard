"""Les quotas des comptes, lus dans ce que disent leurs outils, et gardés pour la page comme pour le relevé des jetons.

    python3 -m unittest tests.test_quotas
"""

import contextlib
import json
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from atboard.moteurs import quotas
from atboard.relecture import conseil
from atboard.socle import commun, reglages, systeme
from atboard.versions import cartes, gardees
from atboard.versions import quotas as page

CLAUDE_QUOTA = quotas.claude_quota


class AvecQuotas(unittest.TestCase):
    """Un état à lui : aucun relevé de la machine ne se lit, ni ne s'écrit."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for objet, nom, valeur in ((reglages, "QUOTAS", f"{tmp.name}/quotas.json"), (quotas, "claude_quota", lambda compte: None)):
            self.poser(objet, nom, valeur)

    def poser(self, objet, nom, valeur):
        patch = mock.patch.object(objet, nom, valeur)
        patch.start()
        self.addCleanup(patch.stop)

    def garder(self, **releves):
        with quotas.tenir() as etat:
            etat["releves"], etat["essais"] = releves, {}


class Quotas(AvecQuotas):
    def test_chaque_fenetre_a_sa_duree(self):
        week = {"usedPercent": 29, "windowDurationMins": 10080, "resetsAt": 900}
        five = {"usedPercent": 3, "windowDurationMins": 300, "resetsAt": 500}
        want = {"releve": 100, "semaine": 29, "semaine_fin": 900, "fenetre": 3, "fenetre_fin": 500}
        self.assertEqual(quotas.codex_quota({"primary": five, "secondary": week}, 100), want)
        self.assertEqual(quotas.codex_quota({"primary": week, "secondary": None}, 100), {"releve": 100, "semaine": 29, "semaine_fin": 900})
        self.assertIsNone(quotas.codex_quota({}, 100))

    def test_une_fenetre_remise_a_zero_ne_compte_plus(self):
        now = time.time()
        codex = {"releve": 1, "semaine": 29, "semaine_fin": now + 99, "fenetre": 80, "fenetre_fin": now - 1}
        claude = {"principal": {"releve": 1, "semaine": 41, "semaine_fin": now - 1}, "second": None}
        self.garder(codex=codex)
        with mock.patch.object(quotas, "claude_quota", claude.get):
            self.assertEqual(quotas.quotas(), {"codex": {"releve": 1, "semaine": 29, "semaine_fin": now + 99}})

    def test_le_plus_recent_de_ce_qu_on_a_demande_et_de_ce_que_claude_code_a_note(self):
        fin = time.time() + 99
        note = {"principal": {"releve": 5, "semaine": 50, "semaine_fin": fin}, "second": {"releve": 5, "semaine": 50, "semaine_fin": fin}}
        self.garder(principal={"releve": 9, "semaine": 60, "semaine_fin": fin}, second={"releve": 1, "semaine": 40, "semaine_fin": fin})
        with mock.patch.object(quotas, "claude_quota", note.get):
            self.assertEqual({c: x["semaine"] for c, x in quotas.quotas().items()}, {"principal": 60, "second": 50})

    def test_seulement_les_limites_que_le_compte_a(self):
        now = time.time()
        fable = {"semaine": 29, "semaine_fin": now + 99}
        self.garder(principal={"releve": now, "semaine": 78, "semaine_fin": now + 99, "modeles": {"Fable": fable, "Vieux": {"semaine": 9, "semaine_fin": now - 1}}},
                    second={"releve": now, "fenetre": 0}, codex={"releve": now - 6 * 3600, "fenetre": 0})  # fmt: skip
        lues = quotas.quotas()
        self.assertEqual(lues["principal"], {"releve": now, "semaine": 78, "semaine_fin": now + 99, "modeles": {"Fable": fable}})
        self.assertEqual(lues["second"], {"releve": now, "fenetre": 0})  # une fenêtre de 5 h pas entamée n'a pas de fin
        self.assertNotIn("codex", lues)

    def test_le_releve_de_l_outil_claude(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(reglages, "CLAUDE_STATE", {"principal": f"{tmp}/a", "second": f"{tmp}/b"}):
            with open(f"{tmp}/a", "w", encoding="utf-8") as f:
                json.dump({"cachedUsageUtilization": {"fetchedAtMs": 1797400000250, "utilization": {
                    "five_hour": None, "seven_day": {"utilization": 41, "resets_at": "2026-12-22T09:00:00.250000+00:00"}, "limits": [
                        {"kind": "weekly_all", "percent": 41, "resets_at": "2026-12-22T09:00:00+00:00", "scope": None},
                        {"kind": "weekly_scoped", "percent": 29, "resets_at": "2026-12-22T09:00:00+00:00", "scope": {"model": {"display_name": "Fable"}}}]}}}, f)  # fmt: skip
            self.assertEqual(CLAUDE_QUOTA("principal"), {"semaine": 41, "semaine_fin": 1797930000, "releve": 1797400000, "modeles": {"Fable": {"semaine": 29, "semaine_fin": 1797930000}}})
            self.assertIsNone(CLAUDE_QUOTA("second"))
            with open(f"{tmp}/b", "w", encoding="utf-8") as f:
                json.dump({"cachedUsageUtilization": {"fetchedAtMs": None}}, f)
            self.assertIsNone(CLAUDE_QUOTA("second"))

    def test_la_commande_usage_de_claude(self):
        now = 1797709000  # 19/12/2026 19:36 UTC
        text = ("You are currently using your subscription\n\nCurrent session: 12% used · resets 9:30pm (UTC)\n"
                "Current week (all models): 63% used · day 6 of 7 · resets Dec 22, 9am (UTC)\nCurrent week (Fable): 22% used · resets Dec 22, 9am (UTC)\n"
                "\n  90%  Start fresh when you switch tasks")  # fmt: skip
        self.assertEqual(quotas.claude_usage(text, now), {"releve": now, "semaine": 63, "semaine_fin": 1797930000, "fenetre": 12, "fenetre_fin": 1797715800,
                                                          "modeles": {"Fable": {"semaine": 22, "semaine_fin": 1797930000}}})  # fmt: skip
        self.assertEqual(quotas.claude_usage("Current session: 0% used\nCurrent week (all models): 65% used · resets Jan 2, 4am (UTC)", now),
                         {"releve": now, "fenetre": 0, "semaine": 65, "semaine_fin": 1798862400})  # fmt: skip
        for autre in ("", "Unknown command: /usage", "Current week (all models): 65% used"):
            self.assertIsNone(quotas.claude_usage(autre, now))

    def test_un_appel_manque_garde_le_dernier_releve_et_ne_se_repete_pas(self):
        logs, week = [], "Current week (all models): 65% used · resets Jan 15, 9am (UTC)"
        self.garder(codex={"releve": 1})
        with mock.patch.object(commun, "dire", logs.append), mock.patch.object(quotas, "read_codex_limits", side_effect=ValueError("compte secret")) as read, \
                mock.patch.object(systeme, "codex", lambda: "/x/bin/codex"), \
                mock.patch.object(quotas, "read_claude_usage", side_effect=lambda acc: week if acc == "second" else ""):  # fmt: skip
            self.assertEqual((quotas.relever(), quotas.relever()), (["second"], []))
            gardes = commun.lire_json(reglages.QUOTAS)["releves"]
            self.assertEqual((read.call_count, gardes["codex"], gardes["second"]["semaine"]), (1, {"releve": 1}, 65))
        self.assertEqual(logs, ["quota codex : ValueError", "quota principal : pas de réponse"])  # jamais le contenu

    def releves(self, **reglages_):
        """Ce qu'un relevé demande, et à qui, sous ces réglages ; puis ce que la page en reçoit."""
        demandes, logs, week = [], [], "Current week (all models): 65% used · resets Jan 15, 9am (UTC)"
        limites = {"primary": {"usedPercent": 29, "windowDurationMins": 10080, "resetsAt": time.time() + 99}}
        self.garder()
        with mock.patch.object(commun, "dire", logs.append), \
                mock.patch.object(quotas, "read_codex_limits", side_effect=lambda compte: demandes.append(compte) or limites), \
                mock.patch.object(quotas, "read_claude_usage", side_effect=lambda acc: demandes.append(acc) or week), \
                mock.patch.object(quotas, "claude_usage", lambda text, now: {"releve": now, "semaine": 65, "semaine_fin": now + 99}), \
                contextlib.ExitStack() as pile:  # fmt: skip
            for nom, valeur in reglages_.items():
                pile.enter_context(mock.patch.object(reglages, nom, valeur))
            quotas.relever()
            return demandes, sorted(quotas.quotas()), logs

    def test_un_quota_par_compte_de_l_installation(self):
        trois = {"a": "/h/.claude", "b": "/h/.claude-b", "c": "/h/.claude-c"}
        with mock.patch.object(systeme, "codex", lambda: None):
            self.assertEqual(self.releves(PROFILS=trois), (["a", "b", "c"], ["a", "b", "c"], []))
            self.assertEqual(self.releves(PROFILS={"seul": "/h/.claude"}), (["seul"], ["seul"], []))

    def test_codex_seulement_s_il_sert_ici_et_s_il_est_installe(self):
        with mock.patch.object(systeme, "codex", lambda: "/x/bin/codex"):
            self.assertEqual(self.releves(), (["codex", "principal", "second"], ["codex", "principal", "second"], []))
            self.assertEqual(self.releves(CODEX_ACTIF=False), (["principal", "second"], ["principal", "second"], []))
        with mock.patch.object(systeme, "codex", lambda: None):  # pas sur cette machine : rien n'est demandé, et rien n'est dit
            self.assertEqual(self.releves(), (["principal", "second"], ["principal", "second"], []))
        self.garder(codex={"releve": 1, "semaine": 29, "semaine_fin": time.time() + 99})
        self.assertEqual(list(quotas.quotas()), ["codex"])
        with mock.patch.object(reglages, "CODEX_ACTIF", False):  # un relevé d'avant le réglage ne se montre plus
            self.assertEqual(quotas.quotas(), {})

    def test_seuls_les_comptes_voulus_et_plus_souvent_pres_de_la_limite(self):
        demandes, now = [], time.time()
        dit = lambda compte: demandes.append(compte) or ""  # noqa: E731
        with mock.patch.object(quotas, "read_claude_usage", side_effect=dit), mock.patch.object(commun, "dire"), mock.patch.object(systeme, "codex", lambda: None):
            for part, presse, attendu in ((10, True, 1), (80, True, 2), (80, False, 1)):
                demandes.clear()
                self.garder(principal={"releve": now, "semaine": part, "semaine_fin": now + 9999})
                for passe in (0, quotas.PRESSE + 1):
                    with mock.patch.object(quotas.time, "time", lambda passe=passe: now + passe):
                        quotas.relever(["principal"], presse)
                self.assertEqual(demandes, ["principal"] * attendu, (part, presse))
            quotas.redemander()  # un compte vient de se connecter
            quotas.relever(["principal"])
            self.assertEqual(len(demandes), 2)

    def test_la_limite_la_plus_serree_et_celle_d_un_modele_pour_qui_l_emploie(self):
        lu = {"releve": 1, "fenetre": 40, "fenetre_fin": 5, "semaine": 70, "semaine_fin": 6, "modeles": {"Fable": {"semaine": 93, "semaine_fin": 7}}}
        self.assertEqual(quotas.serree(lu, "claude-opus-5-6"), (70, 6, "semaine", "de sa semaine"))
        self.assertEqual(quotas.serree(lu, "claude-fable-5-2"), (93, 7, "Fable", "de sa semaine avec Fable"))
        self.assertEqual((quotas.bientot(lu, "opus"), quotas.bientot(lu, "fable").cle, quotas.serree(None), quotas.serree({"releve": 1})), (None, "Fable", None, None))

    def test_la_page_ne_demande_rien_a_l_essai(self):
        with mock.patch.object(quotas, "relever", return_value=["principal"]) as releve, mock.patch.object(gardees, "expire_payload") as neuf:
            with mock.patch.object(reglages, "ESSAI", True):
                page.refresh_quotas()
            self.assertFalse(releve.called or neuf.called)
            page.refresh_quotas()
            self.assertTrue(releve.called and neuf.called)

    def test_un_etat_illisible_est_un_etat_vide(self):
        for contenu in ("{", "[]", '{"releves": 3, "essais": null}'):
            commun.ecrire(reglages.QUOTAS, contenu)
            self.assertEqual((quotas.quotas(), quotas._lire()), ({}, {"essais": {}, "releves": {}, "dits": {}}))

    def test_chaque_releve_dans_l_unite_et_le_dossier_de_son_compte(self):
        done = mock.Mock(returncode=0, stdout=json.dumps({"result": "Current session: 3% used"}))
        with mock.patch.object(subprocess, "run", return_value=done) as run, mock.patch.object(reglages, "DOMICILE", "/home/outil"):
            self.assertEqual(quotas.read_claude_usage("second"), "Current session: 3% used")
            cmd = run.call_args[0][0]
            self.assertTrue({"--unit=atboard-quota-second", f"--slice={reglages.SLICE}", "--setenv=HOME=/home/outil", f"--setenv=CLAUDE_CONFIG_DIR={reglages.PROFILS['second']}"} <= set(cmd))
            self.assertEqual(cmd[cmd.index(reglages.CLAUDE):][:3], [reglages.CLAUDE, "-p", "/usage"])
            quotas.read_claude_usage(reglages.COMPTE_DEFAUT)  # le dossier que Claude Code prend de lui-même : rien à lui dire
            self.assertEqual([x for x in run.call_args[0][0] if "CLAUDE_CONFIG_DIR" in x], [])
        self.assertEqual(quotas.UNITE, f"{reglages.PREFIXE}-quota-{{}}")  # le préfixe de l'installation
        with mock.patch.object(systeme, "codex", lambda: None):
            self.assertIsNone(quotas.read_codex_limits())  # Codex absent : aucune unité n'est lancée

    def test_l_occupation_des_comptes_de_l_installation(self):
        procs = [(reglages.WT_PREFIXES[0] + "x/app", "second", ["claude"]), (reglages.WT_PREFIXES[0] + "y", "second", ["claude", "remote-control"]), ("/ailleurs", "principal", ["claude"])]
        with mock.patch.object(systeme, "peuple", lambda unite: unite == reglages.RC_UNITE.format("second")), mock.patch.object(quotas, "quotas", return_value={}), \
                mock.patch.object(cartes.releve, "lire", return_value={"comptes": {"second": {"jour": 3}}}):  # fmt: skip
            self.assertEqual(cartes.agents_info(procs, True)["comptes"], {
                "principal": {"sessions": 0, "capacite": 4, "serveur": False, "conso": None},
                "second": {"sessions": 1, "capacite": 2, "serveur": True, "conso": {"jour": 3}}, "codex": {"sessions": 0, "occupe": True, "conso": None}})  # fmt: skip
            with mock.patch.object(reglages, "CODEX_ACTIF", False):  # sans Codex : ni son carré, ni la branche qu'on lui prêterait
                self.assertNotIn("codex", cartes.agents_info(procs, True)["comptes"])
                self.assertIsNone(conseil.compte_de("codex/x", None, None))
            self.assertEqual(conseil.compte_de("codex/x", None, None), "codex")
            self.assertEqual(conseil.compte_de("tache/x", None, {"compte": "second", "conversation": {"compte": "principal"}}), "principal")

    def test_relecture_codex_en_cours(self):
        for argv in (["node", "/x/bin/codex", "exec", "--json"], ["/x/codex/codex", "-c", "a=b", "exec"], ["codex", "exec"]):
            self.assertTrue(systeme.is_codex_exec(argv))
        for argv in (["/x/codex", "app-server"], ["bash", "-c", "codex exec"], ["vim", "codex"], ["node"], []):
            self.assertFalse(systeme.is_codex_exec(argv))


if __name__ == "__main__":
    unittest.main()
