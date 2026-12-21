"""La page en modules : ils se tiennent, la page les annonce tous, le service les sert tels quels. Et la vraie page, dans
Node seul, devant un projet inventé (tests/page_*.cjs : un petit DOM écrit ici, ni navigateur ni dépendance).

    python3 -m unittest tests.test_page_modules
"""

import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from atboard.socle import declaration, reglages
from atboard.versions import acces, page
from tests import NODE, OUTIL, lire

PAGE = f"{OUTIL}/page"
MODULES = sorted(os.path.basename(p) for p in glob.glob(f"{PAGE}/js/*.js"))
STYLES = sorted(os.path.basename(p) for p in glob.glob(f"{PAGE}/styles/*.css"))
ECRITS = [f"js/{m}" for m in MODULES if m != "installation.js"] + [f"styles/{s}" for s in STYLES] + ["index.html"]  # écrits pour toute installation
A, B, C = "export-csv", "tri-colonnes", "delai-de-frappe"  # les tâches du projet inventé (tests/page_donnees.cjs)


def node(script, *arguments):
    """Ce qu'un script de tests/ écrit en JSON, lancé par Node ; son erreur, s'il échoue."""
    fait = subprocess.run([NODE, "--no-warnings", f"{OUTIL}/tests/{script}", *arguments], capture_output=True, text=True, timeout=60)
    if fait.returncode:
        raise AssertionError(f"{script} {' '.join(arguments[1:])} : {fait.stderr[-900:]}")
    return json.loads(fait.stdout)


class Modules(unittest.TestCase):
    @unittest.skipUnless(NODE, "node absent")
    def test_chaque_nom_est_declare_ou_importe(self):
        self.assertEqual(node("page_modules.cjs", f"{PAGE}/js"), [])

    @unittest.skipUnless(NODE, "node absent")
    def test_le_controle_voit_ce_qu_il_doit_voir(self):
        """Le contrôle est écrit ici, sans analyseur (page_modules_essai.cjs) : chaque faute qu'il cherche, aucune dans des formes
        justes et tordues, et devant une forme que la page n'emploie pas il s'arrête ou se plaint, jamais il ne se tait."""
        vu = node("page_modules_essai.cjs")
        self.assertEqual(vu["fautes"], ["a.js : absent importé pour rien", "a.js : absent n'existe pas dans ./b.js", "a.js : compteur réaffecté, alors qu'un autre module l'exporte",
                                        "a.js : inutile importé pour rien", "a.js : oublie ne sert à rien", "a.js : seul exporté pour rien", "a.js:5 inconnu : ni déclaré, ni importé"])  # fmt: skip
        self.assertEqual([x if isinstance(x, list) else x.split(" : ")[1] for x in vu["inconnues"]], [*["forme que ce contrôle ne connaît pas"] * 7, ["d.js:1 boucle : ni déclaré, ni importé"]])

    def test_une_classe_nue_n_est_definie_que_dans_une_feuille(self):
        """« .points » de l'activité rangeait côte à côte les remarques de l'onglet Points : ce que dit une classe nue vaut pour toute la page."""
        ou = {}
        for feuille in STYLES:
            regles = re.sub(r"/\*.*?\*/", "", lire(f"page/styles/{feuille}"), flags=re.S)
            for selecteurs in re.findall(r"([^{}]+)\{", regles):
                for nue in (s.strip() for s in selecteurs.split(",")):
                    if re.fullmatch(r"\.[a-z-]+", nue):
                        ou.setdefault(nue, set()).add(feuille)
        fiche = {".handle", ".sheet-head", ".sheet-err", ".tabs"}  # la saisie les resserre exprès, clavier ouvert
        self.assertEqual({k: v for k, v in ou.items() if len(v) > 1 and k not in fiche}, {})

    def test_la_page_les_annonce_tous(self):
        """Un module oublié ici serait découvert par un import, donc un aller-retour plus tard sur un téléphone."""
        html = lire("page/index.html")
        self.assertEqual(sorted(re.findall(r'<link rel="modulepreload" href="js/([a-z]+\.js)">', html)), [m for m in MODULES if m != "main.js"])
        self.assertEqual(sorted(re.findall(r'<link rel="stylesheet" href="styles/([a-z]+\.css)">', html)), STYLES)
        self.assertEqual(re.findall(r"<script[^>]*>", html), ['<script type="module" src="js/main.js">'])
        self.assertNotRegex(html, r"\son[a-z]+=")  # un module n'a pas de fonction globale à appeler

    def test_rien_ne_vient_d_ailleurs(self):
        """Ni police, ni image, ni script d'un autre site ; l'icône de l'onglet est dans la page ; l'adresse de l'app vient de l'installation."""
        for chemin in ECRITS:
            texte = lire(f"page/{chemin}")
            self.assertEqual({*re.findall(r"https?://[^\s'\"`)<]+", texte)} - {"http://www.w3.org/2000/svg"}, set(), chemin)
            self.assertNotRegex(texte, r"@import|@font-face|url\(\s*['\"]?(?!data:)", chemin)
        html = lire("page/index.html")
        self.assertRegex(html, r'<link rel="icon" href="data:image/svg\+xml,')
        self.assertEqual(re.findall(r"<(?:img|iframe|object|embed|audio|video|source)\b", html), [])

    def test_la_marque_est_celle_de_l_outil_et_le_nom_celui_du_projet(self):
        html = lire("page/index.html")
        self.assertIn("<title>atboard</title>", html)  # complété par le nom du projet, que la page tient de l'installation
        self.assertRegex(html, r'<h1 class="brand"[^>]*><svg viewBox="0 0 32 32"')
        self.assertIn('<span id="projet"></span>', html)
        self.assertLess(max(map(len, html.splitlines())), 1000)  # une petite marque dessinée, pas un logo collé
        self.assertNotIn(reglages.PROJET, html)

    def test_aucun_compte_n_est_nomme_dans_la_page(self):
        """Les comptes sont ceux de l'installation : ni leur identifiant ni leur nom ne s'écrit dans un module ou une feuille."""
        for chemin in ECRITS:
            texte = lire(f"page/{chemin}")
            for compte in reglages.PROFILS:
                self.assertNotRegex(texte, rf"(?<=['\"`.#_-]){re.escape(compte)}\b", f"{chemin} : {compte}")
                self.assertNotIn(reglages.NOMS_COMPTES[compte], texte, chemin)

    def test_aucun_fichier_ne_depasse_600_lignes(self):
        for chemin in [*(f"page/{c}" for c in ECRITS), *(os.path.relpath(p, OUTIL) for p in glob.glob(f"{OUTIL}/tests/page_*.cjs")), "tests/test_page_modules.py"]:
            self.assertLessEqual(len(lire(chemin).splitlines()), 600, chemin)

    def test_le_module_du_depot_porte_les_reglages_des_tests(self):
        """Les parcours ci-dessous lisent ce fichier : il dit ce que dit `tests/config.toml`, l'installation du reste des tests."""
        self.assertEqual(lire("page/js/installation.js"), declaration.module_js())


@unittest.skipUnless(NODE, "node absent")
class Rendu(unittest.TestCase):
    """Le Markdown des messages : quelques formes deviennent des balises, tout le reste est échappé. Les textes, le HTML attendu
    et le contrôle de ce que le rendu a le droit d'écrire sont dans page_markdown.cjs."""

    @classmethod
    def setUpClass(cls):
        cls.vu = node("page_markdown.cjs", PAGE)

    def test_chaque_forme_rend_ce_qui_est_attendu(self):
        """L'italique, le barré, les listes emboîtées et numérotées ; ce qui n'est pas un accent (`nom_de_fichier`, `2*3*4`) intact."""
        self.assertEqual(self.vu["ecarts"], [])
        self.assertEqual(self.vu["sujets"], {"accents": 4, "intacts": 4, "listes": 5, "balises": 4, "liens": 4})

    def test_un_texte_fait_pour_percer_ne_fait_ecrire_que_les_balises_du_rendu(self):
        """Six cents textes tirés de morceaux hostiles : jamais une balise du message, un attribut de plus, un lien hors http(s)."""
        self.assertEqual(self.vu["temoins"], [])  # le contrôle voit chacune des fautes qu'il cherche
        self.assertEqual((self.vu["hostiles"]["textes"], self.vu["hostiles"]["fautes"]), (600, []))

    def test_une_ligne_faite_pour_couter_cher_ne_fige_pas_la_page(self):
        self.assertEqual((self.vu["longs"]["textes"], self.vu["longs"]["fautes"]), (8, []))
        self.assertLess(self.vu["longs"]["ms"], 20000)  # une seconde d'ordinaire ; des minutes sans les bornes du rendu


@unittest.skipUnless(NODE, "node absent")
class EnvoyerSansChanger(unittest.TestCase):
    """Le réglage d'un envoi à A est refusé, plusieurs secondes après : le bouton reprend CET envoi, quoi qu'on ait ouvert ou écrit."""

    def jouer(self, parcours):
        vu = node("page_envoi.cjs", PAGE, parcours)
        self.assertEqual(vu["envois"][0], [A, "Message de A", "sonnet"])
        return vu

    def test_le_message_refuse_part_sans_le_reglage(self):
        for parcours, message, reste in (("sur_place", "Message de A", ""), ("retouche", "Message de A, retouché", ""), ("rouverte", "Message de A", ""),
                                         ("autre_texte", "Message de A", "La suite, pas finie")):  # fmt: skip
            with self.subTest(parcours):
                vu = self.jouer(parcours)
                self.assertEqual((vu["envois"][1:], vu["saisie"]), ([[A, message, None]], reste))

    def test_une_autre_fiche_ouverte_n_a_pas_le_bouton(self):
        vu = self.jouer("autre_fiche")
        self.assertEqual((len(vu["envois"]), vu["saisie"], vu["bouton"]), (1, "Brouillon de B", False))
        self.assertIn("Export CSV", vu["erreur"])  # elle dit de quelle tâche elle parle


@unittest.skipUnless(NODE, "node absent")
class NouvelleTache(unittest.TestCase):
    """« + Tâche » : la même fiche et la même saisie qu'une conversation, sans jamais perdre ce qui est écrit."""

    CONSIGNE, JOINT = "Analyse ce journal d'erreurs.", "journal.log.gz"

    def jouer(self, parcours, garde=None):
        return node("page_tache.cjs", PAGE, parcours, *([json.dumps(garde)] if garde else []))

    def test_lancer_puis_lire_la_reponse_sans_quitter_la_fiche(self):
        vu = self.jouer("lancer")
        e = vu["etapes"]
        self.assertIn("Principalreste 69 %Secondreste 92 %", e["vide"]["onglets"])  # les comptes de l'installation, par leur nom
        self.assertEqual((e["vide"]["reglage"], e["vide"]["titre"]), (["opus", "xhigh"], ""))
        self.assertEqual((e["pret"]["reglage"], e["pret"]["jointes"]), (["sonnet", "medium"], [self.JOINT]))  # chaque compte son réglage
        self.assertEqual(vu["rangees"], [["~", self.JOINT]])
        self.assertEqual({k: v for k, v in vu["lancees"][0].items() if k not in ("cle", "brouillon")}, {"consigne": self.CONSIGNE, "compte": "second", "titre": "", "modele": "sonnet", "effort": "medium", "fichiers": ["0000000000000001.gz"]})
        self.assertIn(self.CONSIGNE, e["parti"]["corps"])  # affiché avant toute réponse du service
        self.assertEqual((e["parti"]["envoyer"], e["parti"]["saisie"]), (False, ""))
        self.assertEqual((e["demarre"]["titre"], e["demarre"]["envoyer"]), ("Analyse ce journal", False))
        self.assertTrue(e["demarre"]["compte"].startswith("Second"))
        self.assertRegex(e["demarre"]["corps"], f"{self.JOINT} ?3,0 Mo{re.escape(self.CONSIGNE)}Démarrage · dépendances")
        self.assertEqual((e["repond"]["titre"], e["repond"]["envoyer"], e["repond"]["onglets"]), ("Journal d'erreurs lu", True, "ConversationDétails"))
        self.assertEqual(e["repond"]["corps"].count(self.CONSIGNE), 1)
        self.assertIn("Je regarde.", e["repond"]["corps"])
        self.assertEqual((e["repond"]["lien"], e["repond"]["telecharge"]), ("/__versions/jointe/analyse/0000000000000001.gz", self.JOINT))
        self.assertEqual((e["suivante"]["saisie"], e["suivante"]["jointes"], e["suivante"]["reglage"]), ("", [], ["opus", "medium"]))  # Second retenu, son réglage d'habitude
        self.assertEqual((vu["stocke"]["local"].get("atboard-versions-brouillons", "{}"), vu["stocke"]["local"]["atboard-versions-departs"], e["suivante"]["liste"]), ("{}", "[]", []))

    def test_chaque_compte_dit_ce_qui_lui_reste(self):
        self.assertEqual(self.jouer("reste")["etapes"], {
            "semaine": ["reste 22\u202f%", ""], "cinq_heures": ["reste 8\u202f% · 5 h", "wait"], "orange": ["reste 20\u202f%", "wait"], "rouge": ["reste 5\u202f% · 5 h", "ko"],
            "epuise": ["reste 0\u202f%", "ko"], "neuf": ["reste 100\u202f%", ""], "vieux": ["reste 60\u202f%", "vieux"], "sans_limite": None, "inconnu": None})  # fmt: skip

    def test_un_refus_garde_le_texte_et_les_fichiers(self):
        vu = self.jouer("refusee")
        for etape, raison in (("refus", "refusé par la machine"), ("sans_reseau", "service injoignable")):
            e = vu["etapes"][etape]
            self.assertEqual((e["erreur"], e["saisie"], e["jointes"], e["titre"], e["envoyer"]), (f"Tâche pas lancée : {raison}", self.CONSIGNE, [self.JOINT], "Journal", True))
        cles = [x["cle"] for x in vu["lancees"]]
        self.assertEqual((len(cles), len(set(cles[:3])), cles[3] in cles[:3]), (4, 1, False))  # le même envoi garde sa clé, un texte retouché en a une autre

    def test_un_depart_manque_rend_tout(self):
        e = self.jouer("manquee")["etapes"]["echec"]
        self.assertEqual((e["erreur"], e["saisie"], e["jointes"], e["titre"]), ("Tâche pas lancée : la session s'est arrêtée", self.CONSIGNE, [self.JOINT], ""))
        vu = self.jouer("arretee")
        e = vu["etapes"]["echec"]
        entier = f"{self.CONSIGNE}\n\nEt aussi la mémoire."  # la suite, déjà commencée, ne prend pas la place de la consigne
        self.assertEqual((e["erreur"], e["saisie"], e["jointes"], e["titre"]), ("Pas démarrée : session fermée", entier, [self.JOINT], "Analyse ce journal"))
        self.assertEqual([(x["tache"], x["message"], x["fichiers"]) for x in vu["ecrites"]], [("analyse", entier, ["0000000000000001.gz"])])  # rouvre SA session
        self.assertEqual(vu["stocke"]["local"]["atboard-versions-departs"], "[]")
        rouverte = self.jouer("rouvrir_arretee", vu["etapes"]["garde"])  # la page rechargée avant de l'avoir renvoyée
        self.assertEqual((rouverte["etapes"]["rouverte"]["saisie"], rouverte["etapes"]["rouverte"]["jointes"]), (self.CONSIGNE, [self.JOINT]))
        self.assertEqual((len(rouverte["ecrites"]), rouverte["stocke"]["local"]["atboard-versions-departs"]), (1, "[]"))

    def test_un_second_echec_rend_encore_la_consigne(self):
        vu, entier = self.jouer("arretee_deux_fois"), f"{self.CONSIGNE}\n\nEt aussi la mémoire."
        e = vu["etapes"]
        self.assertEqual((e["recommence"]["saisie"], e["recommence"]["envoyer"], "Démarrage · session" in e["recommence"]["corps"]), ("", False, True))
        self.assertEqual((e["encore"]["erreur"], e["encore"]["saisie"], e["encore"]["jointes"]), ("Pas démarrée : refermée", entier, [self.JOINT]))
        rouverte = self.jouer("rouvrir_arretee", e["garde"])["etapes"]["rouverte"]
        self.assertEqual((rouverte["saisie"], rouverte["jointes"]), (entier, [self.JOINT]))

    def test_un_lancement_arrive_sans_reponse_se_suit(self):
        vu = self.jouer("perdue")
        self.assertEqual((vu["etapes"]["suivie"]["titre"], vu["etapes"]["suivie"]["erreur"], len(vu["lancees"])), ("Analyse ce journal", "", 1))
        self.assertIn(f"{self.CONSIGNE}Démarrage · session", vu["etapes"]["suivie"]["corps"])
        self.assertEqual(vu["stocke"]["serveur"], {})  # il ne revient pas dans la liste

    def test_annuler_une_suppression_garde_la_cle(self):
        cles = [x["cle"] for x in self.jouer("annuler_perdue")["lancees"]]
        self.assertEqual((len(cles), len(set(cles))), (2, 1))

    def test_un_journal_sans_message_n_est_pas_un_depart_reussi(self):
        e = self.jouer("muette")["etapes"]
        self.assertEqual((e["muette"]["envoyer"], self.CONSIGNE in e["muette"]["corps"]), (False, True))
        self.assertEqual((e["echec"]["saisie"], e["echec"]["envoyer"]), (self.CONSIGNE, True))

    def test_le_lancement_dit_la_version_qu_il_emporte(self):
        vu = self.jouer("version")
        self.assertEqual((vu["etapes"]["attend"], re.sub(r"^[0-9a-f]{16}", "id", vu["lancees"][0]["brouillon"])), (0, "id:1"))

    def test_renvoyer_apres_une_coupure_garde_la_cle(self):
        avant = self.jouer("renvoi")
        for garde in (avant["stocke"], {"serveur": avant["stocke"]["serveur"]}):  # la page rechargée ; un autre appareil
            self.assertEqual(self.jouer("renvoi", garde)["lancees"][0]["cle"], avant["lancees"][0]["cle"])

    def test_un_brouillon_retouche_survit_a_l_envoi_de_sa_premiere_version(self):
        vu = self.jouer("retouche_apres")
        self.assertEqual((len(vu["ecrites"]), vu["etapes"]["reste"]), (1, [vu["ecrites"][0]["message"] + " Ni sur la tablette."]))

    def test_un_depart_manque_fiche_fermee_revient_dans_la_liste(self):
        e = self.jouer("fermee")["etapes"]["echec"]
        self.assertEqual((e["saisie"], e["liste"]), ("Autre chose.", [[self.CONSIGNE, "Principal · 1 fichier"]]))  # deux textes ne se mélangent pas
        self.assertIn("coupée", e["erreur"])

    def test_le_brouillon_se_retrouve_ici_et_ailleurs(self):
        avant = self.jouer("brouillon")
        self.assertEqual(avant["stocke"]["local"]["atboard-versions-brouillons"], "{}")  # confirmé par le service : plus rien à garder ici
        ailleurs = self.jouer("brouillon", {"serveur": avant["stocke"]["serveur"]})
        for e in (avant["etapes"], ailleurs["etapes"]):
            self.assertEqual((e["neuf"]["saisie"], e["neuf"]["jointes"], e["neuf"]["liste"]), ("", [], [["Journal", "Second · 1 fichier"]]))  # toujours vide, la liste au-dessus
            self.assertEqual((e["repris"]["saisie"], e["repris"]["titre"], e["repris"]["jointes"], e["repris"]["reglage"]), (self.CONSIGNE, "Journal", [self.JOINT], ["opus", "max"]))

    def test_hors_ligne_rien_ne_se_perd(self):
        avant = self.jouer("hors_ligne")["stocke"]
        self.assertEqual(avant["serveur"], {})
        apres = self.jouer("hors_ligne", {"local": avant["local"]})["stocke"]  # la page rouverte, le réseau revenu
        self.assertEqual(([x["texte"] for x in apres["serveur"].values()], apres["local"]["atboard-versions-brouillons"]), ([self.CONSIGNE], "{}"))

    UN = {"a" * 16: {"id": "a" * 16, "version": 1, "maj": 1, "texte": "Premier jet.", "titre": "", "compte": "second", "reglages": {}, "fichiers": []}}

    def test_deux_appareils_gardent_les_deux_textes(self):
        e = self.jouer("deux_appareils", {"serveur": self.UN})["etapes"]
        self.assertEqual((e["conflit"]["saisie"], [x[0] for x in e["conflit"]["liste"]]), ("Écrit sur le téléphone.", ["Écrit sur l'ordinateur."]))
        self.assertIn("les deux textes sont gardés", e["conflit"]["toast"])
        self.assertEqual(e["textes"], ["Écrit sur l'ordinateur.", "Écrit sur le téléphone."])

    def test_supprimer_s_annule(self):
        e = self.jouer("supprimer", {"serveur": self.UN})["etapes"]
        self.assertEqual((e["supprime"]["liste"], e["supprime"]["reste"], e["supprime"]["toast"]), ([], 0, "Brouillon suppriméAnnuler"))
        self.assertEqual((e["annule"]["liste"], e["annule"]["reste"]), ([["Premier jet.", "Second"]], [["Premier jet.", "", "second", 0]]))

    def test_un_sujet_deja_en_cours_se_confie_a_sa_tache(self):
        vu = self.jouer("confier")
        e, texte = vu["etapes"], "L'export CSV de la liste oublie les filtres en cours sur mon téléphone."
        self.assertEqual((e["proche"]["sujet"], e["proche"]["envoyer"], e["proche"]["reste"]), ("Écrire à la tâcheExport CSV de la liste×", True, 1))
        self.assertEqual((e["confie"]["titre"], e["confie"]["saisie"], e["confie"]["jointes"], e["confie"]["reste"]), ("Export CSV de la liste", texte, [self.JOINT], 1))
        self.assertEqual([(x["tache"], x["message"], x["fichiers"]) for x in vu["ecrites"]], [(A, texte, ["0000000000000001.gz"])])
        self.assertEqual((e["envoye"]["reste"], vu["lancees"]), (0, []))  # le brouillon n'a plus lieu d'être ; aucune tâche de plus
        self.assertEqual([x["sujet"] is None for x in self.jouer("ecarter")["etapes"].values()], [False, True])

    def test_les_departs_rapides(self):
        vu = self.jouer("departs")
        e = vu["etapes"]
        self.assertEqual((e["seul"]["departs"], e["seul"]["curseur"], e["vide"]["erreur"]), (["Plan d'abord"], 0, "Consigne vide"))
        self.assertTrue(e["seul"]["saisie"].startswith("\n\nAvant d'écrire du code"))
        self.assertEqual(e["autre"]["departs"], ["Enquête"])  # un seul à la fois
        self.assertTrue(e["autre"]["saisie"].startswith("Corrige le tri\n\nEnquête seulement"))
        self.assertEqual((e["retire"]["saisie"], e["retire"]["departs"]), ("Corrige le tri", []))
        self.assertRegex(vu["lancees"][0]["consigne"], r"^Corrige le tri\s+Et l'export\.\n\nCe sont de petites retouches : [^\n]+$")

    def test_recharger_pendant_le_depart(self):
        garde = self.jouer("recharger")["stocke"]
        self.assertEqual(garde["local"].get("atboard-versions-brouillons", "{}"), "{}")
        e = self.jouer("recharger", garde)["etapes"]
        self.assertIn("coupée", e["toast"])
        self.assertEqual((e["rouvert"]["saisie"], e["rouvert"]["jointes"]), (self.CONSIGNE, [self.JOINT]))

    def test_les_fichiers_refuses_le_disent(self):
        e = self.jouer("refus_fichiers")["etapes"]
        self.assertEqual((e["refuse"]["erreur"], e["refuse"]["jointes"]), ("« film.mov » pas joint : image, PDF, texte seulement", []))
        self.assertEqual((e["cinq"]["erreur"], e["cinq"]["jointes"]), ("4 fichiers au plus par message", ["a.gz", "b.gz", "c.gz", "d.gz"]))
        self.assertEqual(e["retire"]["jointes"], ["b.gz", "c.gz", "d.gz"])
        self.assertEqual((e["court"]["erreur"], e["court"]["saisie"]), ("Consigne trop courte", "court"))


@unittest.skipUnless(NODE, "node absent")
class Demandes(unittest.TestCase):
    """Une question ou une autorisation de Claude Code : ce qui part vise la demande affichée, et elle seule."""

    VISEE = {"tache": B, "id": f"{2:016x}", "empreinte": f"{2:064x}"}

    def jouer(self, parcours):
        return node("page_demande.cjs", PAGE, parcours)

    def test_la_carte_nomme_ce_qui_est_attendu_et_n_autorise_rien(self):
        vu = self.jouer("cartes")
        self.assertRegex(vu["cartes"][0], "^Question ?Où ranger")
        self.assertRegex(vu["cartes"][1], "^Autorisation · Commande ?set -euo")
        self.assertEqual((vu["boutons"], vu["rapides"], vu["envois"]), (["Lire la demande", "Répondre", "Lire la demande"], False, []))

    def test_repondre_a_deux_questions(self):
        vu = self.jouer("question")
        self.assertEqual((vu["etats"], vu["coches"]), ([True, True, False], 3))
        self.assertEqual(vu["envois"], [{"tache": A, "id": f"{1:016x}", "empreinte": f"{1:064x}", "reponses": [{"choix": [1], "autre": ""}, {"choix": [0, 2], "autre": ""}]}])
        self.assertEqual((vu["fin"]["demande"], vu["fin"]["toast"]), (None, "Réponse envoyée"))

    def test_la_reponse_libre(self):
        vu = self.jouer("libre")
        self.assertEqual((vu["choisi"], vu["vide"]), ("autre", True))
        self.assertEqual(vu["envois"][0]["reponses"], [{"choix": [], "autre": "Les deux, au choix"}, {"choix": [], "autre": "La borne"}])

    def test_autoriser_une_commande_lue_en_entier(self):
        vu = self.jouer("autoriser")
        for morceau in ("set -euo pipefail", "rm -rf /tmp/tri-main", "tail -n 20", "timeout600000", "15 lignes"):
            self.assertIn(morceau, vu["lu"])
        self.assertLess(vu["lu"].index("timeout"), vu["lu"].index("Autoriser une fois"))  # les boutons après tout le contenu
        self.assertNotIn("toujours", vu["lu"].lower())
        self.assertEqual((vu["envois"], vu["fin"]["demande"], vu["fin"]["toast"]), ([{**self.VISEE, "decision": "oui", "mot": "vas-y"}], None, "Autorisé"))

    def test_refuser_une_modification(self):
        vu = self.jouer("refuser")
        self.assertRegex(vu["lu"], r"Modifier un fichier · Edit.*recherche\.conf.*−delai = 0\.2\+delai = 0\.35")
        self.assertEqual((vu["envois"][0]["tache"], vu["envois"][0]["decision"], vu["fin"]["toast"]), (C, "non", "Refusé"))

    def test_une_demande_apparue_sous_le_doigt_n_est_pas_autorisee(self):
        self.assertEqual(self.jouer("sous_le_doigt")["envois"], [])
        vu = self.jouer("changee")
        self.assertEqual(vu["envois"], [{**self.VISEE, "decision": "oui", "mot": ""}])
        self.assertIn("autre commande", vu["fin"]["demande"])

    def test_trop_tard_le_dit(self):
        vu = self.jouer("trop_tard")
        self.assertEqual((vu["fin"]["erreur"], vu["fin"]["demande"]), ("Déjà répondue ailleurs, rien n'a été changé", None))

    def test_un_mot_qui_n_est_pas_parti_revient_dans_la_saisie(self):
        self.assertEqual(self.jouer("mot_perdu")["fin"]["saisie"], "vas-y\nma suite")

    def test_ce_qui_ne_se_repond_pas_d_ici_mene_a_l_app(self):
        vu = self.jouer("app")
        self.assertEqual((vu["lien"], vu["decide"]), ("https://claude.ai/code/session_test", False))
        self.assertIn("rm -rf /tmp/tri-main", vu["fin"]["demande"])

    def test_deux_demandes_de_l_app_ne_se_melangent_pas(self):
        vu = self.jouer("sans_crochet")
        self.assertRegex(vu["premiere"], "^Autorisation")
        self.assertRegex(vu["fin"]["demande"], "^QuestionOù ranger.*Sous le bouton.*Tablette.*Répondre dans l'app Claude$")
        self.assertEqual(vu["champs"], 0)

    def test_un_caractere_cache_se_voit(self):
        self.assertEqual(self.jouer("franc")["html"], 'echo a<i class="cache">U+202E</i>&lt;b&gt;x&lt;/b&gt;<i class="cache">U+200B</i>')


@unittest.skipUnless(NODE, "node absent")
class Activite(unittest.TestCase):
    """Ce que fait l'agent, et le bouton qui l'arrête : jamais par mégarde."""

    def jouer(self, parcours):
        return node("page_activite.cjs", PAGE, parcours)

    def test_ce_qui_travaille_en_ce_moment(self):
        vu = self.jouer("vivant")
        self.assertEqual(vu["carte"], ["2 sous-agents"])
        self.assertRegex(vu["travail"], "^Vérifier le tri sur les trois jeux ?6 actions · depuis")
        self.assertEqual(len(vu["vifs"]), 3)
        self.assertRegex(vu["vifs"][0], "^Chercher où l'ordre est gardé ?Lire un fichier · tri.ts · ")
        self.assertRegex(vu["vifs"][2], "^Attendre la CI de la PR ?En arrière-plan · ")
        self.assertEqual(vu["finis"], ["Lister les écrans qui montrent l'ordrefini"])
        self.assertRegex(vu["reponse"], "^Quand la liste se trie-t-elle.*Seulement au second clic.*Téléphone, Tablette$")
        self.assertEqual((vu["actions"][0], len(vu["actions"]), vu["ouverte"]), ("Écrire la correction du rechargement", 6, True))
        self.assertGreater(len(vu["appels"]), 1)  # ouverte, elle se relit
        self.assertEqual({a[1] for a in vu["appels"]}, {f"{B}/fin"})

    def test_lire_un_sous_agent_puis_revenir(self):
        vu = self.jouer("sous_agent")
        self.assertRegex(vu["tete"], "^Chercher où l'ordre est gardé ?Explore · au travail")
        self.assertRegex(vu["consigne"], "^Trouve chaque endroit")
        self.assertRegex(vu["travail"], "^Lire un fichier · tri.ts")
        self.assertTrue(vu["efface"])  # la saisie est celle de l'agent : elle s'efface
        self.assertEqual(vu["retour"], [None, False, True])

    def test_envoyer_devient_arreter_quand_rien_n_est_ecrit(self):
        self.assertEqual(self.jouer("bouton")["etats"], ["Arrêter", "Envoyer", "Arrêter", "Envoyer", "Envoyer"])

    def test_arreter(self):
        vu = self.jouer("arreter")
        self.assertEqual((vu["appels"], vu["toast"], vu["apres"]), ([["interrompre", {"tache": B}]], "Arrêté", "Envoyer"))
        self.assertEqual(self.jouer("refus")["erreur"], "Pas arrêté : l'agent ne travaille plus")

    def test_ni_un_double_toucher_ni_entree_n_arretent(self):
        self.assertEqual((self.jouer("double_toucher")["appels"], self.jouer("entree")["appels"]), ([], []))

    def test_un_point_cite_seul_revient_aussi(self):
        vu = self.jouer("cite")
        self.assertEqual((vu["avant"], vu["pendant"], vu["apres"], vu["saisie"]), (["L'ordre saute"], [], ["L'ordre saute"], ""))

    def test_une_session_reprise_a_l_instant_s_arrete(self):
        self.assertEqual(self.jouer("reprise")["etats"], ["Arrêter"])

    def test_une_reponse_tardive_ne_remplace_pas_un_autre_onglet(self):
        vu = self.jouer("autre_onglet")
        self.assertEqual((vu["details"], vu["pied"], vu["encore"]), (True, "", True))

    def test_un_message_arrete_avant_d_etre_lu_revient(self):
        vu = self.jouer("rendu")
        self.assertEqual([a[0] for a in vu["appels"]], ["ecrire", "interrompre"])
        self.assertEqual((vu["saisie"], vu["apres"], vu["toast"]), ("Plus vite encore", "Envoyer", "Arrêté, ton message est revenu"))


def _compte(nom, abonnement, modeles, effort, capacite):
    return {"nom": nom, "abonnement": abonnement, "modeles": modeles, "defaut": {"modele": modeles[0], "effort": effort}, "capacite": capacite}


@unittest.skipUnless(NODE, "node absent")
class Installation(unittest.TestCase):
    """Ce que la page montre dépend de l'installation (js/installation.js), jamais d'un nom ou d'une adresse écrits dans la page.
    Sans réglage : celle des tests (deux comptes et Codex, une app, ni aperçu ni images, l'outil suivi, des PR étiquetées)."""

    TROIS = {"comptes": {"principal": _compte("Principal", "Claude Max", ["opus"], "high", 4), "renfort": _compte("Renfort", "Claude Team", ["sonnet", "haiku"], "medium", 3),
                         "second": _compte("Second", "Claude Pro", ["opus"], "medium", 2)},
             "compte_defaut": "renfort", "relecteurs": {"codex": "Codex", "principal": "Principal", "renfort": "Renfort", "second": "Second"}}  # fmt: skip
    SEUL = {"projet": "Mon appli", "comptes": {"solo": _compte("Solo", "Claude Max", ["haiku", "opus"], "low", 3)}, "compte_defaut": "solo",
            "codex": {"actif": False, "abonnement": ""}, "relecteurs": {"solo": "Solo"}}  # fmt: skip
    vus = {}

    def voir(self, reglage=None, parcours="portrait", code=200):
        cle = (parcours, json.dumps(reglage or {}, sort_keys=True), code)
        if cle not in self.vus:  # le même portrait sert à plusieurs tests
            self.vus[cle] = node("page_installation.cjs", PAGE, parcours, cle[1], str(code))
        return self.vus[cle]

    def test_l_onglet_et_l_en_tete_portent_le_nom_du_projet(self):
        self.assertEqual((self.voir()["titre"], self.voir()["marque"]), ("atboard · Projet", ["DEV Projet", "DEV.Projet"]))
        self.assertEqual((self.voir(self.SEUL)["titre"], self.voir(self.SEUL)["marque"]), ("atboard · Mon appli", ["DEV Mon appli", "DEV.Mon appli"]))
        self.assertEqual((self.voir({"projet": ""})["titre"], self.voir({"projet": ""})["marque"]), ("atboard", ["DEV", "DEV"]))

    def test_les_comptes_sont_ceux_de_l_installation_dans_son_ordre(self):
        deux, trois = self.voir(), self.voir(self.TROIS)
        self.assertEqual(deux["carres"], [["principal", "Principal", "c1"], ["second", "Second", "c2"], ["codex", "Codex", "codex"], ["", None, ""]])  # le dernier : la machine
        self.assertEqual((deux["neuve"]["comptes"], deux["neuve"]["reglage"]), ([["principal", "Principal", "true"], ["second", "Second", "false"]], ["opus", "xhigh"]))
        self.assertEqual((deux["neuve"]["modeles"], deux["neuve"]["efforts"]), (["fable", "opus", "sonnet", "haiku"], [["low", "Faible"], ["medium", "Moyenne"], ["high", "Élevée"], ["xhigh", "Très élevée"], ["max", "Max"]]))
        self.assertEqual(deux["relire"], [["codex", "Codex"], ["principal", "Principal"], ["second", "Second"]])
        # Un troisième compte, rangé entre les deux, et pris par défaut : la teinte suit le RANG, pas le nom.
        self.assertEqual(trois["carres"], [["principal", "Principal", "c1"], ["renfort", "Renfort", "c2 eteinte"], ["second", "Second", "c3"], ["codex", "Codex", "codex"], ["", None, ""]])
        self.assertEqual((deux["colonnes"], trois["colonnes"]), ("4", "3"))  # cinq carrés : deux rangées, trois puis deux
        self.assertEqual(trois["neuve"], {**deux["neuve"], "comptes": [["principal", "Principal", "false"], ["renfort", "Renfort", "true"], ["second", "Second", "false"]],
                                          "reglage": ["sonnet", "medium"], "modeles": ["sonnet", "haiku"]})  # fmt: skip
        self.assertEqual(trois["relire"], [["codex", "Codex"], ["principal", "Principal"], ["renfort", "Renfort"], ["second", "Second"]])
        self.assertEqual([(c["compte"], c["teinte"]) for c in trois["cartes"].values()], [("Second", "c3"), ("Codex", "codex"), ("Principal", "c1")])

    def test_un_seul_compte_ne_se_choisit_pas_et_codex_eteint_ne_se_montre_pas(self):
        seul = self.voir(self.SEUL)
        self.assertEqual((seul["carres"], seul["colonnes"]), ([["solo", "Solo", "c1 eteinte"], ["", None, ""]], "2"))
        self.assertEqual((seul["neuve"]["comptes"], seul["neuve"]["reglage"], seul["neuve"]["modeles"]), ([], ["haiku", "low"], ["haiku", "opus"]))
        self.assertEqual((seul["relire"], [c["compte"] for c in seul["cartes"].values()]), ([["solo", "Solo"]], ["Solo", "Solo"]))

    def test_sans_app_rien_ne_propose_de_l_ouvrir(self):
        self.assertEqual(self.voir()["main"], [["Ouvrir", "https://dev.example.org:8443/__vue/main"]])
        for reglage in ({"app": ""}, {"app": "", "modules": {"apercu": True}}):  # un aperçu sans app où le montrer n'en est pas un
            sans = self.voir(reglage)
            self.assertEqual(sans["main"], [])
            self.assertEqual([c for c in sans["cartes"].values() if "Voir" in c["boutons"] or any("Aperçu" in e for e in c["etapes"])], [])

    def test_l_apercu_ne_se_montre_que_s_il_est_branche(self):
        sans, avec = self.voir(), self.voir({"modules": {"apercu": True}})
        self.assertEqual(sans["cartes"][f"tache/{B}"], {"compte": "Second", "teinte": "c2", "etapes": ["CIRéussie", "Relecture3 points", "FusionPrête"], "puces": ["Agent disponible", "Risque moyen"], "boutons": ["Fusionner", "Corriger · 3"]})
        # Rien de l'aperçu dans la fusion non plus, et rien à attester : le service n'exige un rendu regardé que s'il sait en servir un.
        self.assertEqual((sans["fusion"]["lignes"], sans["fusion"]["boutons"], sans["fusion"]["atteste"]["regarde"]), (["CI✓", "Relectureversion précédente", "Risque moyen6 fichiers"], ["Fusionner"], ""))
        self.assertEqual(avec["cartes"][f"tache/{B}"]["etapes"], ["CIRéussie", "Relecture3 points", "AperçuÀ regarder", "FusionAprès aperçu"])
        self.assertEqual([c["boutons"][-1] for c in avec["cartes"].values()], ["Voir", "Voir", "Voir"])
        self.assertEqual((avec["fusion"]["lignes"][2], avec["fusion"]["boutons"], avec["fusion"]["atteste"]), ("Aperçu ouvert—", ["Voir d'abord"], None))  # pas de bouton pour fusionner

    def test_les_images_ne_se_montrent_que_si_elles_sont_branchees(self):
        """La tâche A porte trois vues dans les données : sans le module, ni onglet ni planche."""
        self.assertEqual(self.voir()["onglets"], ["conversation", "details"])
        self.assertEqual(self.voir({"modules": {"captures": True}})["onglets"], ["conversation", "images", "details"])

    def test_la_carte_de_l_outil_ne_se_montre_que_s_il_s_installe_d_ici(self):
        self.assertRegex(self.voir()["outil"], "^atboard ?Version du 19 déc., 14:59 en service ?Fusionnée, pas encore installée.*Installer$")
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

    def test_les_cartes_et_les_comptes_devant_un_apercu(self):
        """Le parcours que lit aussi test_jetons.py : il tourne, dans une installation qui sert un aperçu."""
        vu = node("page_comptes.cjs", PAGE)
        self.assertEqual({*vu}, {"cartes", "comptes", "replie", "etats", "relais", "confie", "passees", "fusion", "rythmes", "couts"})
        self.assertEqual([c[0] for c in vu["cartes"]], ["Second", "Codex", "Principal"])
        self.assertEqual(vu["etats"]["prete"]["etapes"], ["CIRéussie", "RelectureFacultative", "AperçuOuvert", "FusionPrête"])


@unittest.skipUnless(NODE, "node absent")
class SujetProche(unittest.TestCase):
    """Des titres de tâches et un historique inventés, face à des demandes inventées (sujets.json) : ce qui doit se reconnaître, ce
    que le calcul manque et qu'on accepte, ce qui n'a rien à voir (dont un sujet dit trop tard dans un long texte)."""

    def test_se_taire_plutot_que_se_tromper(self):
        sujets = json.loads(lire("tests/sujets.json"))
        self.assertEqual(node("page_sujets.cjs", PAGE), {**dict(sujets["proches"]), **dict.fromkeys(sujets["manques"] + sujets["etrangers"])})
        self.assertGreater(min(len(sujets["proches"]), len(sujets["etrangers"])), 8)


class Service(unittest.TestCase):
    def test_servis_tels_quels_et_gardes_tant_qu_ils_ne_changent_pas(self):
        html, (empreinte, fichiers) = page.accueil().decode(), page.contenu()
        self.assertEqual({*fichiers}, {*(f"js/{m}" for m in MODULES), *(f"styles/{s}" for s in STYLES)})
        adresses = re.findall(rf'="({page.ROUTE}[^"]+)"', html)
        self.assertEqual(len(adresses), len(fichiers))
        for adresse in adresses:
            corps, genre, garde = page.fichier(adresse)
            chemin = adresse.split(empreinte + "/", 1)[1]  # un seul n'est pas le fichier du dépôt : ce que dit l'installation
            self.assertEqual(corps.decode(), declaration.module_js() if chemin == page.INSTALLATION else lire("page/" + chemin), chemin)
            self.assertIn("javascript" if adresse.endswith(".js") else "css", genre)
            self.assertIn("immutable", garde)
        self.assertEqual(page.fichier(f"{page.ROUTE}{'0' * 12}/js/main.js")[2], "no-store")  # une page d'avant l'installation

    def test_rien_d_autre_ne_sort_par_la(self):
        empreinte = page.contenu()[0]
        for chemin in ("index.html", "js/../index.html", "js/../../bin/atboard", "js/../../tests/config.toml", "js/", "js/absent.js", "styles/main.js/x"):
            self.assertIsNone(page.fichier(f"{page.ROUTE}{empreinte}/{chemin}"), chemin)

    def test_une_retouche_se_voit_et_l_adresse_de_l_app_vient_de_l_installation(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(PAGE, f"{tmp}/page")
            with mock.patch.object(page, "DOSSIER", f"{tmp}/page"), mock.patch.object(reglages, "APP_SERVIE", "https://dev.example.org:9474"), \
                    mock.patch.dict(page._lue, signature=None):  # fmt: skip
                avant, fichiers = page.contenu()
                self.assertIn(b'"app": "https://dev.example.org:9474"', fichiers[page.INSTALLATION])  # à l'essai, l'app est à son port
                self.assertEqual([chemin for chemin, corps in fichiers.items() if chemin != page.INSTALLATION and b"example.org" in corps], [])
                with open(f"{tmp}/page/styles/base.css", "a") as f:
                    f.write("body{}")
                os.utime(f"{tmp}/page/styles/base.css", ns=(1, 1))
                self.assertNotEqual(page.contenu()[0], avant)


if __name__ == "__main__":
    unittest.main()
