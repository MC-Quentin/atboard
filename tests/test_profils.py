"""Les profils du Lab : l'arbre, les noms, le classement et la comparaison, sur des arbres dont on connaît la réponse.

    python3 -m unittest tests.test_profils
"""

import json
import random
import time
import unittest
from unittest import mock

from atboard.lab import arbre, classer, noms, profils
from atboard.lab.noms import Nom
from tests import lire
from tests.test_lab import AvecLab

CAS = json.loads(lire("tests/profils.json"))
PROTOCOLE = {"chauffe": 0, "duree": 10, "passages": 2}


def a_plat(a):
    """{chemin: (propre, appels)} d'un arbre, sans sa racine."""
    chemins = [""]
    for k in range(1, len(a.parents)):
        chemins.append(f"{chemins[a.parents[k]]}/{a.noms[k].nom}".lstrip("/"))
    return {c: (a.propre[k], a.appels[k]) for k, c in enumerate(chemins) if k}


def pousser(chemins, duree=None):
    """L'arbre de {« a/b »: propre}."""
    a = arbre.Arbre()
    for chemin, propre in chemins.items():
        k = a.chemin([Nom(x) for x in chemin.split("/")])
        a.propre[k] += propre
        a.appels[k] += 1
    if duree:
        a.fermer(duree)
    return a


def faire(passages, quand=1_767_603_600, ident="fil", duree=1_000_000, **change):
    """Un profil d'une piste : `passages` est [{« a/b »: propre}]."""
    piste = profils.Piste(ident, "Fil principal", profils.PROCESSEUR, "essai", [(pousser(p, duree), duree, 60) for p in passages], **change.pop("piste", {}))
    dit = profils.construire("app", "usage", PROTOCOLE, pistes=[piste], absents=[], conditions={"appareil": "x", "nom": "Essai"}, quand=quand)
    return {**dit, **change}


class Arbres(unittest.TestCase):
    def test_des_intervalles_a_l_arbre(self):
        for cas in CAS["intervalles"]:
            lot = [(Nom(n), d, f) for n, d, f in cas["lot"]]
            a, chevauches = arbre.des_intervalles(lot, debut=cas.get("debut"), fin=cas.get("fin"))
            vu = a_plat(a)
            self.assertEqual({c: v for c, (v, _) in vu.items()}, cas["propre"], cas["cas"])
            self.assertEqual({c: n for c, (_, n) in vu.items()}, cas["appels"], cas["cas"])
            self.assertEqual(chevauches, cas["chevauches"], cas["cas"])

    def test_la_somme_se_tient_quoi_qu_il_arrive(self):
        """Des intervalles au hasard, à cheval ou non : ce qui est attribué est exactement le temps couvert, jamais plus."""
        hasard = random.Random(7)
        for _ in range(60):
            lot = [(Nom(hasard.choice("abcd")), d := hasard.randrange(900), d + hasard.randrange(200)) for _ in range(hasard.randrange(1, 60))]
            couvert = len({t for _, d, f in lot for t in range(d, f)})
            a, _ = arbre.des_intervalles(lot)
            self.assertEqual(a.somme(), couvert)
            self.assertEqual(sum(a.appels), len(lot))
            self.assertEqual(a.fermer(2000), 0)
            self.assertEqual((a.somme(), arbre.totaux(a.parents, a.propre)[0]), (2000, 2000))
            reuni = arbre.reunir([a, a])
            for limite in (1, 3, 10, 1000):
                borne, _ = arbre.borner(reuni, limite)
                self.assertEqual([sum(c) for c in borne["propre"]], [2000, 2000])
                self.assertEqual(sum(borne["appels"]), 2 * len(lot))
                self.assertTrue(all(p < k for k, p in enumerate(borne["parents"])))

    def test_un_lot_declare_plus_long_que_le_temps_ecoule_le_dit(self):
        a = pousser({"passe": 700, "ombre": 500})
        self.assertEqual((a.fermer(1000), a.propre[0]), (200, 0))

    def test_une_pile_sans_fond_ne_fait_rien_tomber(self):
        a = arbre.Arbre()
        k = a.chemin([Nom("f")] * 5000)
        a.propre[k] += 9
        self.assertLess(len(a.parents), arbre.PROFONDEUR + 3)
        self.assertEqual(a.somme(), 9)
        lot = [(Nom(f"n{k}"), k, 10_000 + k) for k in range(5000)]
        self.assertEqual(arbre.des_intervalles(lot)[0].somme(), 14_999 - (5000 - arbre.EN_COURS))

    def test_un_gros_arbre_se_borne_vite(self):
        hasard, a = random.Random(3), arbre.Arbre()
        for _ in range(100_000):
            k = a.enfant(hasard.randrange(len(a.parents)), Nom(f"f{hasard.randrange(3000)}"))
            a.propre[k] += hasard.randrange(1000)
        debut = time.monotonic()
        borne, reunis = arbre.borner(arbre.reunir([a]), profils.NOEUDS)
        self.assertLess(time.monotonic() - debut, 15)
        self.assertGreater(reunis, 0)
        self.assertLess(len(borne["parents"]), 2 * profils.NOEUDS + 2)
        self.assertEqual(sum(borne["propre"][0]), a.somme())


class Noms(unittest.TestCase):
    def test_rien_ne_designe_quelqu_un(self):
        for dit in ("charger https://example.org/clients/jean?jeton=SECRET", "fiche jean.SECRET@example.org", "/home/SECRET/projet/a.js", "/Users/SECRET/a.js", "C:\\Users\\SECRET\\a.js",
                    "clé 7f3a9b2c4d5e SECRET"[:16], "GET /x?mot=SECRET&b=2", "file:///home/SECRET/x.js", "a\x00\x1b[31m\u202eb"):  # fmt: skip
            vu = noms.nettoyer(dit)
            self.assertNotRegex(vu, "SECRET|7f3a9b2c4d5e|[\x00-\x1f\u202e]", dit)
        self.assertEqual(noms.nettoyer("x" * 5000), "x" * noms.LONG)
        self.assertEqual([noms.nettoyer(x) for x in (None, 3, ["a"], {})], [""] * 4)
        self.assertEqual(noms.nettoyer("std::vector<int>::push_back(int&&)"), "std::vector<int>::push_back(int&&)")

    def test_un_fichier_se_reconnait_sans_dire_ou_il_est(self):
        for dit, voulu in {
            "https://dev.example.org:8443/src/moteur/a.js?t=123&jeton=SECRET#x": ("src/moteur/a.js", ""),
            "http://127.0.0.1:5173/@fs/home/jean/projet/src/a.js": ("projet/src/a.js", ""),
            "https://dev.example.org/node_modules/.vite/deps/react-dom_client.js?v=1a2b3c4d": ("node_modules/.vite/deps/react-dom_client.js", "react-dom_client"),
            "/srv/x/node_modules/.pnpm/a@1.0.0/node_modules/@scope/outil/lib/x.js": ("node_modules/@scope/outil/lib/x.js", "@scope/outil"),
            "https://example.org/assets/app-3f9a1c2b.js": ("assets/app-*.js", ""), "webpack://mon-projet/./src/a.js?1a2b": ("src/a.js", ""),
            "/usr/lib/x86_64-linux-gnu/libc.so.6": ("libc.so.6", "libc"), "node:internal/fs/utils": ("node:internal/fs/utils", "node"),
            "chrome-extension://abcdefgh/fond.js": ("", "extension du navigateur"), "/opt/client-x/a/b/c/d.js": ("b/c/d.js", ""), "C:\\Users\\jean\\p\\a.js": ("p/a.js", ""), "": ("", ""), None: ("", ""),
        }.items():  # fmt: skip
            self.assertEqual(noms.fichier(dit), voulu, dit)
        self.assertEqual(noms.fichier("file:///opt/mon-projet/src/a.js", ("/opt/mon-projet",)), ("src/a.js", ""))
        self.assertEqual(noms.fonction("", "https://example.org/a.js", 12).nom, "(anonyme, ligne 12)")


class Classer(unittest.TestCase):
    def setUp(self):
        dit = CAS["classement"]["profil"]
        self.profil, self.piste = {"noms": dit["noms"], "pistes": [dit["piste"]]}, dit["piste"]

    def test_propre_et_total_ne_se_confondent_pas(self):
        vus = classer.postes(self.profil, self.piste)
        self.assertEqual([[x["nom"], x["propre"], x["total"], x["appels"], x["image"]] for x in vus], CAS["classement"]["nom"])  # « trier » s'appelle lui-même : compté une fois
        for par in ("famille", "module", "bibliotheque"):
            self.assertEqual([[x["nom"], x["propre"], x["total"]] for x in classer.postes(self.profil, self.piste, par)], CAS["classement"][par], par)

    def test_la_somme_des_parts_fait_cent(self):
        restes = classer.reste(self.profil, self.piste)
        self.assertEqual({x["nom"]: x["propre"] for x in restes}, CAS["classement"]["reste"])
        for par in noms.GROUPES:
            self.assertAlmostEqual(sum(x["part"] for x in [*restes, *classer.postes(self.profil, self.piste, par)]), 1)

    def test_trier_et_chercher(self):
        noms_par = lambda **k: [x["nom"] for x in classer.postes(self.profil, self.piste, **k)]  # noqa: E731
        self.assertEqual(noms_par(tri="total")[0], "image")
        self.assertEqual(noms_par(tri="appels")[0], "trier")
        self.assertEqual(noms_par(cherche="MOTEUR"), ["physique"])
        with self.assertRaises(RuntimeError):
            classer.verifier("couleur", "propre")

    def test_une_valeur_se_lit(self):
        for (v, u), voulu in {(12_400, "µs"): "12,4 ms", (0.4, "µs"): "0,4 µs", (850, "µs"): "850 µs", (12_000_000, "µs"): "12 s", (3_200_000, "octets"): "3,2 Mo", (None, "µs"): "absent"}.items():
            self.assertEqual(classer.dire(v, u).replace("\u00a0", " "), voulu)


class Comparer(AvecLab):
    def comparer(self, a, b, **k):
        return classer.comparaison(faire(a), faire(b, quand=1_767_603_700), **k)

    def verdicts(self, dit):
        return {x["nom"]: x["verdict"] for x in dit["pistes"][0]["lignes"]}

    def test_ce_qui_a_grossi_maigri_paru_disparu(self):
        avant = [{"a": 100_000, "a/b": 200_000, "vieux": 50_000}] * 2
        apres = [{"a": 101_000, "a/b": 300_000, "neuf": 50_000}, {"a": 99_000, "a/b": 310_000, "neuf": 50_000}]
        dit = self.comparer(avant, apres, noeuds=True)
        self.assertEqual(self.verdicts(dit), {"b": "moins_bien", "neuf": "moins_bien", "vieux": "mieux", "a": "pas_net"})
        self.assertTrue(classer.moins_bien(dit))
        [b, *_] = dit["pistes"][0]["lignes"]
        self.assertAlmostEqual(b["ecart"], 0.105)
        self.assertEqual([x["nom"] for x in dit["pistes"][0]["lignes"] if x["disparu"]], ["vieux"])
        ecarts = dit["pistes"][0]["noeuds"]
        self.assertEqual(len(ecarts), 4)  # la racine, a, a/b, neuf
        self.assertEqual([round(x, 3) for x, _ in ecarts], [0, 0.105, 0.105, 0.05])

    def test_le_bruit_et_les_petits_ecarts_ne_comptent_pas(self):
        self.assertEqual(self.verdicts(self.comparer([{"a": 100_000}, {"a": 160_000}], [{"a": 150_000}, {"a": 170_000}])), {"a": "pas_net"})
        self.assertEqual(self.verdicts(self.comparer([{"a": 100}] * 2, [{"a": 1500}] * 2)), {"a": "pas_net"})  # quinze fois plus, et presque rien
        self.assertEqual(self.verdicts(self.comparer([{"a": 100_000}], [{"a": 900_000}])), {"a": "sans_avis"})  # un seul passage
        peu = {"piste": {"pas": 10_000}}  # 4 échantillons contre 7 : le hasard y suffit
        self.assertEqual(self.verdicts(classer.comparaison(faire([{"a": 40_000}] * 2, **peu), faire([{"a": 70_000}] * 2, **peu))), {"a": "pas_net"})

    def test_deux_durees_se_ramenent_au_temps_ecoule(self):
        dit = classer.comparaison(faire([{"a": 100_000}] * 2), faire([{"a": 200_000}] * 2, duree=2_000_000))
        self.assertEqual((dit["pistes"][0]["lignes"][0]["ecart"], self.verdicts(dit)), (0, {"a": "pas_net"}))

    def test_ce_qui_ne_se_compare_pas_dit_pourquoi(self):
        a = faire([{"a": 1}])
        for change, mot in (({"scenario": "repos"}, "scénarios"), ({"conditions": {"appareil": "y"}}, "appareils"), ({"cible": "api"}, "cibles"), ({"origine": "chrome"}, "enregistré ailleurs"),
                            ({"protocole": {**PROTOCOLE, "duree": 30}}, "durées")):  # fmt: skip
            dit = classer.comparaison(a, {**a, **change})
            self.assertFalse(dit["comparable"])
            self.assertIn(mot, " ".join(dit["obstacles"]))
        self.assertIn("aucune piste", classer.comparaison(a, faire([{"a": 1}], ident="gpu"))["obstacles"][0])


class Ranger(AvecLab):
    def test_trop_de_noms_les_plus_gros_restent(self):
        with mock.patch.object(profils, "NOMS", 5):
            p = faire([{**{f"f{k}": 10 for k in range(30)}, "racine/gros": 500_000, "racine/moyen": 300_000}])
        [piste] = p["pistes"]
        vus = {x["nom"]: x["propre"] for x in classer.postes(p, piste)}
        self.assertEqual((len(p["noms"]), vus["gros"], vus["moyen"], vus["racine"]), (5, 500_000, 300_000, 0))
        self.assertEqual(sum(vus.values()), 800_300)  # ce qui est réuni reste compté

    def test_un_profil_se_retrouve_et_ne_touche_pas_aux_releves(self):
        from atboard.lab import releves

        un, deux = profils.ranger(faire([{"a": 5}])), profils.ranger(faire([{"a": 6}], quand=1_767_603_700))
        self.assertEqual((profils.trouver("dernier")["id"], profils.trouver("precedent", deux)["id"], profils.trouver(un["id"][:15])["id"]), (deux["id"], un["id"], un["id"]))
        self.assertEqual(releves.liste(), [])  # ce que lirait une version qui ne connaît pas les profils
        for mot in ("", "../../cle", "20990101", None):
            with self.assertRaises(RuntimeError):
                profils.trouver(mot)
        with self.assertRaises(RuntimeError):
            profils.trouver("precedent", un)
        profils.ranger({**un, "v": 99})
        self.assertIsNone(profils.lire(un["id"]))  # un format d'après : il ne se devine pas

    def test_les_plus_vieux_s_en_vont(self):
        for k in range(profils.GARDES + 5):
            profils.ranger(faire([{"a": 1}], quand=1_767_603_600 + k))
        self.assertEqual(len(profils.liste()), profils.GARDES)


if __name__ == "__main__":
    unittest.main()
