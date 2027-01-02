"""« Tester » par une machine jumelée : la trace entière de Chrome, rendue dans la forme de l'onglet. La machine est jouée d'ici.

    python3 -m unittest tests.test_tester_machine
"""

from unittest import mock

from atboard.jumelage import travaux
from atboard.lab import traces
from atboard.navigateur import ouvrir, profil
from atboard.tester import machine, resume
from tests.test_fonctions import AvecTrace, fil, noeud, nomme

LENTE = [*fil(1, "CrRendererMain", [noeud(1, "(root)", fichier=""), noeud(2, "construireCarte", 1, ligne=10), noeud(3, "(idle)", 1, "")], [[(3, 0), (2, 100_000), (3, 80_000), (2, 20_000), (3, 5000)]], 300_000), *nomme("Écran : Partie", 0, 120_000)]
VU = {"titre": "Mon projet", "adresse": "https://dev.example.org:8443/carte", "texte": "Prêt", "a_toucher": [], "erreurs": ["carte illisible"], "visible": True, "largeur": 1200, "hauteur": 800}


class Machine(AvecTrace):
    def test_le_meme_resume_et_dit_d_ou_il_vient(self):
        self.ecrire(LENTE)
        fiche, appels = traces.ranger(self.ici, "essai", "navigateur", machine="Mon Mac"), []
        with mock.patch.multiple(ouvrir, voulue=lambda _main: None, attendre=lambda vise, *_a, **_k: None, ouvrir=lambda *a: appels.append(("ouvrir", a[3])) or {}), \
             mock.patch.object(profil, "prendre", lambda ident, tache, suite, *_: appels.append(("profil", len(suite))) or {"trace": fiche, "avertissements": []}), \
             mock.patch.multiple(travaux, lire=lambda _ident: {}, demander=lambda _i, _t, geste, _d: appels.append((geste,)) or {**VU, "fichier": "/image.jpg"}):  # fmt: skip
            b = {"suite": [], **machine.jouer("m1", "ma-tache", [{"sorte": "toucher", "ou": "#jouer"}], "/carte")}
        self.assertEqual(appels, [("ouvrir", "/carte"), ("profil", 1), ("agir",)])
        lu = "\n".join(resume.en_clair(b)).replace("\u00a0", " ")
        for dit in ("navigateur d'une machine jumelée, profil complet", "à 0,1 s, 80 ms : construireCarte (80 ms) app.js", "construireCarte app.js:10", "Étapes nommées, le plus lourd :", "Écran : Partie", "Erreurs : 1\n│ carte illisible", "Absent : Images par seconde",
                    "Capture : /image.jpg", "à ouvrir dans la page"):
            self.assertIn(dit, lu)
        self.assertNotIn("PAS lue", lu)
        self.assertLessEqual(lu.count("\n"), 30)
        self.assertTrue(resume.detail(b, "fonctions"))

    def test_sans_machine_prete_c_est_l_onglet(self):
        with mock.patch.object(ouvrir, "machine", side_effect=travaux.Echec("pas-accorde", "pas accordée")):
            self.assertEqual(machine.prete(), "")
