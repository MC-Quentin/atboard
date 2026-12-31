"""Ce que consomment les comptes et les tâches : les prix, la lecture des journaux, le relevé au fil de l'eau.

    python3 -m unittest discover -s tests -t .
"""

import contextlib
import datetime as dt
import glob
import io
import json
import os
import re
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from atboard.discord import conso
from atboard.jetons import journaux, prix, releve
from atboard.relecture import conseil
from atboard.socle import commun, depot, reglages
from atboard.versions import historique
from tests import DEPOT, NODE, OUTIL, lire

OPUS, FABLE, HAIKU = "claude-opus-5-5", "claude-fable-5-2", "claude-haiku-5-5"
MAINTENANT = 1_797_699_600  # 19/12/2026 17:00 UTC
# Claude Code range les conversations d'un dossier sous son chemin, ponctuation en tirets : un worktree de tâche, le dépôt principal.
WT, MAIN = (re.sub(r"[^A-Za-z0-9]", "-", chemin) for chemin in (reglages.WT_PREFIXES[0], reglages.MAIN))


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat().replace("+00:00", "Z")


def message(ident, t, relus=0, ecrits=0, modele=OPUS, lus=0, heure=0, cinq=0, **usage):
    usage = {"input_tokens": lus, "cache_creation_input_tokens": heure + cinq, "cache_read_input_tokens": relus, "output_tokens": ecrits,
             "cache_creation": {"ephemeral_1h_input_tokens": heure, "ephemeral_5m_input_tokens": cinq}, **usage}  # fmt: skip
    return json.dumps({"type": "assistant", "timestamp": iso(t), "message": {"id": f"msg_{ident}", "model": modele, "usage": usage}}, separators=(",", ":")) + "\n"


class Prix(unittest.TestCase):
    def test_les_prix_publies_par_anthropic(self):
        """platform.claude.com/docs/en/about-claude/pricing, 24/12/2026 : entrée, écriture 5 min, écriture 1 h, relecture, sortie ($ par million)."""
        for tarif, attendus in {FABLE: (8, 10, 16, 0.20, 40), "claude-fable-5-1": (10, 12.5, 20, 0.25, 50), OPUS: (4, 5, 8, 0.20, 20), "claude-opus-5-6": (4, 5, 8, 0.20, 20), "claude-sonnet-5-6": (2, 2.5, 4, 0.10, 10), "claude-opus-5": (5, 6.25, 10, 0.50, 25),
                                "claude-sonnet-5-5": (2, 2.5, 4, 0.10, 10), "claude-sonnet-5": (2, 2.5, 4, 0.20, 10), HAIKU: (0.10, 0.125, 0.20, 0.01, 0.50),
                                f"{HAIKU}:long": (0.50, 0.625, 1, 0.05, 2.50)}.items():  # fmt: skip
            for rang, attendu in enumerate(attendus):
                self.assertAlmostEqual(sum(prix.cout(tarif, [1_000_000 if k == rang else 0 for k in range(5)])), attendu, msg=f"{tarif} {rang}")

    def test_le_tarif_d_un_appel(self):
        self.assertEqual(prix.tarif(f"{OPUS}[1m]", [0] * 5), OPUS)
        self.assertEqual(prix.tarif("claude-haiku-4-5-20251001", [0] * 5), "claude-haiku-4-5")
        self.assertEqual(prix.tarif(HAIKU, [1, 0, 0, 100_000, 9]), f"{HAIKU}:long")  # ce qui est relu compte dans la longueur
        self.assertEqual(prix.tarif(HAIKU, [0, 0, 0, 100_000, 9]), HAIKU)
        self.assertEqual(prix.tarif(OPUS, [900_000, 0, 0, 0, 0]), OPUS)
        self.assertEqual(prix.tarif(OPUS, [0] * 5, "fast"), f"{OPUS}:rapide")
        for modele in (OPUS, "claude-opus-5-6"):
            self.assertEqual(sum(prix.cout(f"{modele}:rapide", [1_000_000, 0, 0, 0, 0])), 8)

    def test_un_prix_inconnu_n_est_jamais_zero(self):
        self.assertIsNone(prix.cout("claude-neuf-6", [1] * 5))
        seul = prix.bilan({"claude-neuf-6": [0, 0, 10, 80, 10]})
        self.assertEqual((seul["traites"], seul["cout"], seul["part_cout"], seul["sans_prix"]), (100, None, None, ["claude-neuf-6"]))
        mele = prix.bilan({"claude-neuf-6": [0, 0, 0, 1, 0], OPUS: [0, 0, 0, 0, 1_000_000], f"{HAIKU}:long": [0] * 5})
        self.assertEqual((mele["cout"], mele["sans_prix"]), (20, ["claude-neuf-6"]))

    def test_un_modele_a_deux_tarifs_tient_sur_une_ligne(self):
        lignes = prix.par_modele({HAIKU: [0, 0, 0, 0, 1_000_000], f"{HAIKU}:long": [0, 0, 0, 0, 1_000_000], OPUS: [0, 0, 0, 1_000_000, 0], "neuf": [0] * 5})
        self.assertEqual([(x["modele"], x["traites"], x["cout"]) for x in lignes], [(HAIKU, 2_000_000, 3.0), (OPUS, 1_000_000, 0.2)])


class Avec_des_journaux(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = self.tmp.name
        for patch in (mock.patch.object(reglages, "PROFILS", {c: f"{t}/{c}" for c in reglages.PROFILS}), mock.patch.object(reglages, "SESSIONS_CODEX", f"{t}/codex"),
                      mock.patch.object(reglages, "JOURNAL_DISCORD", f"{t}/journal.jsonl"), mock.patch.object(reglages, "JETONS", f"{t}/jetons"),
                      mock.patch.object(reglages, "REGISTRE", f"{t}/taches"), mock.patch.object(time, "time", lambda: self.now), mock.patch.object(commun, "dire", lambda *_: None),
                      mock.patch.object(depot, "worktrees", lambda: self.worktrees)):  # fmt: skip
            patch.start()
            self.addCleanup(patch.stop)
        self.now, self.worktrees = MAINTENANT, []

    def ecrire(self, chemin, texte, mode="w", t=None):
        chemin = f"{self.tmp.name}/{chemin}"
        os.makedirs(os.path.dirname(chemin), exist_ok=True)
        with open(chemin, mode, encoding="utf-8") as f:
            f.write(texte)
        os.utime(chemin, (t or self.now, t or self.now))
        return chemin

    def tache(self, nom="route"):
        return releve.de_tache(releve.relever(), nom)


class Releve(Avec_des_journaux):
    def test_toutes_les_conversations_d_une_tache(self):
        """Reprise, sous-agents, l'autre compte : une seule somme. Un message a une ligne par bloc, et compte une fois."""
        self.ecrire(f"principal/projects/{WT}route/a.jsonl", message("1", self.now - 9000, 100, 10) * 2 + '{"type":"user","message":"assistant usage"}\n' + message("0", self.now, 5, 5, "<synthetic>"))
        self.ecrire(f"principal/projects/{WT}route/a/subagents/agent-1.jsonl", message("1", self.now - 8999, 100, 10) + message("2", self.now - 8000, 50, 5))  # il recopie celui dont il part
        self.ecrire(f"principal/projects/{WT}route/b.jsonl", message("3", self.now - 60, 200, 20, FABLE))
        self.ecrire(f"second/projects/{WT}route/c.jsonl", message("4", self.now - 30, 300, 30))
        self.ecrire(f"principal/projects/{WT}route-2/d.jsonl", message("5", self.now, 7, 7))
        t = self.tache()
        self.assertEqual((t["traites"], t["cache"], t["ecrits"], t["conversations"], t["debut"]), (715, 650, 65, 3, self.now - 9000))
        self.assertEqual([(x["compte"], x["modele"], x["traites"]) for x in t["lignes"]], [("principal", FABLE, 220), ("principal", OPUS, 165), ("second", OPUS, 330)])

    def test_au_fil_de_l_eau(self):
        chemin = f"principal/projects/{WT}route/a.jsonl"
        self.ecrire(chemin, message("1", self.now, 100, 10))
        self.assertEqual(self.tache()["traites"], 110)
        suite = message("2", self.now, 300, 30)
        self.ecrire(chemin, suite[:60], "a")
        self.assertEqual(self.tache()["traites"], 110)  # une ligne en cours d'écriture attend
        self.ecrire(chemin, suite[60:] + message("2", self.now, 300, 30), "a")
        with mock.patch.object(journaux, "appel_claude", side_effect=journaux.appel_claude) as lu:
            self.assertEqual(self.tache()["traites"], 440)
            self.assertEqual(lu.call_count, 2)  # ce qui s'est ajouté, et rien d'autre
            self.assertEqual(self.tache()["traites"], 440)
            self.assertEqual(lu.call_count, 2)
        self.ecrire(chemin, message("3", self.now, 1, 1))  # réécrit plus court : relu en entier
        self.assertEqual(self.tache()["traites"], 2)

    def test_une_tache_garde_ses_chiffres_quand_claude_code_efface_ses_journaux(self):
        chemin = self.ecrire(f"principal/projects/{WT}route/a.jsonl", message("1", self.now, 100, 10))
        hors = self.ecrire(f"principal/projects/{MAIN}/s.jsonl", message("2", self.now, 100, 10))
        releve.relever()
        os.unlink(chemin)
        os.unlink(hors)
        self.now += 400 * 86400
        self.assertEqual((self.tache()["traites"], releve.lire()["conversations"]), (110, {}))
        with mock.patch.object(commun, "ecrire_json") as ecrit:
            releve.relever()
        self.assertEqual(ecrit.call_count, 1)  # rien de neuf : le résumé seul, qui avance avec l'heure

    def passees(self, *prs):
        """Ce que coûtent ces PR closes, (branche, heure) chacune."""
        closes = [{"number": n, "title": "t", "headRefName": branche, "state": "CLOSED", "headRefOid": "x" * 40, "url": "u", "closedAt": iso(t)} for n, (branche, t) in enumerate(prs)]
        return [(q["jetons"] or {}).get("traites") for q in historique.past_prs(closes, [{"s": "x" * 12, "p": []}], set(), releve.relever())]

    def test_deux_taches_du_meme_nom_ont_chacune_leur_cout(self):
        """Déjà retirées toutes les deux au premier relevé : leurs fiches ont disparu, seules leurs dates les séparent."""
        jour = 86400
        self.ecrire(f"principal/projects/{WT}retouches/a.jsonl", message("1", self.now - 5 * jour, 100, 10))
        self.ecrire(f"principal/projects/{WT}retouches/b.jsonl", message("2", self.now - 2 * jour, 1, 1))
        self.assertEqual(self.passees(("tache/retouches", self.now - 4 * jour), ("tache/retouches", self.now - jour)), [110, 2])
        self.ecrire("taches/retouches.json", json.dumps({"cree": iso(self.now - 3600)}))  # une troisième prend le nom
        self.assertIsNone(self.tache("retouches"))  # rien encore : surtout pas les chiffres des deux autres
        self.ecrire(f"principal/projects/{WT}retouches/c.jsonl", message("3", self.now, 3, 3))
        self.assertEqual(self.tache("retouches")["traites"], 6)

    def test_une_branche_renommee_garde_son_cout(self):
        self.ecrire(f"principal/projects/{WT}route/a.jsonl", message("1", self.now - 60, 100, 10))
        self.worktrees = [{"nom": "route", "branche": "feat/autre-nom", "chemin": "x"}, {"nom": "autre", "branche": "tache/autre", "chemin": "y"}]
        self.assertEqual(releve.relever()["branches"], {"feat/autre-nom": ["route"]})
        self.worktrees = []  # la PR fusionnée, le worktree est retiré
        self.assertEqual(self.passees(("feat/autre-nom", self.now)), [110])
        with mock.patch.object(depot, "worktrees", side_effect=RuntimeError("git")):
            self.assertEqual(releve.relever()["branches"], {"feat/autre-nom": ["route"]})

    def test_une_fenetre_glissante_n_oublie_aucun_appel(self):
        """À 14 h 05, l'appel d'hier 14 h 50 compte ; celui d'hier 13 h 50 non."""
        self.now = MAINTENANT + 300
        self.ecrire(f"principal/projects/{MAIN}/s.jsonl", "".join(message(str(k), self.now - 86400 + ecart, 0, n) for k, (ecart, n) in enumerate(((2700, 1), (10, 10), (-900, 100)))))
        self.assertEqual(releve.relever()["comptes"]["principal"]["jour"]["traites"], 11)
        self.now += 6 * 86400 - 5
        self.assertEqual(releve.relever()["comptes"]["principal"]["semaine"]["traites"], 11)

    def test_un_compte_sur_24_heures_et_sur_7_jours(self):
        """Ce que `claude -p` et `codex exec` font sans conversation enregistrée (point quotidien, relectures) compte aussi."""
        self.ecrire(f"principal/projects/{MAIN}/s.jsonl", message("1", self.now - 3 * 86400, 0, 1_000_000) + message("2", self.now - 60, 0, 100_000) + message("3", self.now - 9 * 86400, 0, 7))
        self.ecrire(f"principal/projects/{MAIN}/vieux.jsonl", message("4", self.now, 0, 5), t=self.now - 9 * 86400)  # plus rien depuis 8 jours : pas ouvert
        brief = {"claude-sonnet-5-5": {"inputTokens": 2, "outputTokens": 2648, "cacheReadInputTokens": 0, "cacheCreationInputTokens": 21386, "cacheCreationEphemeral1hInputTokens": 21386, "costUSD": 0.112028}}
        lignes = [{"quand": iso(self.now - 60), "tache": "brief", "modeles": brief}, {"quand": iso(self.now - 60), "tache": "relecture_pr", "relecteur": "codex", "jetons": [{"input_tokens": 1000, "cached_input_tokens": 900, "output_tokens": 50}]},
                  {"quand": iso(self.now - 60), "tache": "relecture_pr", "relecteur": "second", "jetons": [{"input_tokens": 10, "cached_input_tokens": 5, "output_tokens": 1, "modeles": {OPUS: {"outputTokens": 1}}}]},
                  {"quand": iso(self.now - 60), "tache": "relecture_pr", "relecteur": "codex", "ok": False}]  # fmt: skip
        self.ecrire("journal.jsonl", "illisible\n" + "".join(json.dumps(x) + "\n" for x in lignes))
        c = releve.relever()["comptes"]
        self.assertEqual((c["principal"]["jour"]["traites"], c["principal"]["semaine"]["traites"]), (100_000 + 24036, 1_100_000 + 24036))
        self.assertAlmostEqual(c["principal"]["jour"]["cout"], 2 + 0.112, places=3)  # le point quotidien : ce que `claude` annonce, au compte par défaut
        self.assertEqual([x["modele"] for x in c["principal"]["semaine"]["modeles"]], [OPUS, "claude-sonnet-5-5"])
        self.assertEqual({k: c["codex"]["jour"][k] for k in ("traites", "cache", "nouveaux", "ecrits", "cout")}, {"traites": 1050, "cache": 900, "nouveaux": 100, "ecrits": 50, "cout": None})
        self.assertEqual([(x["modele"], x["traites"]) for x in c["second"]["jour"]["modeles"]], [(OPUS, 1)])

    def test_codex_n_ecrit_que_des_totaux(self):
        def compte(t, entree, cache, sortie, dernier=None):
            total, der = ({"input_tokens": e, "cached_input_tokens": c, "output_tokens": s} for e, c, s in ((entree, cache, sortie), dernier or (entree, cache, sortie)))
            return json.dumps({"timestamp": iso(t), "type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": total, "last_token_usage": der}}}) + "\n"

        modele = json.dumps({"timestamp": iso(self.now), "type": "turn_context", "payload": {"model": "gpt-6.3-astra"}}) + "\n"
        # Une session reprise : son premier total n'est pas à elle. Le même compteur redit ne compte pas.
        self.ecrire("codex/2026/12/19/r.jsonl", modele + compte(self.now, 5000, 4000, 300, (100, 60, 5)) + compte(self.now, 5000, 4000, 300))
        releve.relever()
        self.ecrire("codex/2026/12/19/r.jsonl", compte(self.now, 5400, 4300, 310), "a")
        jour = releve.relever()["comptes"]["codex"]["jour"]
        self.assertEqual([jour[k] for k in ("cache", "nouveaux", "ecrits")], [360, 140, 15])
        self.assertEqual([x["modele"] for x in jour["modeles"]], ["gpt-6.3-astra"])

    def test_sans_codex_ses_journaux_ne_sont_pas_lus(self):
        """`[codex] actif = false` : ni son dossier, ni ses relectures, ni son carré."""
        self.ecrire("codex/2026/12/19/r.jsonl", json.dumps({"timestamp": iso(self.now), "type": "event_msg", "payload": {"type": "token_count", "info": {
            "total_token_usage": {"input_tokens": 500, "cached_input_tokens": 400, "output_tokens": 30}, "last_token_usage": {"input_tokens": 500, "cached_input_tokens": 400, "output_tokens": 30}}}}) + "\n")  # fmt: skip
        self.ecrire("journal.jsonl", json.dumps({"quand": iso(self.now - 60), "tache": "relecture_pr", "relecteur": "codex", "jetons": [{"input_tokens": 1000, "cached_input_tokens": 900, "output_tokens": 50}]}) + "\n")
        self.ecrire(f"principal/projects/{WT}route/a.jsonl", message("1", self.now, 100, 10))
        self.assertEqual(releve.relever()["comptes"]["codex"]["jour"]["traites"], 530 + 1050)
        with mock.patch.object(reglages, "CODEX_ACTIF", False):
            self.assertEqual(list(journaux.sessions_codex()), [])
            resume = releve.relever()  # il servait, il ne sert plus : ce qu'on en gardait part sans bruit
            self.assertEqual((list(resume["comptes"]), self.tache()["traites"]), (list(reglages.PROFILS), 110))
            garde = commun.lire_json(f"{reglages.JETONS}/journaux.json")
            self.assertNotIn("codex", json.dumps(garde["fichiers"]))
            self.assertEqual(([*resume["jours"]], garde["jours"]["codex"] != {}), ([*reglages.PROFILS], True))  # ses jours passés l'attendent, sans se montrer

    def test_des_comptes_sans_nom_particulier(self):
        """Trois comptes nommés autrement : le point quotidien d'avant qu'on note le compte est au premier, et rien ne tient à un nom."""
        t, trois = self.tmp.name, ("alpha", "beta", "gamma")
        with mock.patch.object(reglages, "PROFILS", {c: f"{t}/{c}" for c in trois}), mock.patch.object(reglages, "COMPTE_CLAUDE", "alpha"):
            for rang, compte in enumerate(trois, 1):
                self.ecrire(f"{compte}/projects/{WT}route/{compte}.jsonl", message(str(rang), self.now - 60, 0, rang))
            un = {OPUS: {"outputTokens": 100}}
            lignes = [{"tache": "brief", "modeles": un}, {"tache": "brief", "compte": "gamma", "modeles": un}, {"tache": "brief", "compte": "delta", "modeles": un},
                      {"tache": "relecture_pr", "relecteur": "beta", "jetons": [{"modeles": un}]}, {"tache": "relecture_pr", "relecteur": "delta", "jetons": [{"modeles": un}]}]  # fmt: skip
            self.ecrire("journal.jsonl", "".join(json.dumps({"quand": iso(self.now - 60), **x}) + "\n" for x in lignes))
            self.assertEqual([compte for _, compte, _, _ in journaux.automatismes()], ["alpha", "gamma", "delta", "beta", "delta"])
            resume = releve.relever()
            self.assertEqual({c: x["jour"]["traites"] for c, x in resume["comptes"].items()}, {"alpha": 101, "beta": 102, "gamma": 103, "codex": 0})  # « delta » n'est plus de l'installation
            self.assertEqual([(x["compte"], x["traites"]) for x in releve.de_tache(resume, "route")["lignes"]], [("alpha", 1), ("beta", 2), ("gamma", 3)])
            sortie = io.StringIO()
            with contextlib.redirect_stdout(sortie):
                self.assertEqual(releve.cmd_jetons([]), 0)
        self.assertEqual([ligne.split()[:2] for ligne in sortie.getvalue().splitlines()[:8]], [[c, f] for c in (*trois, "codex") for f in releve.FENETRES])

    def test_les_jours_d_un_compte_restent_quand_ses_journaux_partent(self):
        jour = lambda t: time.strftime("%Y-%m-%d", time.localtime(t))  # noqa: E731
        vieux = self.now - 20 * 86400
        chemin = self.ecrire(f"principal/projects/{WT}route/a.jsonl", message("1", self.now, 100, 10))
        hors = f"principal/projects/{MAIN}/s.jsonl"
        self.ecrire(hors, message("2", vieux, 0, 1_000_000), t=vieux)  # trop vieux pour les fenêtres, pas pour l'histoire
        self.ecrire("journal.jsonl", json.dumps({"quand": iso(self.now), "tache": "relecture_pr", "relecteur": "principal", "jetons": [{"modeles": {OPUS: {"outputTokens": 7}}}]}) + "\n")
        attendu = {jour(vieux): {"autres": [1_000_000, 20.0]}, jour(self.now): {"taches": [110, mock.ANY], "relectures": [7, mock.ANY]}}
        for _ in range(2):  # le second passage n'ajoute rien
            self.assertEqual(releve.relever()["jours"]["principal"], attendu)
        os.unlink(chemin)
        self.ecrire(hors, message("3", self.now, 0, 5), "a")  # rouverte après trois semaines : relue du début, comptée une fois
        jours = releve.relever()["jours"]["principal"]
        self.assertEqual((jours[jour(vieux)]["autres"][0], jours[jour(self.now)]["autres"][0], jours[jour(self.now)]["taches"][0]), (1_000_000, 5, 110))
        self.now += 100 * 86400
        self.assertEqual(releve.relever()["jours"]["principal"], {})  # gardés, plus montrés

    def test_le_premier_releve_compte_aussi_les_debuts_d_une_conversation_reprise(self):
        """Commencée il y a vingt jours, reprise aujourd'hui : son journal est récent, ses premiers appels ne le sont pas."""
        jour = lambda t: time.strftime("%Y-%m-%d", time.localtime(t))  # noqa: E731
        vieux = self.now - 20 * 86400
        for rang, chemin in enumerate((f"{WT}route/a.jsonl", f"{MAIN}/s.jsonl")):
            self.ecrire(f"principal/projects/{chemin}", message(f"v{rang}", vieux, 0, 1000) + message(f"n{rang}", self.now, 0, 7))
        attendu = {jour(vieux): {"taches": [1000, mock.ANY], "autres": [1000, mock.ANY]}, jour(self.now): {"taches": [7, mock.ANY], "autres": [7, mock.ANY]}}
        for _ in range(2):
            self.assertEqual(releve.relever()["jours"]["principal"], attendu)
        # Un relevé d'avant les jours, et un journal qui s'est allongé depuis : ni trou, ni double.
        garde = f"{reglages.JETONS}/journaux.json"
        commun.ecrire_json(garde, {k: v for k, v in commun.lire_json(garde).items() if k != "jours"})
        self.ecrire(f"principal/projects/{MAIN}/s.jsonl", message("n9", self.now, 0, 3), "a")
        attendu[jour(self.now)]["autres"] = [10, mock.ANY]
        self.assertEqual(releve.relever()["jours"]["principal"], attendu)

    def test_les_jours_restent_quand_le_dernier_journal_part(self):
        chemin = self.ecrire(f"principal/projects/{MAIN}/s.jsonl", message("1", self.now, 0, 50))
        avant = releve.relever()["jours"]["principal"]
        os.unlink(chemin)
        for _ in range(3):
            self.assertEqual((releve.relever()["jours"]["principal"], len(avant)), (avant, 1))
        self.assertEqual(commun.lire_json(f"{reglages.JETONS}/journaux.json")["fichiers"], {})

    def test_un_releve_d_avant_les_jours_les_retrouve_sans_perdre_ses_taches(self):
        chemin = self.ecrire(f"principal/projects/{WT}partie/a.jsonl", message("1", self.now, 100, 10))
        self.ecrire(f"principal/projects/{WT}route/b.jsonl", message("2", self.now, 200, 20))
        releve.relever()
        os.unlink(chemin)
        garde = f"{reglages.JETONS}/journaux.json"
        commun.ecrire_json(garde, {k: v for k, v in commun.lire_json(garde).items() if k != "jours"})
        resume = releve.relever()
        self.assertEqual([x["taches"][0] for x in resume["jours"]["principal"].values()], [220])  # ce qui se lit encore
        self.assertEqual(releve.de_tache(resume, "partie")["traites"], 110)

    def test_codex_dans_une_tache_compte_pour_elle_une_fois(self):
        """Son journal à lui dit le dossier ; celui que l'outil tient pour la page ne se compte pas."""
        prefixe = reglages.WT_PREFIXES[0]
        meta = json.dumps({"timestamp": iso(self.now), "type": "session_meta", "payload": {"id": "x", "cwd": f"{prefixe}route"}}) + "\n"
        u = {"input_tokens": 500, "cached_input_tokens": 400, "output_tokens": 30}
        self.ecrire("codex/2026/12/19/r.jsonl", meta + json.dumps({"timestamp": iso(self.now), "type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": u, "last_token_usage": u}}}) + "\n")
        with mock.patch.object(reglages, "AGENTS", f"{self.tmp.name}/agents"):
            self.ecrire(f"agents/codex/projects/{WT}route/c.jsonl", message("9", self.now, 7, 7))
            resume = releve.relever()
        self.assertEqual([(x["compte"], x["traites"]) for x in releve.de_tache(resume, "route")["lignes"]], [("codex", 530)])
        self.assertEqual([*resume["jours"]["codex"].values()], [{"taches": [530, None]}])

    def test_un_compte_renomme_garde_ses_journaux(self):
        """Le même dossier sous un autre nom dans les réglages : le relevé continue, sous le nom du jour."""
        chemin = f"principal/projects/{WT}route/a.jsonl"
        self.ecrire(chemin, message("1", self.now - 60, 100, 10))
        self.assertEqual(releve.relever()["comptes"]["principal"]["jour"]["traites"], 110)
        self.ecrire(chemin, message("2", self.now - 30, 0, 5), "a")
        with mock.patch.object(reglages, "PROFILS", {"perso": f"{self.tmp.name}/principal"}), mock.patch.object(reglages, "COMPTE_DEFAUT", "perso"):
            resume = releve.relever()
            self.assertEqual({c: x["jour"]["traites"] for c, x in resume["comptes"].items()}, {"perso": 115, "codex": 0})
            self.assertEqual([(x["compte"], x["traites"]) for x in releve.de_tache(resume, "route")["lignes"]], [("perso", 115)])

    def test_un_releve_d_une_autre_version_se_refait(self):
        self.ecrire(f"principal/projects/{WT}route/a.jsonl", message("1", self.now, 100, 10))
        self.ecrire("jetons/journaux.json", json.dumps({"v": 0, "fichiers": {"x": 1}}))
        self.ecrire("jetons/resume.json", json.dumps({"v": 0, "taches": 3}))
        self.assertEqual(releve.lire(), {})
        self.assertEqual(self.tache()["traites"], 110)
        self.assertEqual(releve.de_tache(releve.lire(), "route")["traites"], 110)

    def test_le_point_quotidien_range_les_relectures_par_modele(self):
        """Une journée de relectures Opus ne fait pas de Sonnet le modèle le plus cher."""
        self.ecrire(f"principal/projects/{MAIN}/s.jsonl", message("1", self.now - 60, 0, 10_000, "claude-sonnet-5-5"))
        modeles = {OPUS: {"outputTokens": 100_000, "cacheCreationInputTokens": 500_000, "cacheCreationEphemeral1hInputTokens": 500_000}}
        self.ecrire("journal.jsonl", json.dumps({"quand": iso(self.now - 60), "tache": "relecture_pr", "relecteur": "principal", "jetons": [{"modeles": modeles}]}) + "\n")
        jour = conso.resume(conso.jour_de(self.now - 60))["claude"][conso.nom_de("principal")]
        self.assertEqual((jour["cout_par_modele_usd"], jour["cout_usd_api"], jour["part_ecritures_cache_pct"]), ({"opus-5-5": 6.0, "sonnet-5-5": 0.1}, 6.1, 66))
        self.assertEqual(jour["sessions"], 1)  # une relecture n'est pas une session

    def test_le_point_quotidien_compte_comme_la_page(self):
        self.ecrire(f"principal/projects/{MAIN}/s.jsonl", message("1", self.now - 60, 1000, 10_000, heure=50_000) + message("2", self.now - 30, 0, 5, "claude-neuf-6"))
        self.ecrire(f"principal/projects/{MAIN}/s/subagents/agent-1.jsonl", message("3", self.now - 60, 500, 100, HAIKU))
        jour = conso.resume(conso.jour_de(self.now - 60))["claude"][conso.nom_de("principal")]
        page = releve.relever()["comptes"]["principal"]["jour"]
        self.assertEqual((jour["jetons_traites"], jour["cout_usd_api"], jour["cout_inconnu"]), (page["traites"], round(page["cout"], 2), ["claude-neuf-6"]))
        self.assertNotIn("neuf-6", str(jour["cout_par_modele_usd"]))


class Porteur(unittest.TestCase):
    def test_le_compte_qui_porte_une_branche(self):
        tache = {"compte": "principal", "conversation": {"compte": "second"}}  # lancée sur l'un, continuée sur l'autre
        for nom, pr, t, attendu in (("tache/x", None, tache, "second"), ("tache/x", None, {"compte": "principal", "conversation": None}, "principal"), ("codex/libelles", None, None, "codex"),
                                    ("noms", {"author": {"login": "chatgpt-codex-connector"}}, None, "codex"), ("claude/x", {"author": None}, None, None)):  # fmt: skip
            self.assertEqual(conseil.compte_de(nom, pr, t), attendu, nom)
        with mock.patch.object(reglages, "CODEX_ACTIF", False):  # il ne sert pas ici : sa branche n'est à personne
            self.assertIsNone(conseil.compte_de("codex/libelles", None, None))


@unittest.skipUnless(NODE, "node absent")
class Page(unittest.TestCase):
    """La vraie page, devant un projet inventé (tests/page_donnees.cjs), avec Node seul."""

    @classmethod
    def setUpClass(cls):
        fait = subprocess.run([NODE, "--no-warnings", f"{OUTIL}/tests/page_comptes.cjs", f"{OUTIL}/page"], capture_output=True, text=True, timeout=60)
        if fait.returncode:
            raise AssertionError(fait.stderr[-900:])
        cls.vu = json.loads(fait.stdout)

    def test_chaque_carte_dit_son_compte_son_age_et_son_cout(self):
        self.assertEqual(self.vu["cartes"], [["GPT", "", None, "#44 · 1 commit, il y a 5 h"],  # ce qui l'attend d'abord : une PR à fusionner, puis une réponse à donner
                                             ["Pri", "2 j · Opus 5.5 · Très élevée", "1,7 M · 30 $", "3 commits, dernier il y a 14 min"],
                                             ["Sec", "3 h · Opus 5.5 · Moyenne", "370 k · 4,74 $", "#43 · 6 commits, dernier il y a 14 min"]])

    def test_un_carre_se_deroule_et_le_chevron_montre_la_suite(self):
        principal, second, codex = (self.vu["comptes"][c] for c in ("principal", "second", "codex"))
        for nom, x in self.vu["comptes"].items():
            self.assertEqual((x["court"], x["ouverts"]), ([{"codex": "ChatGPT"}.get(nom, nom.capitalize()), "Consommation"], [nom]))  # d'abord l'essentiel, un compte à la fois
        self.assertEqual(self.vu["replie"], "")  # retoucher le carré le referme
        self.assertEqual([[nom for nom, _ in x["limites"]] for x in (principal, second, codex)], [["5 heures", "Semaine", "Semaine · Fable"], ["5 heures", "Semaine"], ["5 heures", "Semaine"]])
        self.assertEqual(principal["modeles"], ["Opus 5.5", "Fable 5.2", "Haiku 5.5"])
        self.assertEqual(second["modeles"], ["Opus 5.5"])
        self.assertEqual(codex["modeles"], ["Relectures", "GPT-6.3 Astra"])
        self.assertEqual(("$" in principal["conso"], "$" in codex["conso"], "inconnu" in codex["conso"]), (True, False, False))
        self.assertEqual([len(x["rangs"]) for x in (principal, second, codex)], [2, 1, 1])  # ses tâches, et sa session hors d'une tâche

    def test_l_etat_de_l_agent_jusqu_a_la_carte(self):
        dit = {k: (x["agent"], x["etapes"][3].removeprefix("Fusion")) for k, x in self.vu["etats"].items()}
        self.assertEqual({k: dit[k] for k in ("travaille", "autorisation", "question", "arriere_plan", "repos", "arretee")}, {
            "travaille": ("Agent au travail", "Après l'agent"), "autorisation": ("Attend ton autorisation", "Après l'agent"), "question": ("Attend ta réponse", "Prête"),
            "arriere_plan": ("Attend une commande", "Après l'agent"), "repos": ("Agent disponible", "Prête"), "arretee": ("Agent arrêté", "Prête")})  # fmt: skip
        self.assertEqual(dit["veille"][0], "En veille")
        boutons = {k: x["boutons"][0] for k, x in self.vu["etats"].items()}
        self.assertEqual((boutons["autorisation"], boutons["prete"]), ("Autoriser", "Fusionner"))
        for k in ("travaille", "autorisation", "arriere_plan", "a_pousser"):  # cette version va changer, ou GitHub n'a pas tout
            self.assertNotIn("Fusionner", self.vu["etats"][k]["boutons"], k)
        self.assertEqual((dit["a_pousser"][1], dit["prete"][1], dit["conflit"][1]), ("À pousser", "Prête", "Conflit"))

    def test_l_age_est_celui_de_la_conversation_en_cours(self):
        """Lancée il y a 3 h, reprise à neuf depuis 10 min."""
        self.assertTrue(self.vu["relais"].startswith("10 min · "), self.vu["relais"])

    def test_une_selection_ne_renvoie_pas_un_point_corrige(self):
        """R3 et R4 cochés ; R3 est marqué corrigé avant le toucher."""
        self.assertIn("[réf. R4]", self.vu["confie"]["message"])
        self.assertNotIn("[réf. R3]", self.vu["confie"]["message"])
        self.assertEqual(self.vu["confie"]["notes"], [{"pr": 43, "points": ["R4"]}])

    def test_les_erreurs_a_corriger_en_correction_corrigees(self):
        """Le projet inventé : R1 et R2 confiés à l'agent, R3 marqué corrigé, R4 à personne ; la CI a échoué, puis repassé."""
        bilan = {k: x["bilan"] for k, x in self.vu["etats"].items()}
        self.assertEqual(bilan["travaille"], ["1 à corriger", "2 en correction", "1 dit corrigé"])
        self.assertEqual(bilan["repos"], ["3 à corriger", "1 dit corrigé"])  # il s'est arrêté sans les marquer : elles ne sont à personne
        self.assertEqual((bilan["ci_en_correction"][1], bilan["ci_en_echec"][0], bilan["ci_repasse"][1]), ("3 en correction", "4 à corriger", "1 en correction"))
        etape = {k: x["etapes"][0].removeprefix("CI") for k, x in self.vu["etats"].items()}
        self.assertEqual((etape["ci_en_correction"], etape["ci_en_echec"], etape["repos"]), ("En correction", "En échec", "Réussie"))
        self.assertEqual(bilan["prete"], [])  # rien de relevé : pas de ligne

    def test_l_usage_se_lit_contre_le_temps_de_la_semaine(self):
        """Samedi 17 h UTC, remise à zéro mardi 9 h : 62 % du temps. 83 % à ce rythme : épuisée près de deux jours avant la fin."""
        limites = {nom: suite for nom, suite in self.vu["comptes"]["principal"]["limites"]}
        self.assertEqual(limites["Semaine"], "Remise à zéro mar. 22 déc. à 09:00 | temps 62 % | À ce rythme, épuisée dim. 20 déc. vers 14 h | +21 pts")
        self.assertEqual(limites["Semaine · Fable"], "Remise à zéro mar. 22 déc. à 09:00 | temps 62 % | À ce rythme, 47 % à la remise à zéro | −33 pts")
        self.assertEqual(dict(self.vu["comptes"]["second"]["limites"])["5 heures"], "Pas entamée")
        self.assertEqual(self.vu["rythmes"], {"trop tôt": "", "épuisée": "Épuisée", "5 h": "À ce rythme, épuisée aujourd'hui vers 18:40"})

    def test_une_pr_terminee_dit_ce_qu_elle_a_coute(self):
        self.assertEqual(self.vu["passees"], ["4 commits · 45 $", "2 commits · 8,60 $", "2 commits · 3,14 $"])
        self.assertEqual(self.vu["fusion"], "45 $2,9 M jetons neufs · 4 conversations")

    def test_un_prix_inconnu_se_dit(self):
        self.assertEqual(self.vu["couts"], ["58,0 M jetons neufs", "> 30 $", "30 $", "< 0,01 $"])

    def test_le_nom_de_la_tache_ne_change_pas_a_l_ouverture_de_sa_pr(self):
        self.assertEqual(self.vu["nom"], ["Un clic sur l'en-tête trie la colonne", "Tri de la liste"])

    def test_sans_prix_les_jetons_prennent_la_place_du_cout(self):
        self.assertEqual(self.vu["sans"], {"carte": "370 k jetons neufs", "fiche": "370 k jetons neufs1 conversation", "titre": "Consommationjetons neufs", "compte": ["24 h15 $1,0 M", "7 jours2,7 M jetons neufs"]})

    def test_la_commande_aussi(self):
        dit = lambda **b: " ".join(releve._dit({"traites": 58_000_000, "sans_prix": [], **b}).split())  # noqa: E731
        self.assertEqual((dit(cout=None, sans_prix=["neuf"]), dit(cout=30.2, sans_prix=["neuf"]), dit(cout=30.2)), ("58.0 M jetons", "58.0 M jetons > 30.20 $", "58.0 M jetons 30.20 $"))


class Minuteur(unittest.TestCase):
    def test_le_releve_part_dans_la_tranche_des_agents(self):
        """Le premier passage lit plus de 1 Go : sous le plafond des agents, jamais à côté. L'unité est un gabarit de
        l'installation, rendu pour chaque préfixe : ce qu'il écrit en clair est comparé aux réglages, ce qu'il laisse au
        rendu (`@…@`) se vérifie là où il est rendu."""
        (unite,) = glob.glob(f"{OUTIL}/installation/systemd/*jetons.service")
        texte = lire(os.path.relpath(unite, DEPOT))
        tranche = re.search(r"^Slice=(\S+)$", texte, re.M)[1]
        self.assertTrue(tranche == reglages.SLICE or re.fullmatch(r"@\w+@", tranche), tranche)
        self.assertRegex(texte, r"(?m)^ExecStart=\S+ jetons$")
        self.assertTrue(os.path.exists(f"{unite.removesuffix('.service')}.timer"))  # relancé par son minuteur, jamais à la main


if __name__ == "__main__":
    unittest.main()
