"""Les minutes de CI du compte GitHub (atboard/ci/minutes.py) : le vrai compteur, l'estimation qui se dit telle, et l'alerte. GitHub est joué ici.

    python3 -m unittest tests.test_minutes"""

import datetime
import json
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from atboard.ci import minutes
from atboard.discord import annonces
from atboard.pr import suivi
from atboard.socle import reglages
from tests.test_pr import regler

MOIS = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m")
PORTEES = {"x-oauth-scopes": "repo, read:org", "x-accepted-oauth-scopes": "user"}


def ligne(brut, net=0.0, depot="mon-projet", sku="Actions Linux", **plus):
    return {"product": "Actions", "unitType": "Minutes", "sku": sku, "grossAmount": brut, "netAmount": net, "repositoryName": f"compte/{depot}", **plus}


def travail(minutes_, *etiquettes, **plus):
    fin = f"2030-01-15T10:{minutes_:02d}:30Z"
    return {"started_at": "2030-01-15T10:00:00Z", "completed_at": fin, "steps": [{}], "labels": list(etiquettes) or ["ubuntu-latest"], "conclusion": "success", **plus}


class GitHub(unittest.TestCase):
    """Un compte personnel, un dépôt privé. `self.dit` : {début de l'adresse: (code, en-têtes, corps)}, le plus long gagne."""

    def setUp(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        regler(self, STATE=dossier.name, DEPOT_GITHUB="compte/mon-projet", MINUTES_ALERTE=80, MINUTES_INCLUSES=2000, AJUSTES="", ESSAI=False)
        self.demandes = []
        self.dit = {
            "repos/compte/mon-projet": (200, {}, {"private": True, "owner": {"login": "compte", "type": "User"}}),
            "users/compte/settings/billing/usage": (404, PORTEES, {"message": "Not Found"}),
            "users/compte/repos": (200, {}, [{"name": "vitrine", "private": False}]),
            "user": (200, {}, {"login": "compte", "plan": None}),
            "user/repos": (200, {}, [{"full_name": "compte/mon-projet", "owner": {"login": "compte"}}, {"full_name": "autre/prive", "owner": {"login": "autre"}}]),
            "repos/compte/mon-projet/actions/runs?": (200, {}, {"total_count": 3, "workflow_runs": [{"id": 1, "run_attempt": 1}, {"id": 2, "run_attempt": 1}, {"id": 3, "run_attempt": 1, "conclusion": "skipped"}]}),
            "repos/compte/mon-projet/actions/runs/1/jobs": (200, {}, {"jobs": [travail(9), travail(1, "windows-latest")]}),
            "repos/compte/mon-projet/actions/runs/2/jobs": (200, {}, {"jobs": [travail(3, steps=[]), travail(4, conclusion="skipped"), travail(5, "self-hosted", "linux")]}),
        }

        def demander(chemin):
            self.demandes.append(chemin)
            return self.dit[max((x for x in self.dit if chemin.startswith(x)), key=len)]

        patch = mock.patch.object(minutes, "_demander", demander)
        patch.start()
        self.addCleanup(patch.stop)

    def vu(self, **plus):
        minutes.relever(**plus)
        return minutes.montrer()


class Compteur(GitHub):
    def compter(self, *lignes):
        self.dit["users/compte/settings/billing/usage"] = (200, PORTEES, {"usageItems": list(lignes)})
        return self.vu()

    def test_le_vrai_compteur_en_minutes_de_linux(self):
        self.dit["user"] = (200, {}, {"login": "compte", "plan": {"name": "pro"}})
        vu = self.compter(ligne(6.0), ligne(3.0, sku="Actions Windows"))
        self.assertEqual({k: vu[k] for k in ("source", "utilisees", "incluses", "restantes", "part", "formule", "alerte")},
                         {"source": "compteur", "utilisees": 1500, "incluses": 3000, "restantes": 1500, "part": 50, "formule": "pro", "alerte": False})  # fmt: skip
        annee, mois = map(int, MOIS.split("-"))
        self.assertIn(f"users/compte/settings/billing/usage?year={annee}&month={mois}", self.demandes)

    def test_ce_que_le_forfait_ne_paie_pas_n_y_compte_pas(self):
        vu = self.compter(ligne(6.0), ligne(9.0, depot="vitrine"), ligne(5.0, 5.0, sku="Actions Linux 16-core"), ligne(1.0, product="Packages"), ligne(1.0, unitType="GigabyteHours"))
        self.assertEqual((vu["utilisees"], vu["facture"]), (1000, 5.0))

    def test_au_dela_il_ne_reste_rien(self):
        vu = self.compter(ligne(15.0, 3.0))
        self.assertEqual((vu["restantes"], vu["part"], vu["alerte"]), (0, 125, True))


class Estimation(GitHub):
    def test_sans_le_droit_elle_se_dit_telle_et_donne_la_commande(self):
        vu = self.vu()
        # 10 minutes de Linux, et 2 de Windows à 0,010 $ : 0,08 $, soit 13 minutes de Linux. Ni sauté, ni jamais lancé, ni la machine du propriétaire.
        self.assertEqual((vu["source"], vu["utilisees"], vu["depots"], vu["reste"], vu["formule"]), ("estimation", 13, 1, 0, None))
        self.assertEqual((vu["manque"]["droit"], vu["manque"]["commande"]), ("user", "gh auth refresh -h github.com -s user"))
        self.assertIn("environ 1 %", minutes.en_mots(vu))
        self.assertFalse([x for x in self.demandes if "autre/prive" in x])

    def test_un_jeton_sans_portees_n_a_pas_de_commande_a_proposer(self):
        self.dit["users/compte/settings/billing/usage"] = (403, {}, {"message": "Resource not accessible by personal access token"})
        self.assertIsNone(self.vu()["manque"]["commande"])

    def test_une_organisation(self):
        self.dit["repos/compte/mon-projet"] = (200, {}, {"private": True, "owner": {"login": "compte", "type": "Organization"}})
        self.dit["organizations/compte/settings/billing/usage"] = (403, {**PORTEES, "x-accepted-oauth-scopes": "repo"}, None)
        self.dit["orgs/compte"] = (200, {}, {"login": "compte", "plan": {"name": "team"}})
        vu = self.vu()
        self.assertEqual((vu["incluses"], vu["manque"]["commande"]), (3000, None))
        self.assertIn("propriétaire de l'organisation", vu["manque"]["dit"])

    def test_un_passage_lu_ne_se_relit_pas_sauf_relance(self):
        self.vu()
        self.demandes.clear()
        self.dit["repos/compte/mon-projet/actions/runs?"][2]["workflow_runs"][1]["run_attempt"] = 2
        self.vu(force=True)
        self.assertEqual([x for x in self.demandes if "/jobs" in x], ["repos/compte/mon-projet/actions/runs/2/jobs?filter=all&per_page=100"])

    def test_bornee_elle_dit_ce_qui_reste_et_reprend(self):
        with mock.patch.object(minutes, "PAR_TOUR", 1):
            self.assertEqual(self.vu()["reste"], 1)
            self.assertEqual(self.vu(force=True)["reste"], 0)

    def test_plus_de_mille_passages_se_cherchent_en_plusieurs_fois(self):
        runs, un = "repos/compte/mon-projet/actions/runs?", {"total_count": 1, "workflow_runs": [{"id": 1}]}
        self.dit[runs] = (200, {}, {"total_count": 1200, "workflow_runs": []})
        self.dit[f"{runs}status=completed&created={MOIS}-01.."] = (200, {}, {"total_count": 1200, "workflow_runs": []})
        premier = datetime.date.fromisoformat(f"{MOIS}-01")
        fin = datetime.datetime.fromtimestamp(minutes.remise(MOIS) - 1, datetime.timezone.utc).date()
        milieu = premier + (fin - premier) // 2
        for debut, bout in ((premier, milieu), (milieu + datetime.timedelta(days=1), fin)):
            self.dit[f"{runs}status=completed&created={debut}..{bout}"] = (200, {}, un)
        self.assertEqual((self.vu()["utilisees"], minutes.montrer()["reste"]), (13, 0))

    def test_le_tarif_de_chaque_machine(self):
        for etiquette, prix in (("ubuntu-24.04", 0.006), ("windows-2025", 0.010), ("macos-15", 0.062), ("ubuntu-slim", 0.002), ("ubuntu-24.04-arm", 0.005)):
            self.assertAlmostEqual(minutes.cout([travail(0, etiquette)]), prix)


class Releve(GitHub):
    def test_un_depot_public_n_en_consomme_aucune(self):
        self.dit["repos/compte/mon-projet"] = (200, {}, {"private": False, "owner": {"login": "compte", "type": "User"}})
        self.assertEqual({k: v for k, v in self.vu().items() if k != "vu"}, {"source": "public", "compte": "compte"})
        self.assertEqual(len(self.demandes), 1)

    def test_une_fois_par_heure(self):
        self.vu()
        n = len(self.demandes)
        self.vu()
        self.assertEqual(len(self.demandes), n)
        with mock.patch.object(time, "time", lambda t=time.time(): t + minutes.CHAQUE + 1):
            minutes.relever()
        self.assertGreater(len(self.demandes), n)

    def test_github_muet_garde_les_chiffres_d_avant_et_le_dit(self):
        avant = self.vu()
        self.dit["repos/compte/mon-projet"] = (0, {}, None)
        vu = self.vu(force=True)
        self.assertEqual((vu["utilisees"], vu["dit"], vu["vu"]), (avant["utilisees"], "GitHub ne répond pas", avant["vu"]))

    def test_un_mois_fini_ne_se_montre_plus(self):
        self.vu()
        garde = minutes.lire()
        with open(f"{reglages.STATE}/minutes.json", "w", encoding="utf-8") as f:
            json.dump({**garde, "mois": "2020-01"}, f)
        self.assertEqual(minutes.montrer(), {})

    def test_la_remise_a_zero(self):
        for mois, attendu in (("2026-11", "2026-12-01"), ("2026-12", "2027-01-01")):
            self.assertEqual(datetime.datetime.fromtimestamp(minutes.remise(mois), datetime.timezone.utc).isoformat(), f"{attendu}T00:00:00+00:00")

    def test_l_alerte_part_une_fois_par_mois(self):
        dits = []
        with mock.patch.object(annonces, "dire", lambda salon, texte, sonne=False: dits.append((salon, texte))):
            suivi.relever_les_minutes()
            self.assertEqual(dits, [])  # loin du seuil
            regler(self, MINUTES_INCLUSES=15)
            suivi.relever_les_minutes()
            suivi.relever_les_minutes()
            minutes.relever(force=True)  # un relevé neuf ne l'oublie pas
            suivi.relever_les_minutes()
            regler(self, MINUTES_ALERTE=0)
        self.assertEqual([salon for salon, _ in dits], ["alertes"])
        self.assertIn("environ 87 % du mois utilisées (13 sur 15)", dits[0][1])
        self.assertFalse(minutes.montrer()["alerte"])  # éteinte


class Lecture(unittest.TestCase):
    def test_ce_que_dit_gh_meme_en_echec(self):
        sortie = "HTTP/2.0 404 Not Found\r\nX-Accepted-Oauth-Scopes: user\r\nX-Oauth-Scopes: repo\r\n\r\n{\"message\": \"Not Found\"}"
        with mock.patch.object(subprocess, "run", lambda *_, **__: subprocess.CompletedProcess([], 1, sortie, "gh: Not Found (HTTP 404)")):
            self.assertEqual(minutes._demander("x"), (404, {"x-accepted-oauth-scopes": "user", "x-oauth-scopes": "repo"}, {"message": "Not Found"}))
        with mock.patch.object(subprocess, "run", mock.Mock(side_effect=OSError)):
            self.assertEqual(minutes._demander("x"), (0, {}, None))


del GitHub  # ses tests sont ceux de qui en hérite

if __name__ == "__main__":
    unittest.main()
