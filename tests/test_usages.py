"""Ce que chacun règle selon ses habitudes : ses heures, ses délais, l'adresse de sa page, ce qui se dit aux agents, sa façon de fusionner."""

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from atboard.conversations import transcription
from atboard.outil import nouveaute, projets
from atboard.pr import github, regles, rendu
from atboard.socle import reglages
from atboard.taches import lancement, menage
from atboard.versions import apercus, echanges, fusion, gardees, mot_de_passe, publication
from installation import exemple, prerequis, rendre
from tests import OUTIL, test_sans_pr
from tests.aides import TETE
from tests.test_reglages import lance

DIT = ("import json; from atboard.socle import reglages as r; from installation import rendre; "
       "print(json.dumps({**{n: getattr(r, n) for n in ('HOTE', 'ORIGIN', 'ADRESSE_PAGE', 'ACCES_JOURS', 'FUSION', 'MENAGE_JOURS', 'CONSIGNES')}, "
       "'nginx': '' if r.CHEZ else rendre.nginx(), 'unites': rendre.unites()}))")  # fmt: skip


class Reglages(unittest.TestCase):
    """Un fichier de réglages, lu par un processus neuf comme le fait un service."""

    def lus(self, toml, porte=""):
        with tempfile.TemporaryDirectory() as tmp:
            for nom, texte in (("porte", porte), ("ici", toml.replace("PORTE", f"{tmp}/porte.toml"))):
                with open(f"{tmp}/{nom}.toml", "w", encoding="utf-8") as f:
                    f.write(texte)
            env = {**{k: v for k, v in os.environ.items() if not k.startswith("ATBOARD_")}, "ATBOARD_CONFIG": f"{tmp}/ici.toml", "ATBOARD_COMPTES": ""}
            fait = subprocess.run([sys.executable, "-B", "-c", DIT], cwd=OUTIL, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(fait.returncode, 0, fait.stderr)
        return json.loads(fait.stdout)

    def test_l_adresse_que_l_on_veut(self):
        vu = self.lus('[projet]\ndepot = "/srv/projet"\ndomaine = "example.org"\n[page]\nhote = " Agents.Example.org. "\n')
        self.assertEqual((vu["HOTE"], vu["ORIGIN"], vu["ADRESSE_PAGE"]), ("agents.example.org", "https://agents.example.org", "https://agents.example.org"))
        self.assertEqual(set(re.findall(r"(?m)^\s*server_name (.+);$", vu["nginx"])), {"agents.example.org"})
        self.assertIn("/etc/letsencrypt/live/agents.example.org/fullchain.pem", vu["nginx"])
        self.assertNotIn("dev.example.org", vu["nginx"] + "".join(vu["unites"].values()))
        sans = self.lus('[projet]\ndepot = "/srv/projet"\n[page]\nhote = "agents.example.org"\n')  # le domaine ne sert alors à rien
        self.assertEqual(sans["ORIGIN"], "https://agents.example.org")

    def test_un_projet_montre_ailleurs_prend_l_adresse_et_la_duree_de_cette_page(self):
        porte = '[projet]\ndepot = "/srv/un"\ndomaine = "example.org"\n[page]\nhote = "agents.example.org"\n[acces]\njours = 7\n'
        vu = self.lus('prefixe = "second"\n[projet]\ndepot = "/srv/deux"\n[page]\nchez = "PORTE"\nhote = "ailleurs.example.net"\n[acces]\njours = 90\n', porte)
        self.assertEqual((vu["ADRESSE_PAGE"], vu["ACCES_JOURS"]), ("https://agents.example.org/__versions/?projet=second", 7))

    def test_les_delais_et_la_fusion(self):
        lire = lambda toml: [self.lus('[projet]\ndepot = "/srv/projet"\ndomaine = "example.org"\n' + toml)[n] for n in ("ACCES_JOURS", "MENAGE_JOURS", "FUSION")]  # noqa: E731
        self.assertEqual(lire(""), [30, 2, "squash"])
        self.assertEqual(lire('[acces]\njours = 7\n[taches]\nmenage = 0\n[pr]\nfusion = "merge"\n'), [7, 0, "merge"])
        self.assertEqual(lire('[acces]\njours = 9999\n[taches]\nmenage = -3\n[pr]\nfusion = "rebase"\n'), [400, 0, "squash"])
        self.assertEqual(mot_de_passe.DUREE, reglages.ACCES_JOURS * 86400)


class Heures(unittest.TestCase):
    def minuteurs(self, **heures):
        with mock.patch.dict(reglages.HORAIRES, heures):
            return {nom: m[1] for nom, texte in rendre.unites().items() if (m := re.search(r"(?m)^OnCalendar=(.+)$", texte))}

    def test_chacune_a_la_sienne(self):
        nom = f"{reglages.PREFIXE}-{{}}.timer".format
        avant, vues = self.minuteurs(), self.minuteurs(menage="3:05", brief="08:30")
        self.assertEqual((vues[nom("menage")], vues[nom("brief")]), ("*-*-* 03:05:00", "*-*-* 08:30:00"))
        self.assertEqual({k for k in vues if vues[k] != avant[k]}, {nom("menage"), nom("brief")})
        with mock.patch.object(rendre, "FUSEAU", "Europe/Paris"):
            self.assertEqual(self.minuteurs(bilan="19:00")[nom("bilan")], "*-*-* 19:00:00 Europe/Paris")

    def test_une_heure_qui_ne_se_lit_pas_arrete_l_installation_avant_tout(self):
        for faux in ("24:00", "4h30", "", "04:30:00", "04:30\nExecStart=/bin/true", "*:0/1"):
            with self.assertRaisesRegex(rendre.Erreur, r"`\[horaires\] menage`"):
                self.minuteurs(menage=faux)
        with mock.patch.dict(reglages.HORAIRES, menage="25:00"), mock.patch.object(prerequis, "_programmes", lambda m: []), mock.patch.object(prerequis, "_agents", lambda m: []), \
                mock.patch.object(prerequis, "_depot", lambda m: []), mock.patch.object(prerequis, "_voisines", lambda m: []):  # fmt: skip
            self.assertIn(prerequis.BLOQUE, [niveau for niveau, texte in prerequis.verifier(mock.Mock()) if "[horaires] menage" in texte])


class Refuses(unittest.TestCase):
    def test_ce_qui_ne_se_lit_pas_arrete_l_installation_avant_tout(self):
        """Lu seulement en route, un tel réglage laisserait la machine à moitié changée ; un chemin relatif ne mènerait nulle part."""
        for nom, faux, dit in (("MEMOIRE_AGENTS", "101%", "`[charge] memoire` : « 101% »"), *((nom, faux, f"{quoi} : « {faux} » n'est pas un chemin absolu") for nom, quoi in prerequis.ABSOLUS.items() for faux in ("a/moi", ""))):
            with mock.patch.object(reglages, nom, faux), mock.patch.object(prerequis, "_programmes", lambda m: []), mock.patch.object(prerequis, "_agents", lambda m: []), \
                    mock.patch.object(prerequis, "_depot", lambda m: []), mock.patch.object(prerequis, "_voisines", lambda m: []):  # fmt: skip
                self.assertEqual([niveau for niveau, texte in prerequis.verifier(mock.Mock()) if dit in texte], [prerequis.BLOQUE], dit)

    def test_aucun_chemin_relatif_n_y_echappe(self):
        """Chacun de `[chemins]`, tel qu'il s'écrit dans le fichier : un réglage neuf aussi."""
        dit = ("from unittest import mock; from installation import prerequis as p\nfor nom in ('_programmes', '_agents', '_depot', '_voisines', '_porte'): setattr(p, nom, lambda *_: [])\n"
               "print(*(texte for niveau, texte in p.verifier(mock.Mock()) if niveau == p.BLOQUE), sep='\\n')")  # fmt: skip
        for cle in exemple.complet()["chemins"]:
            fait = lance(dit, f'[projet]\ndepot = "/srv/projet"\n[chemins]\n{cle} = "a/moi"\n')
            self.assertRegex(fait.stdout, rf"(?m)^`\[chemins\] {cle}` : « a/moi", fait.stderr)


class CeQuiSeDitAuxAgents(unittest.TestCase):
    MOTS = "Toujours une PR.\n\n  Lance toute la suite avant de la passer prête"

    def test_les_mots_du_proprietaire_remplacent_ceux_de_l_outil(self):
        avant = lancement.accueil("t")
        self.assertTrue("choisis le plus léger" in avant and "ne lance que les tests" in avant)
        with mock.patch.object(reglages, "CONSIGNES", " ".join(self.MOTS.split())):
            accueil, reprise = lancement.accueil("t"), lancement.contexte("t", "tache/t", None, "/w/t")
        for texte in (accueil, reprise):
            self.assertIn("Toujours une PR. Lance toute la suite avant de la passer prête. ", texte)
            self.assertNotIn("choisis le plus léger", texte)
        self.assertNotIn("ne lance que les tests", accueil)
        for reste in ("Tu travailles dans ton worktree, sur la branche tache/t", "jamais sur main", "Le propriétaire fusionne, jamais toi", "passent avant celles-ci"):
            self.assertIn(reste, accueil)
        # La conversation ne montre que ce que le propriétaire a écrit pour cette tâche.
        self.assertEqual(transcription.ATBOARD_APRES.sub("", f"corrige le tri\n\n{accueil}"), "corrige le tri")
        self.assertEqual(transcription.ATBOARD_AVANT.sub("", f"{reprise}\n\ncontinue"), "continue")

    def test_ils_ne_font_pas_oublier_que_le_projet_n_accepte_que_des_pr(self):
        """`[pr] toujours` est tenu par le service : sans le savoir, l'agent s'arrêterait à un commit que personne ne pourrait poser."""
        dit = "Lance toute la suite. Du code, même un petit changement, passe toujours par une PR. "
        for voulu in (True, False):
            with mock.patch.multiple(reglages, CONSIGNES="Lance toute la suite", TOUJOURS_PR=voulu):
                for texte in (lancement.accueil("t"), lancement.contexte("t", "tache/t", None, "/w/t")):
                    self.assertEqual((dit in texte, "Lance toute la suite. " in texte), (voulu, True))

    def test_ni_que_le_proprietaire_valide_le_brouillon(self):
        """`[pr] validation` : sans le savoir, l'agent passerait sa PR en prête, et sa CI partirait avant l'essai."""
        for voulu in (True, False):
            with mock.patch.multiple(reglages, CONSIGNES="Lance toute la suite", VALIDATION=voulu):
                for texte in (lancement.accueil("t"), lancement.contexte("t", "tache/t", None, "/w/t")):
                    self.assertEqual(("sans gh pr ready" in texte, "Lance toute la suite. " in texte), (voulu, True))

    def test_un_projet_de_plus_prend_les_memes_habitudes(self):
        ici = {"horaires": {"menage": "03:00"}, "taches": {"consignes": "Toujours une PR.", "menage": 5}}
        with mock.patch.object(projets, "_tous", lambda: [(os.path.realpath(reglages.CONFIG), ici)]):
            ecrit = projets.reglages_de("jeu", "Jeu", "/srv/jeu", "exemple/jeu")
        self.assertIn('\n[horaires]\nmenage = "03:00"\n\n[taches]\nconsignes = "Toujours une PR."\nmenage = 5\n', ecrit)


class Menage(test_sans_pr.SansPR):
    def test_les_jours_de_silence_se_reglent(self):
        path = self.tache("question")

        def depuis(jours, regle):
            vieux = self.dernier = time.time() - jours * 86400
            os.utime(path, (vieux, vieux))
            with mock.patch.object(reglages, "MENAGE_JOURS", regle):
                return self.dire(menage.cmd_menage)[1]

        self.assertIn("Gardé : question", depuis(3, 5))
        self.assertIn("Gardé : question", depuis(300, 0))  # 0 : jamais
        self.assertIn("À retirer (à blanc ; --oui pour le faire) : question — rien à garder (ni commit à elle, ni modification), et muette depuis 6 jour(s)", depuis(6, 5))


class Fusion(unittest.TestCase):
    def test_la_page_fusionne_comme_le_projet_le_veut(self):
        recues, pr = [], {"number": 7, "headRefOid": TETE, "state": "OPEN"}

        def run(commande, **_):
            recues.append(commande)
            return subprocess.CompletedProcess(commande, 0, json.dumps(pr), "")

        with mock.patch.object(fusion.subprocess, "run", run), mock.patch.object(fusion.subprocess, "Popen"), mock.patch.object(github, "fetch_pr_head", lambda pr: TETE), \
                mock.patch.object(github, "pr_files", lambda tete: []), mock.patch.object(regles, "merge_refusal", lambda *a: None), mock.patch.object(regles, "installe", lambda f: False), \
                mock.patch.object(rendu, "examiner", lambda *a: None), mock.patch.object(apercus, "previews_opened", lambda: []), mock.patch.object(echanges, "close_conversation", lambda pr: "close"), \
                mock.patch.object(publication, "oublier"), mock.patch.object(gardees, "expire_payload"):  # fmt: skip
            for voulue in ("squash", "merge"):
                with mock.patch.object(reglages, "FUSION", voulue):
                    self.assertEqual(fusion.merge_pr(7, TETE, None, None), ({"conversation": "close", "installation": None}, None))
                self.assertEqual(recues[-1][3:], ["7", f"--{voulue}", "--match-head-commit", TETE])  # la tête confirmée, elle seule

    def test_une_fusion_compte_pour_une_pr_et_ne_se_lit_pas_deux_fois(self):
        sujets = ["Merge pull request #12 from moi/tri", "feat: le tri", "fix: la page (#11)"]
        self.assertEqual(nouveaute.titres(sujets), ["feat: le tri", "fix: la page"])
        lu = {"nombre": 3, "sujets": sujets, "tete": TETE}
        with mock.patch.object(publication.depot, "nom_github", lambda: "exemple/projet"), mock.patch.object(publication.depot, "gh", lambda *a: True), \
                mock.patch.object(nouveaute, "publiees", lambda ou: {"0.1.0": TETE}), mock.patch.object(nouveaute, "comparer", lambda *a: lu), mock.patch.object(publication, "_tests", lambda *a: "verts"):  # fmt: skip
            self.assertEqual(publication._attend()[0]["branches"], 2)


if __name__ == "__main__":
    unittest.main()
