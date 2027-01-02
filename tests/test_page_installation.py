"""Ce que la page montre selon l'installation : son nom, ses comptes, ce qui est branché, qui entre. La vraie page, dans Node seul,
devant un projet inventé (tests/page_installation.cjs)."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from atboard.versions import acces
from tests import NODE, OUTIL
from tests.test_page_modules import PAGE, B, node


CODEX = {"nom": "ChatGPT", "sigle": "GPT", "connecteur": "chatgpt", "abonnement": "ChatGPT", "modeles": [], "defaut": {"modele": "", "effort": ""}, "capacite": 0, "pret": True}


def _compte(nom, abonnement, modeles, effort, capacite):
    return {"nom": nom, "sigle": nom[:3], "connecteur": "claude", "abonnement": abonnement, "modeles": modeles, "defaut": {"modele": modeles[0], "effort": effort}, "capacite": capacite}


class Essai(unittest.TestCase):
    def test_seule_la_page_a_l_essai_propose_le_lab_sur_demande(self):
        with tempfile.TemporaryDirectory() as dossier:
            config = Path(dossier) / "projet.toml"
            config.write_text('[projet]\ndomaine = "example.org"\n')
            for option in ([], ["--lab"]):
                sortie = subprocess.check_output(["./essai.sh", "--config", config, "--a-blanc", *option], cwd=OUTIL, text=True)
                self.assertEqual(["-page " in ligne for ligne in sortie.splitlines() if "ATBOARD_ESSAI_LAB=1" in ligne], [True] if option else [])

            def page(essai):
                env = {**os.environ, "ATBOARD_CONFIG": str(config), "ATBOARD_ESSAI_LAB": "1"}
                env.pop("ATBOARD_PAGE_ORIGINE", None)
                if essai:
                    env["ATBOARD_PAGE_ORIGINE"] = "https://dev.example.org:9453"
                code = 'import json; from atboard.socle import declaration; print(json.dumps(declaration.pour_la_page()))'
                lu = json.loads(subprocess.check_output([sys.executable, "-B", "-c", code], cwd=OUTIL, env=env))
                return lu["modules"]["lab"], lu["page_installee"]

            self.assertEqual(page(False), (False, ""))
            self.assertEqual(page(True), (True, "https://dev.example.org"))
            config.write_text(config.read_text() + "[lab]\nactif = false\n")
            self.assertEqual(page(True), (False, "https://dev.example.org"))


@unittest.skipUnless(NODE, "node absent")
class Installation(unittest.TestCase):
    """Ce que la page montre dépend de l'installation (js/installation.js), jamais d'un nom ou d'une adresse écrits dans la page.
    Sans réglage : celle des tests (deux comptes et Codex, une app, ni aperçu ni images, l'outil suivi, des PR étiquetées)."""

    TROIS = {"comptes": {"principal": _compte("Principal", "Claude Max", ["opus"], "high", 4), "renfort": _compte("Renfort", "Claude Team", ["sonnet", "haiku"], "medium", 3),
                         "second": _compte("Second", "Claude Pro", ["opus"], "medium", 2), "codex": CODEX},
             "compte_defaut": "renfort", "relecteurs": ["codex", "principal", "renfort", "second"]}  # fmt: skip
    SEUL = {"projet": "Mon appli", "comptes": {"solo": _compte("Solo", "Claude Max", ["haiku", "opus"], "low", 3)}, "compte_defaut": "solo", "relecteurs": ["solo"]}
    vus = {}

    def voir(self, reglage=None, parcours="portrait", code=200):
        cle = (parcours, json.dumps(reglage or {}, sort_keys=True), code)
        if cle not in self.vus:  # le même portrait sert à plusieurs tests
            self.vus[cle] = node("page_installation.cjs", PAGE, parcours, cle[1], str(code))
        return self.vus[cle]

    def test_l_onglet_et_l_en_tete_portent_le_nom_du_projet(self):
        self.assertEqual((self.voir()["titre"], self.voir()["marque"]), ("Atboard · Projet", ["DEV Projet", "DEV.Projet"]))
        self.assertEqual((self.voir(self.SEUL)["titre"], self.voir(self.SEUL)["marque"]), ("Atboard · Mon appli", ["DEV Mon appli", "DEV.Mon appli"]))
        self.assertEqual((self.voir({"projet": ""})["titre"], self.voir({"projet": ""})["marque"]), ("Atboard", ["DEV", "DEV"]))

    def test_un_projet_montre_chez_un_autre_se_nomme_a_chaque_demande(self):
        """Et l'en-tête ne porte que le nom du projet ouvert : rien n'y mène à un autre."""
        ici = self.voir(parcours="demandes")
        self.assertEqual((ici["choix"], [u for u in ici["demandes"] if "projet=" in u]), (0, []))  # celui qui a la page ne se nomme pas
        la_bas = self.voir({"projet": "Autre", "prefixe": "autre", "chez": True}, "demandes")
        self.assertEqual((la_bas["marque"][1], la_bas["choix"]), ("DEV.Autre", 0))
        for vu in (ici, la_bas):
            self.assertEqual(vu["liens"], [["Voir main", "https://dev.example.org:8443/__vue/main"]])
        self.assertGreater(len(la_bas["demandes"]), 3)
        self.assertEqual([u for u in la_bas["demandes"] if "projet=autre" not in u], [])  # données, relevé, conversation, commandes : toutes

    def test_un_compte_sans_serveur_montre_ses_sessions_sans_plafond(self):
        zero = self.voir({"comptes": {"principal": _compte("Principal", "Claude Max", ["opus"], "high", 0), "second": _compte("Second", "Claude Pro", ["opus"], "medium", 2)}, "sans_serveur": ["principal"]})
        self.assertEqual((zero["carres"][0], zero["valeurs"][:2]), (["principal", "Pri", "c1"], ["2", "1/2"]))  # ni « 2/0 », ni l'air éteint

    def test_les_comptes_sont_ceux_de_l_installation_dans_son_ordre(self):
        deux, trois = self.voir(), self.voir(self.TROIS)
        self.assertEqual(deux["carres"], [["principal", "Pri", "c1"], ["second", "Sec", "c2"], ["codex", "GPT", "codex"], ["", None, ""]])  # le dernier : la machine
        self.assertEqual((deux["neuve"]["comptes"], deux["neuve"]["reglage"]), ([["principal", "Principal", "true"], ["second", "Second", "false"], ["codex", "ChatGPT", "false"]], ["opus", "xhigh"]))
        self.assertEqual((deux["neuve"]["modeles"], deux["neuve"]["efforts"]), (["fable", "opus", "sonnet", "haiku"], [["low", "Faible"], ["medium", "Moyenne"], ["high", "Élevée"], ["xhigh", "Très élevée"], ["max", "Max"]]))
        self.assertEqual(deux["relire"], [["codex", "ChatGPT"], ["principal", "Principal"], ["second", "Second"]])
        # Un troisième compte, rangé entre les deux, et pris par défaut : la teinte suit le RANG, pas le nom.
        self.assertEqual(trois["carres"], [["codex", "GPT", "codex"], ["principal", "Pri", "c1"], ["renfort", "Ren", "c2 eteinte"], ["second", "Sec", "c3"], ["", None, ""]])
        self.assertEqual(trois["neuve"], {**deux["neuve"], "comptes": [["codex", "GPT", "false"], ["principal", "Pri", "false"], ["renfort", "Ren", "true"], ["second", "Sec", "false"]],
                                          "reglage": ["sonnet", "medium"], "modeles": ["sonnet", "haiku"]})  # fmt: skip
        self.assertEqual(trois["relire"], [["codex", "GPT"], ["principal", "Pri"], ["renfort", "Ren"], ["second", "Sec"]])  # à quatre, les noms ne tiennent plus : les sigles
        self.assertEqual([(c["compte"], c["teinte"]) for c in trois["cartes"].values()], [("Sec", "c3"), ("GPT", "codex"), ("Pri", "c1")])

    def test_un_seul_compte_ne_se_choisit_pas_et_codex_eteint_ne_se_montre_pas(self):
        seul = self.voir(self.SEUL)
        self.assertEqual(seul["carres"], [["solo", "Sol", "c1 eteinte"], ["", None, ""]])
        self.assertEqual((seul["neuve"]["comptes"], seul["neuve"]["reglage"], seul["neuve"]["modeles"]), ([], ["haiku", "low"], ["haiku", "opus"]))
        self.assertEqual((seul["relire"], [c["compte"] for c in seul["cartes"].values()]), ([["solo", "Solo"]], ["Sol", "Sol"]))

    def test_sans_app_rien_ne_propose_de_l_ouvrir(self):
        self.assertEqual(self.voir()["main"], [["Voir main", "https://dev.example.org:8443/__vue/main"]])
        for reglage in ({"app": ""}, {"app": "", "modules": {"apercu": True}}):  # un aperçu sans app où le montrer n'en est pas un
            sans = self.voir(reglage)
            self.assertEqual(sans["main"], [])
            self.assertEqual([c for c in sans["cartes"].values() if "Voir" in c["boutons"] or any("Aperçu" in e for e in c["etapes"])], [])

    def test_l_apercu_ne_se_montre_que_s_il_est_branche(self):
        sans, avec = self.voir(), self.voir({"modules": {"apercu": True}})
        self.assertEqual(sans["cartes"][f"tache/{B}"], {"compte": "Sec", "teinte": "c2", "etapes": ["CIRéussie", "Relecture3 points", "FusionPrête"], "puces": ["Agent disponible", "Risque moyen"], "boutons": ["Fusionner", "Corriger · 3"]})
        # Rien de l'aperçu dans la fusion non plus.
        controles = ["CIréussie sur cette versionRéussi", "Relecturefaite sur une version d'avant, le code a changé depuisÀ refaire",
                     "Corrections3 remarques à corriger ; 1 de plus : l'agent les dit corrigéesPas fait", "Corrections reluespersonne n'a relu ces correctionsPas fait", "Ton essaiaucun essai notéPas fait"]  # fmt: skip
        self.assertEqual((sans["fusion"]["lignes"], sans["fusion"]["mots"][1:], sans["fusion"]["boutons"]), ([*controles, "Risque moyen6 fichiers"], [], ["Fusionner"]))
        # Branché, il se conseille : l'étape Fusion ne l'attend pas, et « Fusionner » reste à côté de « Voir », sans rien attester du rendu.
        self.assertEqual(avec["cartes"][f"tache/{B}"]["etapes"], ["CIRéussie", "Relecture3 points", "AperçuConseillé", "FusionPrête"])
        self.assertEqual(avec["cartes"][f"tache/{B}"]["boutons"], ["Voir", "Fusionner", "Corriger · 3"])
        self.assertEqual((avec["fusion"]["lignes"][5], avec["fusion"]["mots"][1:], avec["fusion"]["boutons"]), ("Aperçu ouvertpas encore", ["Changements visibles : regarde l'aperçu."], ["Voir", "Fusionner"]))
        self.assertNotIn("regarde", avec["fusion"]["envoi"])

    def test_les_images_ne_se_montrent_que_si_elles_sont_branchees(self):
        """La tâche A porte trois vues dans les données : sans le module, ni onglet ni planche."""
        self.assertEqual(self.voir()["onglets"], ["conversation", "details"])
        self.assertEqual(self.voir({"modules": {"captures": True}})["onglets"], ["conversation", "images", "details"])

    def test_la_carte_de_l_outil_ne_se_montre_que_s_il_s_installe_d_ici(self):
        self.assertRegex(self.voir()["outil"], "^Atboard ?Version du 19 déc., 14:59 en service ?Fusionnée, pas encore installée.*Installer$")
        self.assertEqual(self.voir({"modules": {"outil": False}})["outil"], "")

    def test_le_risque_ne_se_montre_que_si_les_pr_en_portent_l_etiquette(self):
        sans = self.voir({"risque_etiquete": False})
        self.assertEqual([c["puces"] for c in self.voir()["cartes"].values()], [["Agent disponible", "Risque moyen"], ["Risque faible"], []])
        self.assertEqual([c["puces"] for c in sans["cartes"].values()], [["Agent disponible"], [], []])
        self.assertEqual(sans["fusion"]["lignes"][-1], "Changement6 fichiers")

    def test_l_historique_se_passe_de_versions_et_de_livraisons(self):
        """Le service seul n'en dit rien (ni `jalons`, ni `livraisons`, ni `production`) : rien à montrer. Un module du projet les ajoute : elles se montrent."""
        self.assertEqual((self.voir()["historique"], self.voir()["traits"]), (20, []))
        avec = self.voir({"ajouts": True})
        self.assertEqual((avec["historique"], avec["traits"]), (20, ["site 1.4.1 · api 2.0.3 en production 18 déc.", "v1.4.1", "site 1.4.0 en production 16 déc.", "v1.4.0"]))

    def test_qui_n_entre_pas_sait_ou_se_connecter(self):
        delegue, projet = self.voir(code=401, parcours="ecran"), self.voir({"acces": {"connexion": "https://app.example.org/connexion"}}, "ecran", 401)
        self.assertEqual((delegue["dit"], delegue["liens"], delegue["mot"], delegue["contenu"], delegue["tache"]), ("Session expirée", [], "Connecte-toi au projet, puis reviens ici.", False, False))
        self.assertEqual((projet["liens"], projet["mot"]), ([["Se connecter", "https://app.example.org/connexion"]], None))
        for douteuse in ("javascript:alert(1)", "//ailleurs.example.org", "data:text/html,x"):  # un réglage n'est pas un lien pour autant
            self.assertEqual(self.voir({"acces": {"connexion": douteuse}}, "ecran", 401)["liens"], [], douteuse)
        ici = self.voir({"acces": {"mode": "proprietaire", "connexion": "https://app.example.org/connexion"}}, "ecran", 401)
        self.assertEqual((ici["dit"], ici["liens"], ici["mot"]), ("Session expirée", [["Se connecter", "/__vue/connexion"]], None))  # la porte de la page, sur SON origine

    def test_un_refus_et_une_panne_ne_se_confondent_pas(self):
        refus = self.voir(code=403, parcours="ecran")
        self.assertEqual((refus["dit"], refus["liens"], refus["boutons"]), ("Accès réservé au propriétaire", [["Ouvrir main", "https://dev.example.org:8443/__vue/main"]], []))
        self.assertEqual((self.voir(code=503, parcours="ecran")["dit"], self.voir({"acces": {"mode": "proprietaire"}}, "ecran", 503)["dit"]), ("API injoignable", "Service indisponible"))
        panne = self.voir({"app": ""}, "ecran", 500)
        self.assertEqual((panne["dit"], panne["liens"], panne["boutons"]), ("Page indisponible", [], ["Réessayer"]))

    def test_se_deconnecter_est_un_formulaire_que_la_page_laisse_partir(self):
        """Le service ferme la session, efface le cookie et renvoie à sa porte (303) : une navigation, pas un appel de la page."""
        self.assertFalse(self.voir()["pied"])  # connexion déléguée : sortir se fait dans le projet, cette adresse n'y existe pas
        vu = self.voir({"acces": {"mode": "proprietaire"}}, "sortir")
        self.assertEqual((vu["pied"], vu["forme"], vu["bouton"]), (True, ["FORM", "post", acces.DECONNEXION], ["submit", "Se déconnecter"]))
        self.assertEqual((vu["libre"], vu["appels"]), (True, []))  # le toucher n'est pas retenu, rien ne part par `fetch`

    def test_un_apercu_reserve_au_proprietaire_le_dit(self):
        """« voir » et « arreter » font travailler la machine : selon l'installation, le service les refuse (403) à un autre compte."""
        vu, rien = self.voir({"modules": {"apercu": True}}, "reserve"), {"apercu": "", "retenu": None}
        self.assertEqual(vu["voir"], {"toast": "Aperçu réservé au propriétaire", **rien})  # rien ne se prépare, rien n'est retenu
        self.assertEqual((vu["autre"], vu["muet"]), ({"toast": "un aperçu se prépare déjà", **rien}, {"toast": "Service injoignable", **rien}))
        self.assertEqual(vu["arreter"], {"toast": "Aperçu réservé au propriétaire", "apercu": "Aperçu · 8c2c24b Une étape plus tôt Ouvrir", "retenu": None})
        self.assertEqual((vu["eteint"], vu["appels"]), ({"toast": "", **rien}, ["/__versions/voir"] * 3 + ["/__versions/arreter"] * 2))

    def test_plusieurs_apercus_se_lisent_s_ouvrent_et_se_ferment(self):
        vu = self.voir({"modules": {"apercu": True}}, "plusieurs")
        a, _ = vu["attendus"]
        self.assertEqual((vu["rien"]["titre"], vu["rien"]["liste"], vu["rien"]["a"][:2], vu["construit"]["b"][:2]), (None, [], ["absent", "Voirà construire"], ["construit", "Voirconstruite"]))
        trois = vu["trois"]
        self.assertEqual((trois["titre"], trois["a"][:2], trois["b"][:2]), ("Aperçus 3/3", ["pret", "Voirprête"], ["preparation", "Voiren construction"]))
        self.assertEqual([[bouton.split(" ")[0] for bouton in ligne[2]] for ligne in trois["liste"]], [["Ouvrir", "Fermer"], ["Fermer"], ["Réessayer", "Fermer"]])
        self.assertEqual((trois["liste"][1][1], trois["liste"][2][3]), ("Construction · 0 s", "<b>npm</b> : 1"))  # le journal d'un échec est du texte
        self.assertEqual(vu["ouvre"], [["/__versions/choisir"], [a]])
        self.assertEqual(vu["reserve"], ["Aperçu réservé au propriétaire", 3])
        self.assertEqual((vu["ferme"]["titre"], vu["ferme"]["a"][0], len(vu["ferme"]["liste"])), ("Aperçus 2/3", "absent", 2))  # les autres restent
        self.assertEqual((vu["demande"]["a"][0], len(vu["demande"]["liste"])), ("preparation", 3))
        self.assertEqual(vu["suivi"], [a])  # celle qu'on a demandée s'ouvre dès qu'elle est prête, pas une autre

    def test_les_cartes_et_les_comptes_devant_un_apercu(self):
        """Le parcours que lit aussi test_jetons.py : il tourne, dans une installation qui sert un aperçu."""
        vu = node("page_comptes.cjs", PAGE)
        self.assertEqual({*vu}, {"cartes", "comptes", "replie", "etats", "relais", "confie", "passees", "fusion", "rythmes", "couts", "sans", "nom"})
        self.assertEqual([c[0] for c in vu["cartes"]], ["GPT", "Pri", "Sec"])  # devant : une PR à fusionner, puis une réponse à donner
        self.assertEqual(vu["etats"]["prete"]["etapes"], ["CIRéussie", "RelectureFacultative", "AperçuOuvert", "FusionPrête"])


if __name__ == "__main__":
    unittest.main()
