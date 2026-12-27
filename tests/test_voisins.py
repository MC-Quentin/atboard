"""Plusieurs projets sur une page : le service qui a la page passe une demande à celui du projet qu'elle nomme, et lui seul répond.

Celui de l'autre projet tourne pour de bon, dans son processus, avec ses réglages (`[page] chez`) ; celui de la page est ici. Les
réglages, l'état et les sockets sont dans un dossier de l'essai."""

import grp
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler
from unittest import mock

from atboard.machine import service as machine
from atboard.socle import commun, declaration, reglages, serveur, voisins
from atboard.versions import mot_de_passe, page, service
from installation import installer, prerequis, rendre
from tests import OUTIL, lire, test_installation
from tests.aides import UnixConnection

ORIGINE = "https://dev.example.org"


def ecrit(chemin, texte):
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(texte)


class Muet(BaseHTTPRequestHandler):
    """Un relevé de la machine inventé, celui de l'autre projet."""

    def do_GET(self):
        corps = json.dumps({"chemin": self.path}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def log_message(self, *_):
        pass


class Deux(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, cls.tmp, True)
        r, groupe = cls.tmp, grp.getgrgid(os.getgid()).gr_name
        ecrit(f"{r}/etc/porte.toml", f'[projet]\nnom = "Projet"\ndomaine = "example.org"\n[acces]\nfichier = "{r}/porte.acces"\n[chemins]\netat = "{r}/etat"\n')
        ecrit(f"{r}/etc/autre.toml", f'prefixe = "autre"\n[projet]\nnom = "Autre"\ndepot = "{r}/depot"\nworktrees = "{r}/worktrees"\ndomaine = "ailleurs.example.net"\n'
                                     f'[machine]\ngroupe_socket = "{groupe}"\n[page]\nchez = "{r}/etc/porte.toml"\n[comptes.principal]\n[chemins]\netat = "{r}/etat-autre"\nsessions = "{r}/sessions"\n')  # fmt: skip
        ecrit(f"{r}/etc/etranger.toml", 'prefixe = "etranger"\n[projet]\nnom = "Étranger"\ndomaine = "example.net"\n')  # sa page à lui
        ecrit(f"{r}/etc/casse.toml", "[projet\n")
        for d in ("etat", "etat-autre", "depot", "worktrees"):
            os.mkdir(f"{r}/{d}")
        propre = {cle: valeur for cle, valeur in os.environ.items() if not cle.startswith("ATBOARD_")}
        cls.autre = subprocess.Popen([sys.executable, f"{OUTIL}/bin/atboard-versions"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                                     env={**propre, "ATBOARD_CONFIG": f"{r}/etc/autre.toml", "ATBOARD_VERSIONS_SOCKET": f"{r}/autre-versions.sock"})  # fmt: skip
        cls.addClassCleanup(cls.finir)
        fin = time.monotonic() + 30
        while not os.path.exists(f"{r}/autre-versions.sock"):
            if cls.autre.poll() is not None or time.monotonic() > fin:
                raise AssertionError(cls.autre.stderr.read())
            time.sleep(0.05)

    @classmethod
    def finir(cls):
        cls.autre.kill()
        cls.autre.communicate()

    def setUp(self):
        r = self.tmp
        for cible, nom, valeur in ((reglages, "CONFIG", f"{r}/etc/porte.toml"), (reglages, "DOSSIER_CONFIG", f"{r}/etc"), (reglages, "ACCES_MODE", "proprietaire"),
                                   (reglages, "PROPRIETAIRE", "proprietaire"), (reglages, "ACCES_FICHIER", f"{r}/porte.acces"), (reglages, "ACCES_SESSIONS", f"{r}/etc/atboard.sessions.json"),
                                   (mot_de_passe, "COUT", {"n": 1 << 10, "r": 8, "p": 1}), (voisins, "SOCKETS", f"{r}/{{}}-{{}}.sock"), (commun, "dire", lambda *_: None)):  # fmt: skip
            remplace = mock.patch.object(cible, nom, valeur)
            remplace.start()
            self.addCleanup(remplace.stop)
        mot_de_passe._lus.clear()
        self.addCleanup(mot_de_passe._lus.clear)
        mot_de_passe.enregistrer("un mot de passe assez long")
        self.jeton = mot_de_passe.ouvrir_session(mot_de_passe.lire()["marque"])
        self.ouvrir(service.Handler, "page")

    def ouvrir(self, gestion, nom):
        with mock.patch.object(shutil, "chown"):
            s = serveur.ServeurUnix(f"{self.tmp}/{nom}.sock", gestion)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)

    def demander(self, methode, chemin, corps=None, nom="page", session=True, **entetes):
        lien = UnixConnection(f"{self.tmp}/{nom}.sock")
        cookie = {"Cookie": f"{reglages.TEMOIN_SESSION}={self.jeton}"} if session else {}
        lien.request(methode, chemin, body=corps, headers={**cookie, **entetes})
        rep = lien.getresponse()
        lu = rep.status, dict(rep.getheaders()), rep.read()
        rep.close()
        lien.close()
        return lu

    def dit(self, *args, **options):
        code, _, corps = self.demander(*args, **options)
        return code, json.loads(corps)

    def test_ceux_que_montre_la_page_celui_qui_l_a_en_tete(self):
        self.assertEqual([(p.id, p.nom, p.adresse, p.porte) for p in voisins.d_ici()], [("atboard", "Projet", "/", True), ("autre", "Autre", "/__versions/?projet=autre", False)])
        with mock.patch.object(reglages, "CONFIG", f"{self.tmp}/etc/etranger.toml"):
            self.assertEqual([p.id for p in voisins.d_ici()], ["etranger"])  # celui-là est seul sur la sienne

    def test_sans_session_rien_ne_dit_quels_projets_sont_la(self):
        """Les noms, les adresses, et même qu'un préfixe existe : une page ouverte à tous ne doit rien en dire. Celui de cette page, celui qui a
        la sienne, et celui qui n'existe pas reçoivent la même réponse."""
        self.assertEqual({"projets", "voisins"} & set(declaration.pour_la_page()), set())
        ici = self.demander("GET", "/", session=False)
        self.assertEqual(ici[0], 200)
        module = f"/__versions/page/~%s/{page.contenu()[0]}/js/installation.js"
        for prefixe in ("autre", "etranger", "absent"):
            code, entetes, corps = self.demander("GET", f"/__versions/?projet={prefixe}", session=False)
            self.assertEqual((code, entetes.get("Location"), corps), (200, None, ici[2]), prefixe)  # notre page, avec de quoi se connecter
            for methode, chemin in (("GET", f"/__versions/donnees?projet={prefixe}"), ("GET", module % prefixe), ("GET", f"/__vue/connexion?projet={prefixe}"), ("POST", f"/__versions/tache?projet={prefixe}")):
                code, dit = self.dit(methode, chemin, b"{}" if methode == "POST" else None, session=False, Origin=ORIGINE)
                self.assertEqual((code, dit), (401, {"erreur": "anonymous"}), chemin)
        self.ouvrir(machine.Handler, "machine")
        for prefixe in ("etranger", "absent"):  # le relevé de la machine, qui n'a pas de session
            self.assertEqual(self.dit("GET", f"/traitements.json?projet={prefixe}", nom="machine"), (404, {"erreur": "projet inconnu"}))

    def test_une_session_n_apprend_pas_qu_un_projet_a_sa_propre_adresse(self):
        """Ni par son préfixe, qui répond comme un préfixe inventé, ni par les données de la page."""
        for methode, chemin in (("GET", "/?projet=%s"), ("HEAD", "/__versions/?projet=%s"), ("GET", "/__versions/donnees?projet=%s"), ("POST", "/__versions/tache?projet=%s")):
            vus = []
            for prefixe in ("etranger", "absent"):
                code, entetes, corps = self.demander(methode, chemin % prefixe, b"x" * 100_000 if methode == "POST" else None, Origin=ORIGINE)
                vus.append((code, {nom: valeur for nom, valeur in entetes.items() if nom != "Date"}, corps))
            self.assertEqual((vus[0], vus[0][0], "Location" in vus[0][1]), (vus[1], 404, False), chemin)
        with mock.patch.object(service.donnees, "data_payload", lambda: b'{"branches": []}'), mock.patch.object(service.apercus, "constater", lambda: {}), mock.patch.object(service.version, "constater", lambda: {}):
            code, _, corps = self.demander("GET", "/__versions/donnees")
        self.assertEqual((code, [x for x in ("projets", "etranger", "Étranger", "example.net") if x in corps.decode()]), (200, []))

    def test_la_page_de_l_autre_et_ses_modules(self):
        ici, la_bas = self.demander("GET", "/")[2].decode(), self.demander("GET", "/__versions/?projet=autre")[2].decode()
        self.assertNotIn("/~", ici)
        adresse = la_bas.split('<script type="module" src="')[1].split('"')[0]
        self.assertRegex(adresse, r"^/__versions/page/~autre/[0-9a-f]{12}/js/main\.js$")
        self.assertEqual(la_bas.count('="/__versions/page/~autre/'), ici.count('="/__versions/page/'))
        code, entetes, corps = self.demander("GET", adresse.replace("main.js", "reseau.js"))  # ce que main.js importe : « ./reseau.js »
        self.assertEqual((code, corps.decode(), "immutable" in entetes["Cache-Control"]), (200, lire("page/js/reseau.js"), True))
        dit = self.demander("GET", adresse.replace("main.js", "installation.js"))[2].decode()
        for attendu in ('"projet": "Autre"', '"prefixe": "autre"', '"chez": true', '"hote": "dev.example.org"', '"mode": "proprietaire"'):
            self.assertIn(attendu, dit)  # l'accès et l'adresse sont ceux de la page, pas « ailleurs.example.net »
        self.assertIsNone(page.fichier(adresse.replace("/page/~autre/", "/page/~atboard/")))

    def test_ses_unites_se_rendent_sans_adresse_a_lui(self):
        with tempfile.TemporaryDirectory() as tmp:
            fait = subprocess.run([sys.executable, "-B", f"{OUTIL}/installation/rendre.py", "--sortie", f"{tmp}/r"], capture_output=True, text=True,
                                  env={**os.environ, "ATBOARD_CONFIG": f"{self.tmp}/etc/autre.toml"})  # fmt: skip
            self.assertEqual((fait.returncode, fait.stderr), (0, ""))
            with open(f"{tmp}/r/systemd/autre-versions.service", encoding="utf-8") as f:
                unite = f.read()
        self.assertIn(f"ATBOARD_CONFIG={self.tmp}/etc/autre.toml", unite)
        self.assertIn("EnvironmentFile=-/etc/atboard-versions.env", unite)  # qui est le propriétaire : ce que dit la page

    def test_une_action_va_au_projet_nomme_et_a_lui_seul(self):
        brouillon = json.dumps({"id": "0123456789abcdef", "version": 0, "texte": "Pour l'autre", "titre": "", "compte": "principal", "reglages": {}, "fichiers": [], "cle": "c" * 12})
        code, garde = self.dit("POST", "/__versions/brouillon?projet=autre", brouillon, Origin=ORIGINE)
        self.assertEqual((code, bool(garde.get("id"))), (200, True), garde)
        self.assertEqual([x["texte"] for x in self.dit("GET", "/__versions/brouillons?projet=autre")[1]["brouillons"]], ["Pour l'autre"])
        with mock.patch.object(service.echanges, "drafts", lambda: ["ici"]):
            self.assertEqual(self.dit("GET", "/__versions/brouillons"), (200, {"brouillons": ["ici"]}))

    def test_un_fichier_joint_passe_en_entier(self):
        texte = b"une ligne de journal\n" * 40_000  # 840 Ko : plusieurs morceaux
        code, fait = self.dit("POST", "/__versions/joindre/~?projet=autre", texte, Origin=ORIGINE, **{"X-atboard-Nom": "journal.txt"})
        self.assertEqual(code, 200, fait)
        code, entetes, rendu = self.demander("GET", f"/__versions/jointe/~/{fait['nom']}?projet=autre")
        self.assertEqual((code, rendu == texte), (200, True))
        self.assertIn("journal.txt", entetes["Content-Disposition"])

    def test_l_autre_refait_lui_meme_les_trois_gardes(self):
        for origine, session, attendu in (("https://dev.example.org:8443", True, (403, "origine")), ("https://dev.ailleurs.example.net", True, (403, "origine")), (ORIGINE, False, (401, "anonymous"))):
            for nom in ("page", "autre-versions"):  # par la page ; et chez lui, sans elle
                code, dit = self.dit("POST", "/__versions/tache?projet=autre", b"{}", nom=nom, session=session, Origin=origine)
                self.assertEqual((code, dit["erreur"]), attendu)
        for nom in ("page", "autre-versions"):
            self.assertEqual(self.dit("GET", "/__versions/brouillons?projet=autre", nom=nom, session=False)[0], 401)

    def test_seul_un_projet_de_cette_page_est_joint(self):
        for faux in ("absent", "casse", "../../run/x", "autre-versions.sock%2f"):
            for methode in ("GET", "POST"):
                self.assertEqual(self.dit(methode, f"/__versions/brouillons?projet={faux}", b"x" * 100_000 if methode == "POST" else None), (404, {"erreur": "projet inconnu"}), faux)

    def test_l_app_du_projet_ne_demande_rien_a_un_autre(self):
        """`X-Atboard-Vue` : nginx le pose à l'adresse de l'app, et l'efface à celle de la page."""
        with mock.patch.object(service.echanges, "drafts", lambda: ["ici"]):
            self.assertEqual(self.dit("GET", "/__versions/brouillons?projet=autre", **{"X-Atboard-Vue": "main"})[1], {"brouillons": ["ici"]})

    def test_un_relais_ne_se_relaie_pas(self):
        code, dit = self.dit("GET", "/__versions/brouillons?projet=atboard", nom="autre-versions")  # chez l'autre, qui n'a pas la page
        self.assertEqual((code, "brouillons" in dit), (200, True))  # il répond pour lui, sans rendre la demande à la page

    def test_un_projet_arrete_le_dit(self):
        with mock.patch.object(voisins, "SOCKETS", f"{self.tmp}/personne-{{}}-{{}}.sock"):
            for corps in (None, b"x" * 300_000):
                self.assertEqual(self.dit("POST" if corps else "GET", "/__versions/donnees?projet=autre", corps), (503, {"erreur": "ce projet ne répond pas"}))

    def test_le_releve_de_la_machine_aussi(self):
        self.ouvrir(Muet, "autre-traitements")
        self.ouvrir(machine.Handler, "machine")
        self.assertEqual(self.dit("GET", "/traitements.json?projet=autre", nom="machine"), (200, {"chemin": "/traitements.json?projet=autre"}))
        with mock.patch.object(machine, "reponse", lambda: b'{"ici":1}'):
            self.assertEqual(self.dit("GET", "/traitements.json", nom="machine"), (200, {"ici": 1}))


class SecondeInstallation(test_installation.Banc):
    """Installer un second projet dans la page du premier : ce qui est vérifié, et ce qui n'est pas posé."""

    PORTE = f"{reglages.DOSSIER_CONFIG}/porte.toml"

    def setUp(self):
        super().setUp()
        ecrit(self.ici(self.PORTE), 'prefixe = "porte"\n[projet]\ndepot = "/srv/porte"\ndomaine = "example.org"\n')
        for nom, valeur in (("CHEZ", self.PORTE), ("CONFIG", self.ici(f"{reglages.DOSSIER_CONFIG}/second.toml"))):
            remplace = mock.patch.object(reglages, nom, valeur)
            remplace.start()
            self.addCleanup(remplace.stop)

    def bloque(self, avec_nginx=False):
        m = self.machine()
        return [texte for niveau, texte in [*prerequis._porte(m, avec_nginx), *prerequis._voisines(m)] if niveau == prerequis.BLOQUE]

    def test_l_adresse_se_partage_avec_celle_de_sa_page_seulement(self):
        self.assertEqual(self.bloque(), [])
        ecrit(self.ici(f"{reglages.DOSSIER_CONFIG}/troisieme.toml"), f'prefixe = "troisieme"\n[projet]\ndepot = "/srv/trois"\n[page]\nchez = "{self.ici(self.PORTE)}"\n')
        with mock.patch.object(reglages, "CHEZ", self.ici(self.PORTE)):  # deux projets montrés dans la même page
            self.assertEqual([x for x in self.bloque() if "troisieme" in x], [])
        with mock.patch.object(reglages, "CHEZ", ""):  # sa page à lui, à la même adresse : non
            self.assertTrue(all("`[projet] domaine`" in x for x in self.bloque()) and len(self.bloque()) == 2, self.bloque())

    def test_deux_files_de_traitements_lourds_se_disent(self):
        """Chacune n'en laisse passer qu'un : à elles deux, elles en feraient deux. Sans rien régler, la file est la même."""
        self.assertEqual(list(prerequis._voisines(self.machine())), [])
        with open(self.ici(self.PORTE), "a", encoding="utf-8") as f:
            f.write('[chemins]\nverrou = "/run/lock/a-part.lock"\n')
        (niveau, texte), = prerequis._voisines(self.machine())
        self.assertEqual((niveau, [mot for mot in ("/run/lock/a-part.lock", reglages.VERROU, "`[chemins] verrou`") if mot not in texte]), (prerequis.ATTENTION, []))

    def test_la_page_doit_etre_la_et_nginx_est_a_elle(self):
        self.assertIn("`--nginx`", self.bloque(avec_nginx=True)[0])
        os.unlink(self.ici(self.PORTE))
        self.assertIn("n'existe pas", self.bloque()[0])
        with mock.patch.object(reglages, "CHEZ", "/ailleurs/porte.toml"):
            self.assertIn("n'est pas dans", self.bloque()[0])

    def test_une_version_d_avant_ne_vit_pas_a_cote_d_une_autre(self):
        """Avec deux fichiers dans /etc/atboard, sa commande ne trouverait plus le sien : on la met à jour d'abord."""
        code = self.ici("/usr/local/lib/porte-dev/courant/atboard")
        os.makedirs(f"{code}/socle")
        self.assertEqual(["mets-la à jour d'abord" in x for x in self.bloque()], [True])
        ecrit(f"{code}/socle/voisins.py", "")
        self.assertEqual(self.bloque(), [])

    def test_un_compte_a_zero_n_a_pas_de_serveur_et_celui_d_avant_s_arrete(self):
        with mock.patch.object(reglages, "RC_CAPACITY", {**reglages.RC_CAPACITY, "second": 0}):
            self.poser()
            second = reglages.RC_UNITE.format("second")
            self.assertEqual([a for a in self.appels if second in a], [f"systemctl is-enabled --quiet {second}", f"systemctl disable --now {second}"])
            self.assertTrue(any("n'a pas de serveur ici" in x for x in self.lignes))
            self.appels.clear()
            self.pannes[f"systemctl is-enabled --quiet {second}"] = (1, "", "")  # jamais activé : rien à arrêter
            self.poser()
            self.assertEqual([a for a in self.appels if second in a], [f"systemctl is-enabled --quiet {second}"])
        self.lignes.clear()
        installer._rappels(self.machine(), False)
        dit = "\n".join(self.lignes)
        self.assertTrue(f"celle de {self.PORTE}" in dit and "?projet=" not in reglages.ORIGIN and "mot de passe" not in dit, dit)

    def test_le_serveur_d_un_compte_que_les_reglages_n_ont_plus_s_eteint(self):
        """Renommé, retiré, ou jamais écrit, du temps où l'outil ajoutait un compte Claude de lui-même : la page ne le montre pas, et il tournerait toujours."""
        tourne, demarrerait, sien = (reglages.RC_UNITE.format(x) for x in ("ancien", "implicite", "second"))
        for nom in (demarrerait, sien, "autre-rc@ancien.service"):  # celui d'une autre installation n'est pas à nous
            ecrit(self.ici(f"{installer.SYSTEMD}/multi-user.target.wants/{nom}"), "")
        self.pannes["systemctl list-units"] = (0, "".join(f"{nom} loaded active running Atboard\n" for nom in (tourne, sien)), "")
        compte = f"{rendre.PYTHON} -B -c {installer.SESSIONS_DE_L_APP}"
        self.pannes[compte] = (0, "0\n", "")
        with mock.patch.object(installer, "_repondent", lambda _m: False), self.assertRaises(installer.Echec):
            installer.poser(self.machine(), False, [])
        eteints = lambda: [a for a in self.appels if a.startswith("systemctl disable") and "@" in a]  # noqa: E731
        self.assertEqual(eteints(), [])  # ratée : rien de ce qui tournait ne s'arrête
        self.poser()
        self.assertEqual(eteints(), [f"systemctl disable --now {x}" for x in (tourne, demarrerait)])
        self.assertGreater(self.appels.index(eteints()[0]), self.appels.index(f"systemctl enable {sien}"))  # à la fin : rien n'en reviendrait
        self.assertTrue(any("« ancien » n'est plus dans les réglages" in x and "est éteint" in x for x in self.lignes), self.lignes)
        for dit, combien in (("2\n", "(2)"), ("", "on ne sait pas")):  # des sessions ouvertes, ou de quoi en douter : jamais coupées en silence
            self.appels.clear()
            self.lignes.clear()
            self.pannes[compte] = (0, dit, "")
            self.poser()
            self.assertEqual(eteints(), [f"systemctl disable {x}" for x in (tourne, demarrerait)])
            self.assertTrue(any(combien in x and f"`systemctl stop {tourne}`" in x for x in self.lignes), self.lignes)
        self.pannes[compte] = (0, "0\n", "")
        self.pannes["systemctl disable"] = (1, "", "refusé")
        self.poser()
        self.assertTrue(any("ne s'éteint pas" in x for x in self.lignes))


if __name__ == "__main__":
    unittest.main()
