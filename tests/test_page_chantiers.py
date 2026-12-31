"""Dans la page : les chantiers, les discussions en lecture seule, et « Transformer en tâche », qui n'envoie rien.

    python3 -m unittest tests.test_page_chantiers
"""

import unittest
from concurrent.futures import ThreadPoolExecutor

from tests import NODE
from tests.test_page_modules import PAGE, A, node

PARCOURS = ("rien", "autre", "liste", "chantier", "depuis", "nommer", "details", "discuter", "impossible", "discussion", "toute", "message", "archivee", "longue", "tout", "suite", "sous", "sait", "explorateur")
VIENT = {"genre": "ref", "texte": "Vient de la discussion « Le bon index »"}


@unittest.skipUnless(NODE, "node absent")
class Chantiers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with ThreadPoolExecutor(3) as pool:  # chacun ouvre la page entière : à la suite, une minute
            cls.vus = dict(zip(PARCOURS, pool.map(lambda x: node("page_chantiers.cjs", PAGE, x), PARCOURS), strict=True))

    def envoi(self, parcours, route):
        return next(corps for r, corps in self.vus[parcours]["envois"] if r == route)

    def test_sans_chantier_ni_discussion_rien_ne_change(self):
        vu = self.vus["rien"]
        self.assertFalse(any(x.startswith(("Chantiers", "Discussions")) for x in vu["titres"]))
        self.assertEqual((vu["quick"][0][:2], vu["quick"][1]), (["Discuter", "Plan d'abord"], ["Sans chantier", "Nouveau chantier…"]))
        self.assertFalse({"chantier", "discuter", "points"} & set(self.envoi("rien", "tache")))

    def test_un_autre_compte_n_en_voit_rien(self):
        vu = self.vus["autre"]
        self.assertFalse(any(x.startswith(("Chantiers", "Discussions")) for x in vu["titres"]))
        self.assertEqual(vu["boutons"], [])

    def test_la_liste_sous_les_taches(self):
        vu = self.vus["liste"]
        self.assertEqual([x for x in vu["titres"] if x.startswith(("Chantiers", "Discussions"))], ["Discussions 1", "Chantiers 1"])
        self.assertTrue(vu["lignes"][0].startswith("Le bon index"), vu["lignes"])
        self.assertIn("Refonte de la recherche2 en cours · 1 finie", vu["lignes"])
        self.assertEqual((vu["ranges"], vu["cartes"]), (["Chantiers rangés (1)"], ["Refonte de la recherche"]))

    def test_un_chantier_sa_fiche_ses_taches_et_ce_qui_y_remonte(self):
        vu = self.vus["chantier"]
        self.assertEqual((vu["titre"], vu["gras"], len(vu["points"])), ("Refonte de la recherche", False, 1))
        self.assertIn("En cours", vu["taches"][0])
        self.assertRegex(vu["taches"][1], r"^Le panneau des filtresFinie .* · PR #42$")
        self.assertEqual((len(vu["laisse"]), vu["garde"]), (1, [[], 2]))
        self.assertEqual(self.envoi("chantier", "chantiers/remonter"), {"id": "recherche", "tache": "panneau-filtres", "ref": "R1"})
        self.assertEqual(vu["genre"], "objectif")  # le premier point d'un chantier qui n'en a pas
        self.assertEqual(self.envoi("chantier", "chantiers/ajouter"), {"id": "recherche", "ref": "", "genre": "objectif", "texte": "Trouver en une frappe"})
        self.assertEqual((vu["renomme"], vu["range"]), ("La recherche", ["Chantier · rangé", False]))

    def test_une_tache_neuve_part_avec_son_chantier(self):
        self.assertEqual(self.vus["depuis"]["saisie"], {"texte": "", "chantier": "refonte de la recherche", "discuter": False, "points": []})
        self.assertEqual(self.envoi("depuis", "tache")["chantier"], "refonte de la recherche")
        vu = self.vus["nommer"]
        self.assertEqual((vu["champ"], vu["choisi"], vu["avant"]), (True, "Nouvel objectif", 0))  # rien n'est créé avant l'envoi
        self.assertEqual((vu["saisie"]["texte"], self.envoi("nommer", "tache")["chantier"]), ("Corrige le tri de la liste", "Nouvel objectif"))

    def test_une_tache_en_route_change_de_chantier(self):
        vu = self.vus["details"]
        self.assertEqual((vu["avant"], vu["apres"], vu["sans"]), ("refonte de la recherche", "Nouvel objectif", ["", False]))
        self.assertEqual([x for x in vu["envois"] if x[0].startswith("chantiers")], [["chantiers/creer", {"nom": "Nouvel objectif"}], ["chantiers/rattacher", {"id": "neuf", "tache": A}], ["chantiers/rattacher", {"id": "", "tache": A}]])

    def test_discuter_dit_ce_que_vaut_la_lecture_seule(self):
        vu = self.vus["discuter"]
        self.assertEqual((vu["plan"], vu["titre"], vu["texte"], vu["departs"]), (True, "Nouvelle discussion", "Faut-il un index ?", 0))
        self.assertEqual(vu["lecture"], "Lecture seule : Claude Code n'a ici que des outils de lecture.")
        self.assertIn("d'après sa documentation ; Atboard ne l'a pas encore vérifié", vu["annoncee"][0])
        self.assertTrue(vu["annoncee"][1])
        self.assertTrue(self.envoi("discuter", "tache")["discuter"])
        self.assertEqual(vu["partie"], ["discussion/neuve", "Ouverture"])

    def test_un_compte_qu_on_ne_sait_pas_tenir_ne_part_pas(self):
        vu = self.vus["impossible"]
        self.assertIn("ne sait pas tenir", vu["lecture"][0])
        self.assertTrue(vu["lecture"][1] and "Choisis un autre compte" in vu["refus"])
        self.assertEqual((vu["saisie"], vu["envois"]), ("Faut-il un index ?", []))

    def test_une_discussion_ouverte_puis_archivee(self):
        vu = self.vus["discussion"]
        self.assertIn("Discussion", vu["kicker"])
        self.assertEqual((vu["titre"], vu["quick"][:2], vu["boutons"]), ("Le bon index", ["Transformer en tâche", "Écris la consigne"], 4))
        self.assertIn("Lecture seule", vu["lecture"])
        self.assertEqual({k: self.envoi("discussion", "ecrire")[k] for k in ("tache", "message")}, {"tache": "index", "message": "Et sur disque ?"})
        self.assertEqual(vu["details"], [["Transformer en tâche", "Archiver"], False, True, "refonte de la recherche"])
        self.assertEqual((vu["demande"], self.envoi("discussion", "terminer")), ("Archiver cette discussion", {"tache": "index"}))
        self.assertFalse(any(x.startswith("Discussions") for x in vu["reste"]))

    def test_toute_la_discussion_devient_une_saisie_et_rien_ne_part(self):
        vu = self.vus["toute"]
        texte = "Suite de la discussion « Le bon index ».\n\nCe que j'y ai demandé :\n- Faut-il un index ?\n- Et en mémoire ?\n\nOù on en est arrivés :\nNon : il se refait trop souvent."
        self.assertEqual(vu["saisie"], {"texte": texte, "chantier": "refonte de la recherche", "discuter": False, "points": [{"genre": "decision", "texte": "Un index par commit"}, VIENT]})
        self.assertEqual((vu["avant"], vu["cites"][0]), (0, "Décision Un index par commit"))
        self.assertIn("rien n'est parti", vu["toast"])
        partie = self.envoi("toute", "tache")
        self.assertEqual((partie["points"], partie["chantier"], partie["consigne"]), ([VIENT], "refonte de la recherche", texte))  # le point retiré ne part pas

    def test_un_seul_message_ou_une_discussion_archivee(self):
        self.assertEqual((self.vus["message"]["saisie"]["texte"], self.vus["message"]["envois"]), ("Un index par commit, sur <disque>.", []))
        vu = self.vus["archivee"]
        self.assertTrue(vu["liste"][0].startswith("Vieille idéeDiscussion · "), vu["liste"])
        self.assertTrue(vu["kicker"].startswith("Discussion archivée"))
        self.assertTrue(vu["saisie"]["texte"].startswith("Suite de la discussion « Vieille idée »."))
        self.assertEqual(vu["envois"], [])

    def test_la_saisie_porte_a_la_fois_discuter_le_chantier_et_le_conseil(self):
        vu = self.vus["tout"]
        tache, discussion, pris, refuse = (vu[x] for x in ("tache", "discussion", "pris", "refuse"))
        for x in (tache, discussion, pris):
            self.assertEqual((x["quick"], x["chantier"]), ("Discuter", "refonte de la recherche"))
        self.assertEqual((tache["conseil"], tache["vers"]), (["Il reste plus à Second."], ["Prendre Second"]))
        self.assertEqual((discussion["conseil"], discussion["vers"]), (["Il reste plus à ChatGPT."], ["Prendre ChatGPT"]))  # Second ne garantit pas la lecture seule
        self.assertEqual((tache["haut"].count("conseil"), len(tache["haut"]), len(discussion["haut"])), (1, 2, 3))  # le conseil, la lecture seule, les boutons : une ligne chacun
        self.assertEqual((pris["compte"], pris["conseil"]), ("codex", []))
        self.assertIn("bac à sable", pris["lecture"])
        self.assertEqual((refuse["lecture"], refuse["conseil"]), (True, []))

    def test_une_discussion_ne_passe_qu_a_qui_garantit_la_lecture_seule(self):
        vu = self.vus["suite"]
        self.assertEqual((vu["discussion"], vu["tache"]), (["principal", "codex"], ["principal", "second", "codex"]))
        self.assertEqual((vu["conseil"], vu["message"]), (["Passer la main à ChatGPT"], ["codex", "Reprends là où l'agent d'avant s'est arrêté."]))

    def test_ses_sous_agents_se_montrent_comme_ceux_d_une_tache(self):
        vu = self.vus["sous"]
        self.assertEqual(vu["lots"], ["1 sous-agent · fini · 1 min"])
        self.assertTrue(vu["confies"][0].startswith("Lire les index") and vu["vivants"][0].startswith("Comparer les temps"), vu)
        self.assertEqual((vu["gras"], vu["sien"]), ("index", ["Lire les index", True]))

    def test_ce_que_l_agent_sait_montre_le_chantier_et_les_notes(self):
        vu = self.vus["sait"]
        self.assertEqual((vu["discussion/index"], vu[f"tache/{A}"], vu["chantier"]), (1, 1, [True, False]))

    def test_depuis_l_explorateur(self):
        vu = self.vus["explorateur"]
        self.assertIn("discussion/index", vu["offertes"])
        self.assertEqual(vu["ajoute"], ["Le bon index", True, 0])
        self.assertEqual((vu["sans"], vu["regardee"], vu["choisi"]), ("", ["refonte de la recherche", True], "Nouvel objectif"))

    def test_une_longue_discussion_tient_dans_une_consigne(self):
        vu = self.vus["longue"]
        self.assertLess(vu["taille"], 12000)
        self.assertEqual((vu["premiere"], vu["derniere"], vu["fin"]), (False, True, True))
        self.assertEqual(vu["coupes"], 2)  # et elle dit ce qu'elle a coupé


if __name__ == "__main__":
    unittest.main()
