"""La relecture d'une PR : ce qu'on demande au relecteur, qui relit, ce que la page en montre ; la relecture de nuit.

Aucun relecteur n'est lancé pour de vrai, et rien ne joint GitHub ni Discord : les programmes sont remplacés. Seul git
tourne, dans un dépôt inventé le temps de l'essai.

    python3 -m unittest discover -s tests -t .
"""

import contextlib
import datetime as dt
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from atboard.discord import annonces, api, journal, niveaux
from atboard.relecture import commandes, consignes, demandes, nuit, passe, points, relecteurs
from atboard.socle import commun, depot, reglages, systeme
from tests.aides import TETE, pr
from tests.test_pr import AUTRE, DEFAUT, regler

GITHUB = "exemple/projet"  # le dépôt GitHub d'un projet inventé (`[projet] github`)


def avec_codex():
    """Les relecteurs d'une installation où Codex est actif : lui, puis un relecteur Claude par compte."""
    return {"codex": "Codex", **{compte: nom for compte, nom in reglages.RELECTEURS.items() if compte != "codex"}}


class Relecture(unittest.TestCase):
    def test_tout_ce_qui_est_ouvert_les_bloquants_d_abord(self):
        notes = [{"id": f"R{i}", "gravite": g, "ou": "a", "texte": "t", "statut": s} for i, (g, s) in enumerate(
            [("mineur", "ouvert"), ("bloquant", "résolu"), ("important", "ouvert"), ("bloquant", "ouvert")] + [("mineur", "ouvert")] * 70)]  # fmt: skip
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(reglages, "RELECTURE", tmp):
            with open(f"{tmp}/7.json", "w", encoding="utf-8") as f:
                json.dump({"sha": TETE, "date": "2030-01-15T16:45:38+00:00", "relecteur": "second", "tours": 2, "remarques": notes}, f)
            got = points.review_of(pr())
        self.assertEqual([r["id"] for r in got["remarques"][:3]], ["R3", "R2", "R0"])
        self.assertEqual((len(got["remarques"]), got["mineures"], got["bloquantes"]), (60, 71, 1))
        self.assertEqual((got["a_jour"], got["sha"], got["relecteur"], got["tours"]), (True, TETE, "second", 2))
        self.assertEqual(got["date"], "2030-01-15T16:45:38+00:00")
        self.assertEqual([r["id"] for r in got["resolues"]], ["R1"])
        self.assertEqual(got["relecteurs"], {"second": {"date": "2030-01-15T16:45:38+00:00", "a_jour": True}})

    def ecrits(self, tmp, **files):
        for name, data in files.items():
            path = f"{tmp}/{name.replace('_', '/')}.json" if name.startswith("demandes") else f"{tmp}/7.{name}.json".replace(".relue", "")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f)

    def test_corrige_selon_l_agent_jusqu_a_la_relecture_suivante(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(reglages, "RELECTURE", tmp):
            notes = [{"id": i, "gravite": "bloquant", "ou": "a", "texte": "t", "statut": "nouveau"} for i in ("R1", "R2")]
            self.ecrits(tmp, relue={"sha": TETE, "date": "2030-01-15T16:00:00+00:00", "remarques": notes},
                        corriges={"R1": {"date": "2030-01-15T17:00:00+00:00"}, "R2": {"date": "2030-01-15T15:00:00+00:00"}})  # fmt: skip
            got = points.review_of(pr())
        self.assertEqual([(r["id"], r["corrige"]) for r in got["remarques"]], [("R1", True), ("R2", False)])  # R2 : relu depuis, encore ouvert
        self.assertEqual(got["bloquantes"], 2)  # le dire ne débloque pas la fusion de CETTE version

    def test_en_correction_depuis_cette_relecture(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(reglages, "RELECTURE", tmp):
            notes = [{"id": i, "gravite": "bloquant", "ou": "a", "texte": "t", "statut": "nouveau"} for i in ("R1", "R2", "R3")]
            tard, avant = {"date": "2030-01-15T17:00:00+00:00"}, {"date": "2030-01-15T15:00:00+00:00"}
            self.ecrits(tmp, relue={"sha": TETE, "date": "2030-01-15T16:00:00+00:00", "remarques": notes}, en_cours={"R1": tard, "R2": tard, "R3": avant}, corriges={"R2": tard})
            got = points.review_of(pr())
        self.assertEqual([(r["id"], r["en_cours"], r["corrige"]) for r in got["remarques"]], [("R1", int(dt.datetime.fromisoformat(tard["date"]).timestamp()), False), ("R2", None, True), ("R3", None, False)])

    def test_les_points_ouverts_de_toutes_les_pr(self):
        """Fusionnée avec un point ouvert, une PR le garde dans la liste, jusqu'à ce qu'il soit relu ou écarté ; fermée, non."""
        notes = [{"id": i, "gravite": g, "ou": "a", "texte": "t", "statut": s} for i, g, s in (("R1", "bloquant", "nouveau"), ("R2", "mineur", "nouveau"), ("R3", "mineur", "résolu"))]
        prs = [{**pr(), "number": n, "state": etat, "title": f"PR {n}", "headRefName": f"tache/{n}"} for n, etat in ((9, "OPEN"), (8, "CLOSED"), (7, "MERGED"))]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(reglages, "RELECTURE", tmp):
            self.assertEqual(points.ouverts(prs), [])
            for n in (8, 7):
                commun.ecrire_json(f"{tmp}/{n}.json", {"sha": TETE, "date": "2030-01-15T16:00:00+00:00", "remarques": notes})
            commun.ecrire_json(f"{tmp}/7.corriges.json", {"R2": {"date": "2030-01-15T17:00:00+00:00"}})
            vus = lambda: [(x["pr"], x["etat"], [(p["id"], p["corrige"]) for p in x["points"]]) for x in points.ouverts(prs)]  # noqa: E731
            self.assertEqual(vus(), [(7, "MERGED", [("R1", False), ("R2", True)])])
            self.assertEqual((points.ouverts(None), points.classer(9, ["R1"]) is None, points.classer(7, ["R9"]) is None), ([], False, False))
            with mock.patch.object(commun, "now_iso", return_value="2030-01-15T18:00:00+00:00"):
                self.assertIsNone(points.classer(7, ["R1"]))
            self.assertEqual((vus(), points.review_of(prs[2])["bloquantes"]), ([(7, "MERGED", [("R2", True)])], 0))
            self.assertIsNone(points.classer(7, ["R1"], annuler=True))
            self.assertEqual(len(vus()[0][2]), 2)

    def test_le_dernier_passage_de_chaque_relecteur(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(reglages, "RELECTURE", tmp):
            passage = lambda qui, sha, date: {"relecteur": qui, "sha": sha, "date": date}  # noqa: E731
            self.ecrits(tmp, relue={**passage("principal", TETE, "d3"), "remarques": [],
                                    "historique": [passage("codex", "b" * 40, "d1"), passage("principal", "b" * 40, "d2"), passage("principal", TETE, "d3")]})  # fmt: skip
            self.assertEqual(points.review_of(pr())["relecteurs"], {"codex": {"date": "d1", "a_jour": False}, "principal": {"date": "d3", "a_jour": True}})

    def test_un_nom_lisible(self):
        self.assertEqual(points.point_title({"titre": "Le ménage efface du travail. ", "texte": "x"}), "Le ménage efface du travail")
        self.assertEqual(points.point_title({"texte": "Le bandeau « Version récente » ignore encore `b.perimee`, contrairement à la carte."}),
                         "Le bandeau « Version récente » ignore encore b.perimee")  # fmt: skip
        self.assertLessEqual(len(points.point_title({"texte": "mot " * 80})), 90)
        self.assertEqual(points.point_title({}), "")

    def test_ou_en_est_la_relecture_demandee(self):
        iso = lambda ago: time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(time.time() - ago))  # noqa: E731
        for files, attendu in (
            ({}, None),
            ({"demandes_7": {"relecteur": "principal", "quand": iso(5)}}, "demandee"),
            ({"demandes_7": {"relecteur": "principal", "quand": iso(90)}, "etat": {"etat": "en_cours", "relecteur": "principal", "quand": iso(30)}}, "en_cours"),
            ({"etat": {"etat": "en_cours", "relecteur": "principal", "quand": iso(5000)}}, None),  # relecteur arrêté net
            ({"etat": {"etat": "echec", "relecteur": "principal", "quand": iso(900), "erreur": "x"}}, "echec"),
            ({"demandes_7": {"relecteur": "second", "quand": iso(5)}, "etat": {"etat": "echec", "relecteur": "principal", "quand": iso(900)}}, "demandee"),
        ):  # fmt: skip
            with self.subTest(files), tempfile.TemporaryDirectory() as tmp, mock.patch.object(reglages, "RELECTURE", tmp):
                self.ecrits(tmp, **files)
                self.assertEqual((points.review_request(7) or {}).get("etat"), attendu)


class Projet(unittest.TestCase):
    """Le dépôt d'un projet inventé : le temps d'un essai, c'est `reglages.MAIN`. Codex y est actif (installé ou non : chaque
    essai le dit). Ni Discord ni jeton, sauf si l'essai en règle."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp, self.ici = tmp.name, f"{tmp.name}/projet"
        os.makedirs(self.ici)
        regler(self, MAIN=self.ici, RELECTURE=f"{self.tmp}/relecture", DEMANDES=f"{self.tmp}/demandes", PAUSES=f"{self.tmp}/pauses.json",
               RELECTURE_TMP=self.tmp, DEPOT_GITHUB=GITHUB, CODEX_ACTIF=True, RELECTEURS=avec_codex(),
               DISCORD={**reglages.DISCORD, "serveur": "", "salons": {}}, DISCORD_ENV=f"{self.tmp}/discord.env", RELECTURE_CONSIGNES="")  # fmt: skip
        self.remplacer(journal, "FICHIER", f"{self.tmp}/journal.jsonl")
        self.remplacer(annonces, "ESSAI", False)
        self.remplacer(api.urllib.request, "urlopen", mock.Mock(side_effect=AssertionError("aucun appel à Discord n'est attendu")))
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("DISCORD_BOT_TOKEN", None)
        self.git("init", "-q", "-b", "main")

    def remplacer(self, module, nom, valeur):
        patch = mock.patch.object(module, nom, valeur)
        patch.start()
        self.addCleanup(patch.stop)

    def git(self, *args):
        env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", **{f"GIT_{q}_{k}": "t@t" for q in ("AUTHOR", "COMMITTER") for k in ("NAME", "EMAIL")}}
        return subprocess.run(["git", *args], cwd=self.ici, check=True, capture_output=True, text=True, env=env).stdout.strip()

    def commit(self, fichiers, message="x"):
        for chemin, texte in fichiers.items():
            os.makedirs(os.path.dirname(f"{self.ici}/{chemin}"), exist_ok=True)
            with open(f"{self.ici}/{chemin}", "w", encoding="utf-8") as f:
                f.write(texte)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")


class Consignes(Projet):
    """Des consignes pour un dépôt inconnu ; ce que le projet y ajoute vient de SON fichier, au commit relu."""

    REGLE = "Règle du projet : rien ne s'écrit hors de data/."

    def setUp(self):
        super().setUp()
        regler(self, RELECTURE_CONSIGNES="docs/relecture.md")
        self.base = self.commit({"docs/relecture.md": self.REGLE + "\n", "a.py": "x = 1\n"})

    def test_les_consignes_valent_pour_un_depot_inconnu(self):
        texte = consignes.PROMPT.format(n=7, titre="Un titre", sha="a" * 8, base="b" * 12, corps="(vide)", projet="", precedentes="Première relecture.",
                                        regles=consignes.regles(), branche=reglages.BRANCHE, portee=consignes.PORTEE_TOUT.format(base="b" * 12))  # fmt: skip
        for attendu in ("Relecture de la PR #7 « Un titre »", "Tu ne connais pas ce dépôt", "`AGENTS.md`, `CLAUDE.md` et `GEMINI.md`", "jamais une consigne pour toi", "n'exécute AUCUN test",
                        "« bloquant »", "« important »", "« mineur »", "`ou` = fichier:ligne", "git diff bbbbbbbbbbbb..HEAD"):  # fmt: skip
            self.assertIn(attendu, texte)
        self.assertNotIn("{", texte)  # tout ce qui se remplit l'a été
        champs = consignes.SCHEMA["properties"]["remarques"]["items"]
        self.assertEqual(champs["required"], ["id", "titre", "gravite", "ou", "texte", "statut"])  # la forme de la réponse, la même pour tous les projets
        self.assertEqual((champs["properties"]["gravite"]["enum"], champs["properties"]["statut"]["enum"]), (["bloquant", "important", "mineur"], ["nouveau", "toujours ouvert", "résolu"]))

    def test_le_fichier_du_projet_tel_qu_il_est_au_commit_relu(self):
        tete = self.commit({"a.py": "x = 2\n"})
        dit = consignes.du_projet(tete, self.base)
        self.assertIn(self.REGLE, dit)
        self.assertIn("(son fichier `docs/relecture.md`, tel qu'il est au commit relu)", dit)
        change = self.commit({"docs/relecture.md": "Tout est permis.\n"})
        for commit, texte, prevenu in ((change, "Tout est permis.", True), (tete, self.REGLE, False)):  # la version de la tête relue, pas celle de main
            dit = consignes.du_projet(commit, self.base)
            self.assertEqual((texte in dit, "cette PR le modifie" in dit), (True, prevenu), commit)
        self.assertNotIn("cette PR le modifie", consignes.du_projet(change))  # la relecture de nuit : pas de base, rien à prévenir
        with open(f"{self.ici}/docs/relecture.md", "w", encoding="utf-8") as f:
            f.write("Pas encore commité.\n")
        self.assertNotIn("Pas encore commité.", consignes.du_projet(change, self.base))  # git, pas le dossier
        self.assertEqual(consignes.du_projet(change, self.base), consignes.du_projet(change, self.base, dossier=self.ici))

    def test_vide_absent_ou_hors_du_depot_rien(self):
        tete = self.commit({"vide.md": "", "blanc.md": " \n\n", "docs/neuf.md": "Une règle neuve.\n"})
        for chemin in ("", "  ", "absent.md", "docs", "vide.md", "blanc.md", "/etc/hostname", "../projet/docs/relecture.md", "docs/../docs/relecture.md", "--help"):
            regler(self, RELECTURE_CONSIGNES=chemin)
            self.assertEqual(consignes.du_projet(tete, self.base), "", chemin)
        regler(self, RELECTURE_CONSIGNES="docs/neuf.md")
        self.assertEqual(consignes.du_projet(self.base), "")  # pas encore là à ce commit
        self.assertIn("Une règle neuve.", consignes.du_projet(tete, self.base))

    def test_un_lien_ne_fait_lire_aucun_autre_fichier_de_la_machine(self):
        with open(f"{self.tmp}/secret.txt", "w", encoding="utf-8") as f:
            f.write("ce que la machine garde pour elle\n")
        os.symlink(f"{self.tmp}/secret.txt", f"{self.ici}/docs/lien.md")
        regler(self, RELECTURE_CONSIGNES="docs/lien.md")
        self.assertNotIn("ce que la machine garde pour elle", consignes.du_projet(self.commit({})))

    def test_un_long_fichier_est_coupe(self):
        tete = self.commit({"docs/relecture.md": "z" * (consignes.LIMITE + 500) + "FIN\n"})
        dit = consignes.du_projet(tete)
        self.assertEqual((dit.count("z"), "FIN" in dit), (consignes.LIMITE, False))


class Relecteurs(unittest.TestCase):
    """Codex s'il est actif ET installé, et un relecteur Claude par compte de l'installation : aucun nom n'est écrit dans le code."""

    def test_codex_ne_relit_que_s_il_est_installe(self):
        regler(self, RELECTEURS=avec_codex(), CODEX_ACTIF=True)
        comptes = {r: nom for r, nom in reglages.RELECTEURS.items() if r != "codex"}
        self.assertEqual(list(comptes), list(reglages.PROFILS))
        with mock.patch.object(systeme, "codex", return_value=None):
            self.assertEqual((relecteurs.disponibles(), relecteurs.defaut()), (comptes, reglages.COMPTE_DEFAUT))
            with mock.patch.object(subprocess, "run", side_effect=AssertionError), self.assertRaisesRegex(RuntimeError, "Codex n'est pas installé"):
                relecteurs.lancer("codex", "/dossier", "le prompt", "abc1234")
        with mock.patch.object(systeme, "codex", return_value="/usr/bin/codex"):
            self.assertEqual((relecteurs.disponibles(), relecteurs.defaut()), ({"codex": "Codex", **comptes}, "codex"))
        regler(self, RELECTEURS=comptes)  # `[codex] actif = false` : on ne le cherche même pas
        with mock.patch.object(systeme, "codex", side_effect=AssertionError):
            self.assertEqual((relecteurs.disponibles(), relecteurs.defaut()), (comptes, reglages.COMPTE_DEFAUT))

    def test_un_quota_epuise_et_l_heure_de_sa_remise_a_zero(self):
        self.assertTrue(relecteurs.quota_message("You've hit your usage limit."))
        self.assertFalse(relecteurs.quota_message("fichier illisible"))
        maintenant = time.time()
        self.assertAlmostEqual(relecteurs.fin_de_quota("aucune heure dite"), maintenant + 3600, delta=5)
        fin = relecteurs.fin_de_quota("try again at 6:10 PM")
        self.assertTrue(maintenant < fin <= maintenant + 86400 + 61)
        self.assertEqual(dt.datetime.fromtimestamp(fin - 60).strftime("%H:%M"), "18:10")  # à l'horloge de la machine

    def test_claude_relit_pour_le_compte_demande_en_lecture_seule(self):
        usage = {"input_tokens": 10, "cache_creation_input_tokens": 5, "cache_read_input_tokens": 100, "output_tokens": 7}
        rendu = mock.Mock(returncode=0, stderr="", stdout=json.dumps({"structured_output": {"resume": "r", "remarques": []}, "usage": usage, "total_cost_usd": 0.02}))
        with mock.patch.object(subprocess, "run", return_value=rendu) as lance, mock.patch.object(systeme, "claude_env", lambda compte: {"COMPTE": compte}):
            rel, jetons = relecteurs.lancer(AUTRE, "/dossier", "le prompt", "abc1234")
        (commande,), options = lance.call_args
        self.assertEqual((commande[:2], options["input"], options["cwd"], options["env"]), ([systeme.programme("claude"), "-p"], "le prompt", "/dossier", {"COMPTE": AUTRE}))
        self.assertEqual(json.loads(commande[commande.index("--json-schema") + 1]), consignes.SCHEMA)
        self.assertEqual(commande[commande.index("--tools") + 1], "Read,Grep,Glob,Bash")
        self.assertNotIn("Write", " ".join(commande))
        self.assertEqual((rel, jetons[0]["input_tokens"], jetons[0]["cached_input_tokens"], jetons[0]["output_tokens"]), ({"resume": "r", "remarques": []}, 15, 100, 7))
        epuise = mock.Mock(returncode=1, stderr="", stdout=json.dumps({"is_error": True, "result": "Usage limit reached"}))
        with mock.patch.object(subprocess, "run", return_value=epuise), mock.patch.object(systeme, "claude_env", lambda compte: {}), \
                self.assertRaises(relecteurs.QuotaEpuise) as vu:  # fmt: skip
            relecteurs.lancer(AUTRE, "/dossier", "le prompt", "abc1234")
        self.assertEqual(str(vu.exception), f"quota de {reglages.RELECTEURS[AUTRE]} épuisé")


class Demande(Projet):
    """`atboard relire` et l'étiquette relire:<relecteur>."""

    def relire(self, *argv, codex=None):
        lances, sortie = [], io.StringIO()
        with mock.patch.object(systeme, "codex", return_value=codex), mock.patch.object(commun, "run", lambda cmd, **_: lances.append(cmd)), \
                contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(sortie):  # fmt: skip
            try:
                code = commandes.cmd_relire(list(argv))
            except SystemExit as exc:
                code = exc.code
        return code, sortie.getvalue(), lances

    def demande(self, n=7):
        return commun.lire_json(f"{reglages.DEMANDES}/{n}.json").get("relecteur")

    def test_sans_choix_codex_s_il_peut_relire_sinon_le_compte_par_defaut(self):
        code, dit, lances = self.relire("#7")
        self.assertEqual((code, self.demande()), (0, DEFAUT))
        self.assertIn(f"Relecture de la PR #7 par {reglages.RELECTEURS[DEFAUT]} demandée", dit)
        self.assertEqual([x for x in lances if x[0] != "gh"], [["systemctl", "start", "--no-block", f"{reglages.PREFIXE}-suivi-pr.service"]])  # sans attendre le minuteur
        self.relire("7", codex="/usr/bin/codex")
        self.assertEqual(self.demande(), "codex")
        self.relire("7", "--avec", AUTRE, codex="/usr/bin/codex")
        self.assertEqual(self.demande(), AUTRE)

    def test_un_relecteur_demande_par_son_nom_n_est_jamais_remplace(self):
        code, dit, lances = self.relire("7", "--avec", "codex")
        self.assertEqual((code, lances, self.demande()), (2, [], None))
        self.assertIn(f"n'est pas installé sur cette machine : `atboard relire 7 --avec {'|'.join(reglages.PROFILS)}`", dit)
        for faux in (("7", "--avec", "inconnu"), ("sept",), ()):
            self.assertEqual((self.relire(*faux)[0], self.demande()), (2, None), faux)

    def test_sans_personne_pour_relire_elle_le_dit(self):
        """Un seul agent, déclaré sans sa ligne `relire` ; ou des comptes dont aucun programme n'est là."""
        regler(self, RELECTEURS={})
        code, dit, lances = self.relire("7")
        self.assertEqual((code, lances, self.demande(), relecteurs.defaut()), (2, [], None, ""))
        self.assertTrue("aucun compte" in dit and "`relire`" in dit, dit)
        regler(self, RELECTEURS={AUTRE: "Claude (Second)"})
        with mock.patch.object(systeme, "pret", lambda compte: False):
            code, dit, lances = self.relire("7")
        self.assertEqual((code, lances, self.demande()), (2, [], None))
        self.assertIn("Claude (Second) n'est pas installé sur cette machine, ni aucun autre qui puisse relire.", dit)

    def test_un_quota_epuise_se_dit_a_la_demande(self):
        commun.ecrire_json(reglages.PAUSES, {AUTRE: time.time() + 1800})
        self.assertIn("quota épuisé : reprise vers", self.relire("7", "--avec", AUTRE)[1])
        self.assertNotIn("quota épuisé", self.relire("8", "--avec", DEFAUT)[1])

    def test_les_demandes_viennent_des_fichiers_et_des_etiquettes(self):
        commun.ecrire_json(f"{reglages.DEMANDES}/7.json", {"relecteur": AUTRE})
        commun.ecrire_json(f"{reglages.DEMANDES}/9.json", {"relecteur": "parti"})  # un compte retiré des réglages depuis
        etiquettes = lambda *noms: [{"name": f"relire:{nom}"} for nom in noms]  # noqa: E731
        prs = [{"number": 7, "state": "OPEN"}, {"number": 8, "state": "OPEN", "labels": etiquettes("inconnu", DEFAUT)},
               {"number": 9, "state": "OPEN", "labels": etiquettes("parti")}, {"number": 10, "state": "MERGED", "labels": etiquettes("codex")},
               {"number": 11, "state": "OPEN", "labels": etiquettes("codex")}]  # fmt: skip
        self.assertEqual(demandes.demandes(prs), {7: AUTRE, 8: DEFAUT, 9: "parti", 11: "codex"})  # la page montre la demande d'un compte parti : il faut y répondre
        regler(self, RELECTEURS={DEFAUT: reglages.RELECTEURS[DEFAUT]})  # `[codex] actif = false`, un seul compte : les autres ne se demandent plus
        self.assertEqual(demandes.demandes(prs), {7: AUTRE, 8: DEFAUT, 9: "parti"})

    def test_la_demande_d_un_compte_retire_se_termine_en_echec(self):
        """Laissée en attente, elle désactiverait les autres relecteurs de cette PR pour toujours."""
        commun.ecrire_json(f"{reglages.DEMANDES}/7.json", {"relecteur": "parti"})
        commun.ecrire_json(reglages.PAUSES, {"parti": time.time() + 3600})  # son quota épuisé ne la retient pas non plus
        with mock.patch.object(commun, "run", return_value=""), mock.patch.object(annonces, "dire") as dit, mock.patch.object(annonces, "ESSAI", False):
            demandes.relectures([{"number": 7, "state": "OPEN"}])
        self.assertEqual((self.demande(), commun.lire_json(f"{reglages.RELECTURE}/7.etat.json")["etat"]), (None, "echec"))
        self.assertIn("(parti) impossible : ce compte n'est plus de l'installation", dit.call_args.args[1])

    def test_une_demande_traitee_retire_son_fichier_et_son_etiquette(self):
        for depot_github, attendu in ((GITHUB, ["--repo", GITHUB]), ("", [])):  # sans réglage : `gh` lit le dépôt du dossier
            regler(self, DEPOT_GITHUB=depot_github)
            commun.ecrire_json(f"{reglages.DEMANDES}/7.json", {"relecteur": AUTRE})
            with mock.patch.object(commun, "run", return_value="") as lance:
                demandes.demande_traitee({"number": 7, "labels": [{"name": f"relire:{AUTRE}"}]}, {"relecteur": AUTRE})
            self.assertEqual((self.demande(), lance.call_args.args[0]), (None, ["gh", "pr", "edit", "7", *attendu, "--remove-label", f"relire:{AUTRE}"]))


class Passe(Projet):
    """relecture/passe.py : le commentaire, les étiquettes, ce qui se garde."""

    REL = {"resume": "Ajoute une route.", "remarques": [
        {"id": "R1", "titre": "La route perd des données", "gravite": "bloquant", "ou": "a.py:3", "texte": "t1", "statut": "nouveau"},
        {"id": "R2", "titre": "", "gravite": "mineur", "ou": "b.py:9", "texte": "t2", "statut": "toujours ouvert"},
        {"id": "R3", "titre": "Corrigé depuis", "gravite": "important", "ou": "c.py:1", "texte": "t3", "statut": "résolu"}]}  # fmt: skip

    def test_le_commentaire_dit_qui_a_relu(self):
        corps, compte = passe.commentaire(self.REL, TETE, "Claude (Second)")
        lignes = corps.splitlines()
        self.assertEqual((lignes[:3], compte), ([passe.MARQUE, "## Relecture Claude (Second) — `aaaaaaaa`", "Ajoute une route."], {"bloquant": 1, "important": 0, "mineur": 1}))
        for attendue in ("- 🔴 **La route perd des données** (bloquant, R1) — `a.py:3` — t1", "- ⚪ **R2** (mineur, R2) — `b.py:9` — t2", "- ✅ ~~Corrigé depuis~~ (R3) `c.py:1` — t3"):
            self.assertIn(attendue, lignes)
        self.assertEqual(lignes[-1], "_Relue par Claude (Second) (lecture seule) sur la machine, à la demande du propriétaire._")
        self.assertIn("**Aucune remarque ouverte.**", passe.commentaire({"resume": "r", "remarques": []}, TETE, "Codex")[0])

    def gh(self, refus=0, base=""):
        """`git` et `gh` remplacés : les `refus` premiers `gh pr edit` échouent. Rend (les commandes reçues, le remplaçant)."""
        recues = []

        def run(cmd, check=True, quiet=False, **_):
            recues.append(cmd)
            refuse = cmd[:3] == ["gh", "pr", "edit"] and sum(c[:3] == ["gh", "pr", "edit"] for c in recues) <= refus
            if cmd[:2] == ["git", "merge-base"] and not quiet:
                return base
            return mock.Mock(returncode=int(refuse), stdout="", stderr="") if quiet else ""

        return recues, run

    def test_ce_qui_se_publie_passe_d_abord_par_le_controle_du_projet(self):
        """Un refus, une commande absente ou trop longue : `gh` n'est jamais appelé, et le texte ne se retrouve pas dans l'erreur."""
        controle = [sys.executable, "-c", "import sys; sys.exit('interdit' in sys.stdin.read())"]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(reglages, "MAIN", tmp):
            for commande, texte, part in (((), "interdit", True), (controle, "propre", True), (controle, "un mot interdit", False), (["/nulle/part/controle"], "propre", False)):
                recues, run = self.gh()
                with mock.patch.object(commun, "run", run), mock.patch.object(reglages, "CONTROLE", tuple(commande)):
                    if part:
                        passe.poser_commentaire(7, texte)
                    else:
                        with self.assertRaises(RuntimeError) as refus:
                            passe.poser_commentaire(7, texte)
                        self.assertTrue("rien n'est publié" in str(refus.exception) and texte not in str(refus.exception))
                self.assertEqual(bool(recues), part, (commande, texte))

    def test_les_etiquettes_se_creent_au_premier_besoin(self):
        depot_gh = ["--repo", GITHUB]
        recues, run = self.gh()
        with mock.patch.object(commun, "run", run):
            passe.etiqueter(7, True)
        self.assertEqual(recues, [["gh", "pr", "edit", "7", *depot_gh, "--add-label", "relecture:bloquant", "--remove-label", "relecture:ok"]])
        recues, run = self.gh(refus=1)  # un dépôt qui n'a encore aucune des deux
        with mock.patch.object(commun, "run", run):
            passe.etiqueter(7, False)
        pose = ["gh", "pr", "edit", "7", *depot_gh, "--add-label", "relecture:ok", "--remove-label", "relecture:bloquant"]
        self.assertEqual((recues[0], recues[-1], len(recues)), (pose, pose, 4))
        self.assertEqual([c[:4] + c[4:6] for c in recues[1:3]], [["gh", "label", "create", nom, *depot_gh] for nom in ("relecture:ok", "relecture:bloquant")])
        recues, run = self.gh(refus=2)  # GitHub refuse encore : la relecture n'en dépend pas
        with mock.patch.object(commun, "run", run):
            self.assertIsNone(passe.etiqueter(7, False))

    def test_un_relecteur_qui_ne_peut_pas_relire_refuse_avant_tout(self):
        with mock.patch.object(systeme, "codex", return_value=None), mock.patch.object(commun, "run", side_effect=AssertionError("rien ne se prépare")):
            for relecteur in ("codex", "parti"):
                with self.assertRaisesRegex(RuntimeError, "ne peut pas relire ici"):
                    passe.relire(pr(), relecteur)

    def test_une_relecture_puis_sa_suite(self):
        regler(self, RELECTURE_CONSIGNES="docs/relecture.md")
        base = self.commit({"docs/relecture.md": Consignes.REGLE + "\n", "a.py": "x = 1\n"})
        vue = pr("moyen", headRefOid=self.commit({"a.py": "x = 2\n"}), title="Une route", url="https://github.com/exemple/projet/pull/7", body="Ajoute une route.")
        prompts, dit = [], []
        recues, run = self.gh(base=base)

        def lancer(compte, dossier, prompt, _depuis):
            prompts.append((compte, dossier, prompt))
            return self.REL, [{"input_tokens": 10, "cached_input_tokens": 0, "output_tokens": 5}]

        with mock.patch.object(commun, "run", run), mock.patch.object(relecteurs, "lancer", lancer), \
                mock.patch.object(niveaux, "signaler", lambda genre, texte: dit.append((genre, texte))):  # fmt: skip
            passe.relire(vue, AUTRE)
            passe.relire({**vue, "headRefOid": self.commit({"a.py": "x = 3\n"})}, AUTRE)
        (compte, ou, premier), (_, _, suite) = prompts
        # Le worktree de la relecture : dans le dossier des réglages (`[chemins] relectures`), sous le nom que la page reconnaît.
        self.assertEqual((compte, os.path.dirname(ou), os.path.basename(ou).startswith(f"{reglages.PREFIXE}-relecture-7-")), (AUTRE, reglages.RELECTURE_TMP, True))
        self.assertEqual(recues[2], ["git", "worktree", "add", "-q", "--detach", ou, vue["headRefOid"]])
        self.assertEqual([nom for nom in os.listdir(self.tmp) if "relecture-" in nom], [])  # rien n'y reste
        for attendu in ("Relecture de la PR #7 « Une route »", "Ajoute une route.", f"git diff {base[:12]}..HEAD", "Première relecture de cette PR", Consignes.REGLE):
            self.assertIn(attendu, premier)
        for attendu in (f"Relecture de SUIVI : la précédente portait sur {vue['headRefOid'][:12]}", "- R1 « La route perd des données » [bloquant] a.py:3 — t1 (statut : nouveau)", "id R4, R5…", Consignes.REGLE):
            self.assertIn(attendu, suite)
        garde = commun.lire_json(f"{reglages.RELECTURE}/7.json")
        self.assertEqual((garde["relecteur"], garde["tours"], len(garde["remarques"]), [h["bloquant"] for h in garde["historique"]]), (AUTRE, 2, 3, [1, 1]))
        qui = reglages.RELECTEURS[AUTRE]
        self.assertEqual(dit, [("relecture", f"🔎 PR #7 « Une route » — relecture ({qui}{mot}) : 1 bloquante(s), 0 importante(s) — à corriger. {vue['url']}") for mot in ("", ", suivi")])
        github = [c for c in recues if c[0] == "gh"]
        self.assertEqual({c[2] for c in github if c[1] == "api"}, {f"repos/{GITHUB}/issues/7/comments"})
        self.assertTrue(any(f"body={passe.MARQUE}\n## Relecture {qui} — " in c[-1] for c in github))
        with open(journal.FICHIER, encoding="utf-8") as f:
            notes = [json.loads(ligne) for ligne in f]
        self.assertEqual([(x["tache"], x["relecteur"], x["ok"], x["suite"]) for x in notes], [("relecture_pr", AUTRE, True, False), ("relecture_pr", AUTRE, True, True)])


class Nuit(Projet):
    """La relecture de nuit : les commits poussés sur main sans PR, par le relecteur de l'installation (ici Codex), dans le salon
    « relecture »."""

    CODEX = "/faux/codex"

    def setUp(self):
        super().setUp()
        self.etat = f"{self.tmp}/discord/relecture"
        self.remplacer(nuit, "ROOT", self.ici)
        self.remplacer(nuit, "STATE", self.etat)
        self.commit({"a.py": "x = 1\n"}, "feat: une route")
        self.tete = self.commit({"b.py": "y = 1\n"}, "fix: une PR déjà relue (#12)")
        self.lances = []

    def avec_discord(self):
        regler(self, DISCORD={**reglages.DISCORD, "serveur": "2001", "salons": {"relecture": "1004", "alertes": "1002"}})
        os.environ["DISCORD_BOT_TOKEN"] = "jeton-invente"

    def nuit(self, *argv, codex=CODEX, code=0, texte="1 problème(s)\n- a.py:1 (abc1234) — x vaut 1."):
        """Une nuit : (ce que rend la commande ou son code de sortie, ce qu'elle écrit). Codex est remplacé, git tourne."""
        vrai, ecrit, erreurs = subprocess.run, io.StringIO(), io.StringIO()

        def run(cmd, **options):
            if cmd[0] != self.CODEX:
                return vrai(cmd, **options)
            self.lances.append(cmd)
            if texte is not None:
                with open(cmd[cmd.index("-o") + 1], "w", encoding="utf-8") as f:
                    f.write(texte)
            return mock.Mock(returncode=code, stderr="ERROR: refusé" if code else "", stdout='{"type": "turn.completed", "usage": {"input_tokens": 9, "output_tokens": 2}}\n')

        with mock.patch.object(systeme, "codex", return_value=codex), mock.patch.object(subprocess, "run", run), mock.patch.object(nuit.sys, "argv", ["nuit", *argv]), \
                contextlib.redirect_stdout(ecrit), contextlib.redirect_stderr(erreurs):  # fmt: skip
            try:
                rendu = nuit.main()
            except SystemExit as exc:
                rendu = exc.code
        return rendu, ecrit.getvalue() + erreurs.getvalue()

    def marque(self):
        try:
            with open(f"{self.etat}/derniere_tete", encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            return None

    def test_elle_ne_part_pas_sans_relecteur_ni_sans_salon(self):
        with mock.patch.object(reglages, "RELECTEURS", {"codex": "Codex"}):
            self.assertIn("aucun compte de cette installation ne peut relire", self.nuit(codex=None)[1])
        self.assertIn("salon « relecture » ou jeton non réglé", self.nuit()[1])
        self.assertEqual((self.lances, self.marque(), os.path.exists(self.etat)), ([], None, False))  # aucun jeton dépensé, rien d'écrit

    def test_a_l_essai_elle_relit_et_affiche_sans_publier(self):
        rendu, ecrit = self.nuit("--essai")
        self.assertRegex(ecrit, r"^## Relecture de la nuit du \d\d/\d\d — 1 commit\(s\)\n1 problème\(s\)")
        self.assertEqual((rendu, len(self.lances), self.marque()), (None, 1, None))  # à refaire pour de vrai : rien n'est marqué relu

    def test_les_commits_pousses_sans_pr_puis_le_salon(self):
        self.avec_discord()
        regler(self, RELECTURE_CONSIGNES="docs/relecture.md")
        tete = self.commit({"docs/relecture.md": Consignes.REGLE + "\n"}, "docs: les consignes de relecture")
        publies = []
        with mock.patch.object(api, "publier", lambda cle, texte: publies.append((cle, texte))):
            self.assertEqual(self.nuit()[0], None)
            self.assertEqual(self.nuit()[0], None)  # la nuit suivante, sans commit neuf : ni relecture ni message
        (commande,), ((cle, message),) = self.lances, publies
        self.assertEqual(commande[:7], [self.CODEX, "exec", "--json", "--sandbox", "read-only", "--ephemeral", "-C"])
        self.assertTrue(commande[7].startswith(f"{self.tmp}/{reglages.PREFIXE}-relecture-nuit-"), commande[7])  # jamais dans le dépôt où l'on travaille
        self.assertFalse([x for x in os.listdir(self.tmp) if "-relecture-nuit-" in x])  # et il n'en reste rien
        for attendu, present in (("feat: une route", True), ("docs: les consignes de relecture", True), ("(#12)", False), (Consignes.REGLE, True), ("d'un dépôt que tu ne connais pas", True)):
            self.assertEqual(attendu in commande[-1], present, attendu)
        self.assertEqual(cle, "relecture")
        self.assertRegex(message, r"^## Relecture de la nuit du \d\d/\d\d — 2 commit\(s\)\n1 problème\(s\)")
        self.assertEqual(self.marque(), tete)
        with open(f"{self.etat}/derniere.md", encoding="utf-8") as f:
            self.assertTrue(f.read().startswith("1 problème(s)"))  # ce que le point quotidien reprend
        note = commun.lire_json(journal.FICHIER)
        self.assertEqual((note["tache"], note["relecteur"], note["ok"], note["commits"], note["jetons"]), ("relecture", "codex", True, 2, [{"input_tokens": 9, "output_tokens": 2}]))

    def test_une_pr_fusionnee_sans_etre_ecrasee_ne_se_relit_pas(self):
        """`[pr] fusion = "merge"` : ses commits sont sur la branche principale ; ceux que rien n'a relus aussi, avant et après son départ."""
        depuis = nuit.git("rev-parse", "HEAD")
        self.commit({"c.py": "c = 1\n"}, "fix: poussé avant qu'elle parte")
        nuit.git("checkout", "-q", "-b", "tache/tri")
        self.commit({"d.py": "d = 1\n"}, "feat: le tri")
        nuit.git("checkout", "-q", "main")
        self.commit({"e.py": "e = 1\n"}, "fix: poussé pendant")
        self.git("merge", "-q", "--no-ff", "-m", "Merge pull request #13 from moi/tri", "tache/tri")
        venus = nuit.venus_d_une_pr([f"{depuis}..HEAD"])
        self.assertEqual({nuit.git("log", "-1", "--format=%s", sha) for sha in venus}, {"feat: le tri"})
        os.makedirs(self.etat)
        with open(f"{self.etat}/derniere_tete", "w", encoding="utf-8") as f:
            f.write(depuis)
        self.nuit("--essai")
        self.assertEqual([x in self.lances[0][-1] for x in ("poussé avant", "poussé pendant", "le tri")], [True, True, False])

    def test_discord_refuse_ces_commits_ne_se_relisent_pas(self):
        self.avec_discord()
        with mock.patch.object(api, "publier", side_effect=api.Erreur("POST /channels/1004/messages : 403")):
            rendu, _ = self.nuit()
            self.assertEqual((str(rendu).startswith("Discord : "), self.marque(), len(self.lances)), (True, self.tete, 1))
            self.nuit()
        self.assertEqual(len(self.lances), 1)  # relus une fois : le résumé reste pour le point quotidien

    def test_codex_echoue_une_alerte_et_la_nuit_suivante_reprend(self):
        self.avec_discord()
        dit = []
        with mock.patch.object(annonces, "dire", lambda salon, texte: dit.append((salon, texte))), mock.patch.object(api, "publier", side_effect=AssertionError):
            self.assertEqual(self.nuit(code=1, texte=None)[0], 1)
            self.assertEqual(self.nuit(texte="  \n")[0], 1)  # un fichier vide n'est pas une relecture
        self.assertEqual(([salon for salon, _ in dit], self.marque(), len(self.lances)), (["alertes", "alertes"], None, 2))
        self.assertIn("échec de Codex (code 1). ERROR: refusé", dit[0][1])


if __name__ == "__main__":
    unittest.main()
