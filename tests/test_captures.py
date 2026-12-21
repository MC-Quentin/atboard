"""Le registre des images d'une tâche (captures/images.py) et l'adresse qui les sert à la page.

    python3 -m unittest discover -s tests -t .
"""

import json
import os
import tempfile
import unittest
from unittest import mock

from atboard.captures import images
from atboard.socle import reglages
from tests.aides import UnixConnection
from tests.test_page import AvecService

TACHE = "ma-tache"


def photo(graine, l=390, h=844):
    """Une image et sa miniature, qu'on reconnaît à leurs octets : rien ici ne les décode."""
    return {"octets": b"RIFF" + graine.encode() * 20, "mini": b"mini" + graine.encode(), "l": l, "h": h}


class Registre(unittest.TestCase):
    """Ce que le module d'un projet range, ce qui s'en garde, ce que la carte en montre."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patch = mock.patch.object(reglages, "CAPTURES", self.tmp.name)
        patch.start()
        self.addCleanup(patch.stop)
        self.ici = images.dossier(TACHE)
        os.makedirs(self.ici)

    def etat(self, graine, serie=1, **plus):
        return images.ranger(self.ici, photo(graine, **{k: plus.pop(k) for k in ("l", "h") if k in plus}), serie=serie, t=1000 + serie, **plus)

    def vue(self, nom, etats, avant=None, rang=0, **plus):
        return {"nom": nom, "appareil": "mobile", "theme": "clair", "serie": etats[-1]["serie"], "rang": rang,
                "vue": {"cible": plus.pop("cible", "page:accueil"), **plus.pop("demande", {})}, "avant": avant, "etats": etats, **plus}  # fmt: skip

    def test_une_image_est_nommee_par_son_contenu(self):
        un, meme, autre = self.etat("a"), self.etat("a", serie=2, note="reprise"), self.etat("b")
        self.assertRegex(un["image"], r"^[0-9a-f]{16}\.webp$")
        self.assertEqual((un["mini"], meme["image"], meme["note"]), (un["image"].replace(".webp", "-mini.webp"), un["image"], "reprise"))
        self.assertNotEqual(un["image"], autre["image"])
        self.assertNotIn("note", un)  # ce qui n'est pas dit ne s'écrit pas
        self.assertEqual((un["l"], un["h"], un["serie"], un["t"]), (390, 844, 1, 1001))
        self.assertEqual(sorted(os.listdir(self.ici)), sorted([un["image"], un["mini"], autre["image"], autre["mini"]]))
        self.assertEqual(os.stat(f"{self.ici}/{un['image']}").st_mode & 0o777, 0o644)  # nginx ne les lit pas, le service si

    def test_l_index_s_ecrit_et_ce_qu_il_ne_cite_plus_s_efface(self):
        garde, perdue = self.etat("a"), self.etat("b")
        for nom in ("planche.webp", "notes.txt"):  # ce qui n'est pas une image du registre ne le regarde pas
            with open(f"{self.ici}/{nom}", "w") as f:
                f.write("x")
        images.ecrire_index(TACHE, {"series": 1, "vues": [self.vue("Accueil", [garde])]})
        self.assertEqual(sorted(os.listdir(self.ici)), sorted([garde["image"], garde["mini"], "index.json", "notes.txt", "planche.webp"]))
        self.assertEqual(images.lire_index(TACHE)["vues"][0]["etats"], [garde])
        # `candidats` : les seuls fichiers que ce ménage peut retirer (une image de l'app peut arriver pendant une série)
        arrivee = self.etat("c")
        images.ecrire_index(TACHE, images.lire_index(TACHE), candidats={perdue["image"]})
        self.assertIn(arrivee["image"], os.listdir(self.ici))
        images.ecrire_index(TACHE, images.lire_index(TACHE))
        self.assertNotIn(arrivee["image"], os.listdir(self.ici))

    def test_un_index_absent_ou_abime_est_vide(self):
        vide = {"series": 0, "vues": []}
        self.assertEqual(images.lire_index(TACHE), vide)
        for contenu in ("{", "[]", '{"vues": 3}', '"x"'):
            with open(f"{self.ici}/index.json", "w") as f:
                f.write(contenu)
            self.assertEqual(images.lire_index(TACHE), vide, contenu)
        self.assertEqual(images.lire_index("../ailleurs"), vide)  # un nom qui n'est pas celui d'une tâche ne lit rien

    def test_seules_les_images_d_une_tache_se_lisent(self):
        un = self.etat("a")
        with open(f"{self.ici}/index.json", "w") as f:
            f.write("{}")
        with open(f"{self.tmp.name}/secret.webp", "w") as f:
            f.write("ailleurs")
        self.assertEqual(images.lire_image(TACHE, un["image"]), photo("a")["octets"])
        self.assertEqual(images.lire_image(TACHE, un["mini"]), photo("a")["mini"])
        for tache, fichier in ((TACHE, "index.json"), (TACHE, "../secret.webp"), (TACHE, f"../{TACHE}/{un['image']}"), (TACHE, un["image"] + "/"),
                               (TACHE, un["image"].upper()), (TACHE, ""), (TACHE, None), ("..", un["image"]), (f"{TACHE}/..", "secret.webp"),
                               ("", un["image"]), (None, un["image"]), ("Ma-Tache", un["image"]), ("autre-tache", un["image"])):  # fmt: skip
            self.assertIsNone(images.lire_image(tache, fichier), (tache, fichier))
        with self.assertRaises(images.Refus):
            images.dossier("../ailleurs")

    def test_trois_genres_et_a_chacun_sa_part(self):
        page, photo_, demande = ({}, {"prise": True}, {"prise": True, "demande": {"demande": "d1"}})
        self.assertEqual([images.genre_de(self.vue("v", [{"serie": 1}], **dict(g))) for g in (page, photo_, demande)], ["page", "photo", "demande"])
        vues = [self.vue(f"page {i}", [self.etat(f"p{i}", serie=i)], rang=i) for i in range(1, 11)]
        vues += [self.vue(f"photo {i}", [self.etat(f"f{i}", serie=i)], rang=20 + i, prise=True) for i in range(1, 7)]
        vues += [self.vue(f"vue {i}", [self.etat(f"d{i}", serie=i)], rang=40 + i, prise=True, demande={"demande": f"d{i}"}) for i in range(1, 6)]
        images.ecrire_index(TACHE, {"series": 10, "vues": vues})
        gardees = [v["nom"] for v in images.lire_index(TACHE)["vues"]]
        # les plus récentes de chaque genre, dans leur ordre : les captures de pages n'entament pas la part de l'app, ni l'inverse
        self.assertEqual(gardees, [f"page {i}" for i in range(3, 11)] + [f"photo {i}" for i in range(3, 7)] + [f"vue {i}" for i in range(2, 6)])
        self.assertEqual((images.VUES_TACHE, images.VUES_APP), (8, 4))
        self.assertEqual(len([f for f in os.listdir(self.ici) if f.endswith("-mini.webp")]), 16)  # les images des vues écartées sont parties

    def test_une_vue_garde_ses_derniers_etats_et_cede_les_plus_anciens_au_poids(self):
        longue = self.vue("Accueil", [self.etat(f"e{i}", serie=i) for i in range(1, 16)])
        images.ecrire_index(TACHE, {"series": 15, "vues": [longue]})
        self.assertEqual([x["serie"] for x in images.lire_index(TACHE)["vues"][0]["etats"]], list(range(4, 16)))
        with mock.patch.object(images, "OCTETS_TACHE", 100):  # trop lourd : les plus anciens états partent, jamais le dernier
            images.ecrire_index(TACHE, images.lire_index(TACHE))
        self.assertEqual([x["serie"] for x in images.lire_index(TACHE)["vues"][0]["etats"]], [15])

    def test_une_vue_se_retire_par_ce_qui_l_a_prise(self):
        vues = [self.vue("Accueil", [self.etat("a")]), self.vue("Accueil", [self.etat("b")], rang=1, prise=True, demande={"demande": "d1"}),
                self.vue("Le port", [self.etat("c")], rang=2, prise=True)]  # fmt: skip
        images.ecrire_index(TACHE, {"series": 1, "vues": vues})
        with self.assertRaisesRegex(images.Refus, "aucune vue « Autre »"):
            images.retirer(TACHE, "Autre", "page")
        with self.assertRaisesRegex(images.Refus, "« Le port » est une image du propriétaire : elle ne se retire pas d'ici"):
            images.retirer(TACHE, "Le port", "page")
        images.retirer(TACHE, "accueil", "page")  # le nom se compare sans casse ni accent ; la vue demandée du même nom reste
        self.assertEqual([(v["nom"], images.genre_de(v)) for v in images.lire_index(TACHE)["vues"]], [("Accueil", "demande"), ("Le port", "photo")])
        with self.assertRaisesRegex(images.Refus, "est une vue demandée à l'app"):
            images.retirer(TACHE, "Accueil", "page")
        images.retirer(TACHE, "Accueil", "demande")
        self.assertEqual([v["nom"] for v in images.lire_index(TACHE)["vues"]], ["Le port"])

    def test_ce_que_la_carte_montre_et_ce_qui_a_change(self):
        self.assertIsNone(images.presenter(TACHE))
        avant, apres, pareil = self.etat("a", serie=0), self.etat("b", note="après le correctif", commit="abc1234"), self.etat("a")
        large = self.etat("d", l=1280, h=800)
        vues = [self.vue("Accueil", [apres], avant=avant, cible="page:accueil"), self.vue("Réglages", [pareil], avant=avant, rang=1, cible="page:reglages"),
                self.vue("Neuve", [self.etat("n")], rang=2, cible="page:neuve"), self.vue("Le port", [large], avant=avant, rang=3, prise=True, cible="lieu:port"),
                self.vue("Seule", [self.etat("s")], rang=4, prise=True, demande={"demande": "d1"}, cible="lieu:seule")]  # fmt: skip
        images.ecrire_index(TACHE, {"series": 1, "vues": vues})
        montre = images.presenter(TACHE)
        self.assertEqual([v["nom"] for v in montre], ["Accueil", "Réglages", "Neuve", "Le port", "Seule"])
        self.assertEqual(montre[0], {"nom": "Accueil", "appareil": "mobile", "theme": "clair", "serie": 1,
                                     "avant": {"image": avant["image"], "mini": avant["mini"], "l": 390, "h": 844, "t": 1000, "serie": 0},
                                     "etats": [{"image": apres["image"], "mini": apres["mini"], "l": 390, "h": 844, "t": 1001, "serie": 1, "note": "après le correctif"}]})  # fmt: skip
        self.assertNotIn("commit", json.dumps(montre))  # la carte ne dit que ce qu'elle affiche
        # prise par l'app à une autre taille de fenêtre : rien à superposer ; `moi` : c'est le propriétaire qui l'a prise
        self.assertEqual([(v.get("carte"), v.get("moi"), v["avant"]) for v in montre[3:]], [(True, True, None), (True, None, None)])
        # une page changée ou neuve se voit ; une vue de l'app sans avant ne compare rien
        self.assertEqual(images.changements(TACHE), [("Accueil", "page:accueil"), ("Neuve", "page:neuve"), ("Le port", "lieu:port")])

    def test_les_images_partent_avec_la_tache(self):
        worktrees = f"{self.tmp.name}/worktrees"
        os.makedirs(f"{worktrees}/{TACHE}")
        for tache in ("finie", "autre-finie"):
            os.makedirs(f"{self.tmp.name}/captures/{tache}")
        with mock.patch.object(reglages, "CAPTURES", f"{self.tmp.name}/captures"):
            os.makedirs(images.dossier(TACHE))
            self.assertEqual(images.menage([f"{self.tmp.name}/absent"]), [])  # aucun dossier de worktrees visible : rien ne s'efface
            self.assertEqual(images.menage([worktrees]), ["autre-finie", "finie"])
            self.assertEqual(os.listdir(f"{self.tmp.name}/captures"), [TACHE])
            images.effacer(TACHE)
            images.effacer("../worktrees")  # un nom qui n'est pas celui d'une tâche n'efface rien
            self.assertEqual((os.listdir(f"{self.tmp.name}/captures"), os.listdir(worktrees)), ([], [TACHE]))


class Adresse(AvecService):
    """GET /__versions/image/<tâche>/<fichier> : au propriétaire seul, et rien d'autre qu'une image de cette tâche."""

    def setUp(self):
        super().setUp()
        patch = mock.patch.object(reglages, "CAPTURES", f"{self.tmp.name}/captures")
        patch.start()
        self.addCleanup(patch.stop)
        os.makedirs(images.dossier(TACHE))
        self.image = images.ranger(images.dossier(TACHE), photo("a"))["image"]
        with open(f"{images.dossier(TACHE)}/index.json", "w") as f:
            f.write("{}")

    def lire(self, chemin, token="proprietaire-0123456789", **entetes):
        conn = UnixConnection(self.path)
        conn.request("GET", f"/__versions/image/{chemin}", headers={"Cookie": f"sid={token}", **entetes})
        res = conn.getresponse()
        corps = res.read()
        res.close()
        conn.close()
        return res.status, res.getheader("Content-Type"), corps, res.getheader("ETag"), res.getheader("Cache-Control")

    def test_une_image_de_la_tache(self):
        code, genre, corps, etiquette, cache = self.lire(f"{TACHE}/{self.image}")
        self.assertEqual((code, genre, corps), (200, "image/webp", photo("a")["octets"]))
        # nommée par son contenu, le navigateur la garde ; la session, elle, est revérifiée à chaque fois
        self.assertEqual((etiquette, cache), (f'"{self.image}"', "private, no-cache"))
        self.assertEqual(self.lire(f"{TACHE}/{self.image}", **{"If-None-Match": etiquette})[:3:2], (304, b""))

    def test_reservee_au_proprietaire(self):
        self.assertEqual(self.lire(f"{TACHE}/{self.image}", "inconnu-0123456789")[0], 401)
        self.assertEqual(self.lire(f"{TACHE}/{self.image}", "membre-0123456789abc")[0], 403)
        self.assertEqual(self.lire(f"{TACHE}/{self.image}", "autre-admis-0123456789")[0], 403)  # une session ne suffit pas

    def test_rien_d_autre_ne_se_lit_par_la(self):
        for chemin in (f"{TACHE}/index.json", f"{TACHE}/..%2Findex.json", f"{TACHE}/", TACHE, f"autre/{self.image}", f"../{TACHE}/{self.image}",
                       f"{TACHE}/{self.image[:-5]}.png", f"{TACHE}/{self.image.upper()}"):  # fmt: skip
            code, genre, corps = self.lire(chemin)[:3]
            self.assertEqual((code, genre.split(";")[0], photo("a")["octets"] in corps), (404, "application/json", False), chemin)
