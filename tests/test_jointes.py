"""Les fichiers joints à un message, et ceux d'une tâche pas encore lancée.

    python3 -m unittest discover -s tests -t .
"""

import gzip
import io
import os
import re
import tempfile
import time
import unittest
from unittest import mock

from atboard.conversations import brouillons, etat, jointes, presentation, session
from atboard.socle import comptes, reglages
from tests import NGINX, lire
from tests.faux_session import CHEMIN, Faux

JPEG, PNG = b"\xff\xd8\xff" + b"j" * 40, b"\x89PNG\r\n\x1a\n" + b"p" * 40



def joindre(place, octets, origine=""):
    return jointes.joindre(place, io.BytesIO(octets), len(octets), origine)


class Jointes(Faux):
    """Rangés hors du dépôt, nommés à l'agent par leur chemin, relus dans la conversation."""

    def setUp(self):
        super().setUp()
        for nom in ("jointes", "brouillons"):
            patch = mock.patch.object(reglages, nom.upper(), f"{self.tmp}/{nom}")
            patch.start()
            self.addCleanup(patch.stop)

    def lue(self, place, nom):
        trouve = jointes.ouvrir_jointe(place, nom)
        if trouve is None:
            return None
        with trouve[0] as f:
            return f.read(), *trouve[1:]

    def test_rangee_sous_le_nom_de_son_contenu(self):
        nom, err = joindre("ma-tache", JPEG)
        self.assertRegex(nom, r"^[0-9a-f]{16}\.jpg$")
        self.assertIsNone(err)
        self.assertEqual(joindre("ma-tache", JPEG), (nom, None))  # la même image : le même fichier
        self.assertEqual(os.listdir(f"{reglages.JOINTES}/ma-tache"), [nom])
        self.assertEqual(os.stat(f"{reglages.JOINTES}/ma-tache/{nom}").st_mode & 0o777, 0o600)
        self.assertEqual(self.lue("ma-tache", nom), (JPEG, "jpg", nom))
        self.assertTrue(joindre("ma-tache", PNG)[0].endswith(".png"))
        for tache, fichier in (("ma-tache", "../../etc/passwd"), ("ma-tache", "0123456789abcdef.svg"), ("../x", nom), ("autre", nom), ("ma-tache", None), ("ma-tache", "noms.json")):
            self.assertIsNone(self.lue(tache, fichier))

    def test_chaque_sorte_se_reconnait_a_son_contenu(self):
        for octets, origine, sorte in ((b"%PDF-1.7\n", "devis.pdf", "pdf"), (gzip.compress(b"{}"), "profil Firefox.json.gz", "gz"), (b"PK\x03\x04" + b"\0" * 9, "lot.zip", "zip"),
                                       (b"PK\x03\x04" + b"\0" * 9, "budget.xlsx", "zip"), ("é;à\n".encode("latin-1") * 9, "releve.CSV", "csv"), (b'{"a": 1}', "x.json", "json"),
                                       (b"# Titre", "note.markdown", "md"), (b"12:00 \x1b[31mko", "nginx.log", "log"), (b"key = 1", "sans-extension", "txt"),
                                       ("a\tb".encode("utf-16"), "excel.txt", "txt"), (b"<svg onload=alert(1)>", "piege.svg", "txt"), (b"texte", "photo.jpg", "txt"),
                                       (JPEG, "document.pdf", "jpg")):  # fmt: skip
            with self.subTest(origine):
                nom, err = joindre("ma-tache", octets, origine)
                self.assertIsNone(err)
                self.assertTrue(nom.endswith("." + sorte), nom)
                self.assertEqual(self.lue("ma-tache", nom), (octets, sorte, nom if sorte == "jpg" else origine))

    def test_refuse(self):
        self.assertEqual(joindre("ma-tache", b"\0\1\2\3" * 9, "programme.txt")[1], jointes.SORTES)
        self.assertEqual(joindre("ma-tache", b"")[1], "fichier vide")
        self.assertEqual(joindre("ma-tache", JPEG + b"x" * jointes.OCTETS_IMAGE)[1], "image de 4 Mo au plus")
        self.assertEqual(jointes.joindre("ma-tache", None, jointes.OCTETS_FICHIER + 1)[1], "25 Mo au plus")  # sans rien lire
        for place in ("../x", "", None, "~/x"):
            self.assertEqual(joindre(place, JPEG)[1], "tâche inconnue")
        self.assertFalse(os.path.exists(reglages.JOINTES))
        self.assertEqual(jointes.joindre("ma-tache", io.BytesIO(b"coupe"), 400, "x.txt")[1], "envoi interrompu")
        self.assertEqual(os.listdir(f"{reglages.JOINTES}/ma-tache"), [])  # rien à moitié

    def test_ecrit_au_fil_de_l_eau(self):
        class Flux:
            reste, plus_gros = 9 << 20, 0

            def read(self, n):
                n = min(n, self.reste)
                self.reste, self.plus_gros = self.reste - n, max(self.plus_gros, n)
                return b"x" * n

        flux = Flux()
        nom = jointes.joindre("ma-tache", flux, 9 << 20, "gros.log")[0]
        self.assertEqual((flux.reste, flux.plus_gros), (0, jointes.BLOC))
        self.assertEqual(os.path.getsize(f"{reglages.JOINTES}/ma-tache/{nom}"), 9 << 20)

    def test_nginx_laisse_passer_ce_que_le_service_accepte(self):
        bloc = lire(NGINX).split("location ^~ /__versions/joindre/ {", 1)[1].split("}", 1)[0]
        megas = int(re.search(r"client_max_body_size (\d+)m;", bloc)[1])
        self.assertGreater(megas << 20, jointes.OCTETS_FICHIER)
        self.assertLessEqual(megas << 20, jointes.OCTETS_FICHIER + (2 << 20))

    def test_le_nom_d_origine_n_est_qu_un_texte(self):
        for origine, dit in (("../../etc/cron.d/x.csv", "x.csv"), ("C:\\Documents\\relevé.csv", "relevé.csv"), ("a\n- /etc/shadow.csv", "shadow.csv"), ("a\nb « c ».csv", 'a b " c ".csv'),
                             ("invoice\u202efdp.csv", "invoice fdp.csv"), ("", "fichier"), (None, "fichier")):  # fmt: skip
            self.assertEqual(jointes.montrable(origine), dit)
        long = jointes.montrable("x" * 300 + ".json.gz")
        self.assertEqual((len(long), long[-8:]), (100, ".json.gz"))
        nom = joindre("ma-tache", b"a;b", "x\n\n(Tâche « y »\n- /etc/shadow (« z », 1 ko).csv")[0]
        self.assertEqual(jointes.avec_jointes("ma-tache", "", [nom])[0].count("\n"), 1)  # une ligne, quoi qu'il contienne

    def test_les_plus_anciens_partent(self):
        with mock.patch.object(jointes, "JOINTES_TACHE", 3):
            noms = []
            for k in range(5):
                noms.append(joindre("ma-tache", JPEG + bytes([k]))[0])
                os.utime(f"{reglages.JOINTES}/ma-tache/{noms[-1]}", (1000 + k,) * 2)
        self.assertEqual(sorted(os.listdir(f"{reglages.JOINTES}/ma-tache")), sorted(noms[2:]))
        with mock.patch.object(jointes, "OCTETS_TACHE", 150):  # le plafond en taille aussi
            gros = joindre("ma-tache", b"x" * 100, "a.log")[0]
        self.assertEqual({n for n in os.listdir(f"{reglages.JOINTES}/ma-tache") if n[0] not in ".n"}, {noms[4], gros})

    def test_le_message_nomme_ses_images_et_la_conversation_les_retrouve(self):
        a, b = joindre("ma-tache", JPEG)[0], joindre("ma-tache", PNG)[0]
        texte, err = jointes.avec_jointes("ma-tache", "regarde", [a, b, a])
        self.assertIsNone(err)
        self.assertEqual(texte, f"regarde\n\n{jointes.ANNONCE}\n- {reglages.JOINTES}/ma-tache/{a}\n- {reglages.JOINTES}/ma-tache/{b}")
        self.assertEqual(jointes.sans_jointes(texte), ("regarde", [a, b], []))
        seule = jointes.avec_jointes("ma-tache", "", [a])[0]
        self.assertEqual(jointes.sans_jointes(seule), ("", [a], []))
        self.assertEqual(session.en_message(seule), seule)  # part tel quel : ni commande, ni mention
        self.assertEqual(jointes.avec_jointes("ma-tache", "x", []), ("x", None))
        self.assertEqual(jointes.sans_jointes("sans image\n- un\n- deux"), ("sans image\n- un\n- deux", [], []))
        self.assertEqual(jointes.avec_jointes("ma-tache", "x", ["../../etc/passwd"])[1], "fichier inconnu")
        self.assertEqual(jointes.avec_jointes("ma-tache", "x", ["0123456789abcdef.jpg"])[1], "une image n'est plus là : à joindre de nouveau")
        self.moi(texte)
        self.moi(seule)
        self.agent("Vu.")
        self.ecrit()
        messages = etat.lire(CHEMIN, True)["messages"]
        self.assertEqual([(m["texte"], m.get("images")) for m in messages], [("regarde", [a, b]), ("", [a]), ("Vu.", None)])
        presentation._PREMIERS.clear()
        self.assertEqual(presentation.premier(CHEMIN), "regarde")

    def test_un_fichier_se_nomme_avec_son_nom_et_sa_taille(self):
        profil, image = joindre("ma-tache", gzip.compress(os.urandom(3 << 20)), "Profil du navigateur (accueil).json.gz")[0], joindre("ma-tache", JPEG)[0]
        texte = jointes.avec_jointes("ma-tache", "Analyse ce profil.", [image, profil])[0]
        self.assertIn(f"\n\n{jointes.ANNONCE_FICHIERS}\n- {reglages.JOINTES}/ma-tache/{image}\n- {reglages.JOINTES}/ma-tache/{profil} (« Profil du navigateur (accueil).json.gz », 3,0 Mo)", texte)
        attendu = [{"nom": profil, "origine": "Profil du navigateur (accueil).json.gz", "taille": "3,0 Mo"}]
        self.assertEqual(jointes.sans_jointes(texte), ("Analyse ce profil.", [image], attendu))
        # Le premier message d'une tâche : la consigne d'`atboard tache` suit la liste, le journal la retire d'abord.
        self.moi(f"{texte}\n\n(Tâche « ma-tache », lancée par `atboard tache`. Tu travailles…)")
        self.ecrit()
        dit = etat.lire(CHEMIN, True)["messages"][0]
        self.assertEqual((dit["texte"], dit["images"], dit["fichiers"]), ("Analyse ce profil.", [image], attendu))

    def test_quatre_images_et_quatre_fichiers(self):
        images = [joindre("ma-tache", JPEG + bytes([k]))[0] for k in range(5)]
        fichiers = [joindre("ma-tache", b"ligne %d" % k, f"{k}.log")[0] for k in range(5)]
        self.assertIsNone(jointes.avec_jointes("ma-tache", "x", images[:4] + fichiers[:4])[1])
        self.assertEqual(jointes.avec_jointes("ma-tache", "x", images)[1], "4 images au plus par message")
        self.assertEqual(jointes.avec_jointes("ma-tache", "x", fichiers)[1], "4 fichiers au plus par message")
        os.unlink(f"{reglages.JOINTES}/ma-tache/{fichiers[1]}")
        self.assertEqual(jointes.avec_jointes("ma-tache", "x", fichiers[:2])[1], "« 1.log » n'est plus là : à joindre de nouveau")

    def test_un_brouillon_rejoint_sa_tache(self):
        nom = joindre(jointes.BROUILLON, b"a;b\n1;2", "relevé.csv")[0]
        chemins, err = jointes.chemins_joints(jointes.BROUILLON, [nom])
        self.assertEqual((chemins, err), ([f"{reglages.BROUILLONS}/{nom}"], None))
        self.assertEqual(jointes.joindre_fichier("ma-tache", chemins[0]), (nom, None))
        self.assertEqual(self.lue("ma-tache", nom), (b"a;b\n1;2", "csv", "relevé.csv"))  # sous son nom d'origine
        self.assertIsNotNone(self.lue(jointes.BROUILLON, nom))  # gardé tant que la tâche n'est pas partie
        dehors = f"{self.tmp}/dehors.log"
        with open(dehors, "w", encoding="utf-8") as f:
            f.write("ici")
        self.assertEqual(self.lue("ma-tache", jointes.joindre_fichier("ma-tache", dehors)[0])[2], "dehors.log")
        jointes.oublier_brouillon([*chemins, dehors])
        self.assertIsNone(self.lue(jointes.BROUILLON, nom))
        self.assertTrue(os.path.exists(dehors))  # un fichier de la machine n'est jamais retiré
        self.assertIn("No such file", jointes.joindre_fichier("ma-tache", f"{self.tmp}/absent")[1])

    def test_elles_partent_avec_la_tache(self):
        for tache in ("ma-tache", "finie", "qui-demarre"):
            joindre(tache, JPEG)
        for tache in ("ma-tache", "finie"):
            os.utime(f"{reglages.JOINTES}/{tache}", (time.time() - 7200,) * 2)
        with tempfile.TemporaryDirectory() as worktrees:
            self.assertEqual(jointes.menage_jointes([worktrees + "/absent/"]), [])  # dossier des worktrees illisible : on ne touche à rien
            os.makedirs(f"{worktrees}/ma-tache")
            self.assertEqual(jointes.menage_jointes([worktrees + "/", "/nulle/part/"]), ["finie"])
        self.assertEqual(sorted(os.listdir(reglages.JOINTES)), ["ma-tache", "qui-demarre"])  # la seconde n'a pas encore son worktree
        jointes.effacer_jointes("../jointes")
        jointes.effacer_jointes("ma-tache")
        self.assertEqual(os.listdir(reglages.JOINTES), ["qui-demarre"])

    def test_un_brouillon_recent_survit_au_menage(self):
        recent, abandonne = joindre(jointes.BROUILLON, b"hier", "a.txt")[0], joindre(jointes.BROUILLON, b"il y a longtemps", "b.txt")[0]
        for nom, jours in ((recent, 6), (abandonne, 8)):
            os.utime(f"{reglages.BROUILLONS}/{nom}", (time.time() - jours * 86400,) * 2)
        self.assertEqual(jointes.menage_jointes([f"{self.tmp}/"]), [f"brouillon {abandonne}"])
        self.assertEqual(self.lue(jointes.BROUILLON, recent)[2], "a.txt")

    def test_un_fichier_tenu_par_un_brouillon_ne_part_pas(self):
        tenu, libre = joindre(jointes.BROUILLON, b"tenu", "tenu.txt")[0], joindre(jointes.BROUILLON, b"libre", "libre.txt")[0]
        version = self.garder("a", fichiers=[tenu])[0]["version"]
        for k, nom in enumerate((tenu, libre)):
            os.utime(f"{reglages.BROUILLONS}/{nom}", (time.time() - (30 + k) * 86400,) * 2)
        with mock.patch.object(jointes, "JOINTES_TACHE", 2):
            neuf = joindre(jointes.BROUILLON, b"neuf", "neuf.txt")[0]
            self.assertIsNone(self.lue(jointes.BROUILLON, libre))  # la place vient de lui, pas du plus ancien
            self.garder("b", fichiers=[neuf])
            self.assertEqual(joindre(jointes.BROUILLON, b"de trop", "x.txt"), (None, "les brouillons gardent déjà trop de fichiers"))
        self.assertEqual(jointes.menage_jointes([f"{self.tmp}/"]), [])
        brouillons.retirer(f"{'a' * 16}:{version}")
        self.assertEqual(jointes.menage_jointes([f"{self.tmp}/"]), [f"brouillon {tenu}"])

    def test_deux_fichiers_joints_a_la_suite_ne_se_chassent_pas(self):
        """Le premier n'est inscrit dans son brouillon qu'une seconde plus tard."""
        with mock.patch.object(jointes, "JOINTES_TACHE", 3):
            tenus = [joindre(jointes.BROUILLON, b"%d" % k, "a.txt")[0] for k in range(2)]
            self.garder("a", fichiers=tenus)
            premier = joindre(jointes.BROUILLON, b"premier", "b.txt")[0]
            self.assertEqual(joindre(jointes.BROUILLON, b"second", "c.txt")[1], "les brouillons gardent déjà trop de fichiers")
            self.assertEqual(self.lue(jointes.BROUILLON, premier)[0], b"premier")
            os.utime(f"{reglages.BROUILLONS}/{premier}", (time.time() - 7200,) * 2)  # jamais inscrit : il laisse sa place
            self.assertIsNone(joindre(jointes.BROUILLON, b"second", "c.txt")[1])

    def test_un_texte_confie_a_une_autre_tache_y_mene_ses_fichiers(self):
        nom = joindre(jointes.BROUILLON, b"a;b", "relevé.csv")[0]
        self.assertIsNone(jointes.rapatrier("ma-tache", [nom, "0123456789abcdef.csv", "../../x"]))
        self.assertEqual(self.lue("ma-tache", nom), (b"a;b", "csv", "relevé.csv"))

    # ── Les brouillons eux-mêmes ──

    def garder(self, lettre, version=0, **champs):
        return brouillons.enregistrer({"id": lettre * 16, "version": version, "texte": "Ma demande", "titre": "", "compte": "principal", "reglages": {}, "fichiers": [], **champs})

    def test_deux_appareils_ne_s_effacent_pas(self):
        self.assertEqual(brouillons.lister(), [])
        un = self.garder("a")[0]["version"]
        deux = self.garder("a", un, texte="Sur l'iPhone")[0]["version"]
        self.assertGreater(deux, un)
        ici, err = self.garder("a", un, texte="Sur le Mac")  # parti de la première version
        self.assertEqual((ici["texte"], ici["version"], err), ("Sur l'iPhone", deux, "modifié ailleurs"))
        self.assertEqual(self.garder("a", un, texte="Sur l'iPhone")[0]["version"], deux)  # le même envoi refait : rien de neuf
        self.assertEqual(brouillons.retirer(f"{'a' * 16}:{un}")["texte"], "Sur l'iPhone")  # vu avant sa retouche : il reste, et se rend
        self.assertIsNone(brouillons.retirer(f"{'a' * 16}:{deux}"))
        self.assertEqual(self.garder("a", deux, texte="Encore")[1], None)  # supprimé ailleurs, retouché ici : il est gardé
        self.assertEqual([b["texte"] for b in brouillons.lister()], ["Encore"])
        self.assertEqual(os.stat(reglages.BROUILLONS).st_mode & 0o777, 0o700)

    def test_une_version_ne_sert_jamais_deux_fois(self):
        """Vidé sur le Mac puis réécrit sous le même identifiant : l'iPhone resté sur l'ancien ne peut pas viser le nouveau."""
        ancienne = self.garder("a")[0]["version"]
        brouillons.retirer(f"{'a' * 16}:{ancienne}")
        self.assertNotEqual(self.garder("a", 0, texte="Tout autre chose")[0]["version"], ancienne)
        self.assertEqual(brouillons.retirer(f"{'a' * 16}:{ancienne}")["texte"], "Tout autre chose")
        self.assertEqual(len(brouillons.lister()), 1)

    def test_la_cle_d_un_envoi_se_garde_meme_a_texte_egal(self):
        """La réponse de l'enregistrement, puis celle du lancement, se sont perdues : l'appareil en est resté à la version 0."""
        self.garder("a")
        garde, err = self.garder("a", 0, cle="envoi-1")
        self.assertEqual((err, brouillons.lister()[0]["cle"], brouillons.lister()[0]["version"]), (None, "envoi-1", garde["version"]))
        self.garder("b", texte="Autre chose")
        brouillons.envoyes("")
        brouillons.envoyes("envoi-1")
        self.assertEqual([b["texte"] for b in brouillons.lister()], ["Autre chose"])

    def test_le_brouillon_qui_part_se_reconnait_sans_sa_version(self):
        ident, version = "a" * 16, self.garder("a", texte="Corrige  la page\n")[0]["version"]
        self.assertEqual(brouillons.reconnaitre(f"{ident}:0", "Corrige la page", []), f"{ident}:{version}")
        for texte, noms in (("Corrige le titre", []), ("Corrige la page", ["0123456789abcdef.csv"])):  # retouché ailleurs : il reste
            self.assertEqual(brouillons.reconnaitre(f"{ident}:0", texte, noms), f"{ident}:0")
        self.assertEqual((brouillons.reconnaitre("--x", "", []), brouillons.reconnaitre(f"{'c' * 16}:3", "", [])), ("", f"{'c' * 16}:3"))

    def test_la_liste_montre_le_dernier_touche_et_ses_fichiers(self):
        nom = joindre(jointes.BROUILLON, b"a;b", "relevé.csv")[0]
        self.garder("a", titre="Onglet retenu", compte="second", fichiers=[nom, nom, "0123456789abcdef.pdf", "../x", 7],
                    reglages={"second": {"modele": "sonnet", "effort": "max"}, "principal": {"modele": "gpt", "effort": "max"}, "x": {}})  # fmt: skip
        time.sleep(0.002)  # `maj` est à la milliseconde
        self.garder("b", cle="envoi-1")
        premier, second = brouillons.lister()
        self.assertEqual((premier["id"], second["titre"], second["compte"]), ("b" * 16, "Onglet retenu", "second"))
        self.assertEqual(second["fichiers"], [{"nom": nom, "origine": "relevé.csv", "taille": 3}])
        self.assertEqual((premier["cle"], second["cle"]), ("envoi-1", ""))  # celle d'un envoi sans réponse, pour ne pas le doubler d'ailleurs
        self.assertEqual(second["reglages"], {"second": {"modele": "sonnet", "effort": "max"}})

    def test_le_brouillon_d_un_compte_retire_passe_au_compte_par_defaut(self):
        """Il occupe une des places : caché, il finirait par empêcher d'en enregistrer un autre, sans qu'on puisse l'effacer."""
        version = self.garder("a", compte="second")[0]["version"]
        with mock.patch.object(comptes, "tous", lambda: ("principal",)):
            self.assertEqual([(b["texte"], b["compte"]) for b in brouillons.lister()], [("Ma demande", reglages.COMPTE_DEFAUT)])
            brouillons.retirer(f"{'a' * 16}:{version}")
            self.assertEqual(brouillons.lister(), [])

    def test_un_brouillon_refuse(self):
        for champs, err in (({"texte": 3}, "brouillon illisible"), ({"compte": "inconnu"}, "brouillon illisible"), ({"texte": "x" * 20001}, "brouillon trop long"), ({"version": "1"}, "brouillon illisible")):
            self.assertEqual(self.garder("a", **champs), (None, err))
        self.assertEqual(brouillons.enregistrer({"id": "../../x", "version": 0, "texte": "", "compte": "principal"})[1], "brouillon illisible")
        self.assertEqual(brouillons.lister(), [])
        with mock.patch.object(brouillons, "NOMBRE", 1):
            version = self.garder("a")[0]["version"]
            self.assertEqual(self.garder("b"), (None, "1 brouillons déjà gardés"))
            self.assertIsNone(self.garder("a", version, texte="retouché")[1])


if __name__ == "__main__":
    unittest.main()
