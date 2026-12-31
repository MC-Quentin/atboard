"""L'explorateur (atboard/impact/explorer.py) : dossiers, recherche, fichiers, secrets, notes, composants, et le graphe que donne un projet.

    python3 -m unittest tests.test_explorateur
"""

import os
import re
import time
import unittest
import urllib.parse
from unittest import mock

from atboard.impact import calcul, explorer, graphe, lieux, portee, routes, secret
from atboard.memoire import arbre
from atboard.socle import cache, commun, modules
from tests import lire
from tests.test_impact import PROJET_INVENTE, AvecIndex
from tests.test_notes import Depot
from tests.test_page import AvecService

AUTRE, MEMBRE, INCONNU = "autre-admis-0123456789", "membre-0123456789abc", "inconnu-0123456789"
# Des secrets inventés, assemblés ici : écrits d'un bloc, ils passeraient pour de vrais.
JETON, CLE, MOT = "gh" + "p_" + "aB3dE5" * 6, "-----BEGIN " + "PRIVATE KEY-----", "q7Rk" + "2vXw9LmTz4"


class Secret(unittest.TestCase):
    def test_d_apres_son_nom(self):
        for chemin in (".env", "app/.env.production", "a/prod.env", "id_ed25519", "tls/site.key", "tls/site.PEM", "infra/prod.tfvars", ".netrc", "credentials.json", "Secrets.yml", "service-account-prod.json"):
            self.assertTrue(secret.par_son_nom(chemin), chemin)
        for chemin in (".env.example", "a/.env.sample", "id_ed25519.pub", "docs/secrets.md", "src/secret.py", "src/key.ts", "environnement.md", "src/credentials.ts"):
            self.assertFalse(secret.par_son_nom(chemin), chemin)

    def test_d_apres_son_texte(self):
        for texte, extension, ligne in (
            (f"a\n{CLE}\nMII", "", 2), (f"x = 1\n\njeton({JETON!r})", ".py", 3), (f'PASSWORD = "{MOT}"', ".py", 1), (f"db:\n  password: {MOT}\n", ".yml", 2), (f"export API_KEY={MOT}", "", 1),
            (f"url = 'postgres://app:{MOT}@example.org/base'", ".py", 1), (f'{{"client_secret": "{MOT}"}}', ".json", 1),
        ):  # fmt: skip
            self.assertEqual((secret.dans_le_texte(texte, extension) or ("", 0))[1], ligne, texte)
        for texte in ('token = request.headers["Authorization"]', "password: string;", 'PASSWORD = "changeme-1234"', "API_KEY=your_key_here_123", "postgres://user:password@localhost", 'secret = "un mot de passe à choisir"', "token = os.environ.get('JETON_1234567')", "const token = lireLeJeton2(abc)"):
            self.assertIsNone(secret.dans_le_texte(texte, ".py"), texte)

    def test_un_texte_fait_pour_couter_cher_se_lit_d_un_trait(self):
        debut = time.process_time()
        for texte in ("password" * 60000, "password " * 50000, "://" * 170000, "://a:" * 100000, "eyJ" * 170000, "eyJaaaaaaaaaaaaaaaa." * 25000, "token=" * 80000, "token='" + "a1" * 250000, "secret" + "-" * 500000, "-----BEGIN " * 45000, "api_key = \"" * 45000):
            secret.dans_le_texte(texte, ".env")
        self.assertLess(time.process_time() - debut, 10)  # moins d'une seconde d'ordinaire


class GrapheDuProjet(AvecIndex):
    """Un module donne un graphe calculé par ses propres outils (docs/modules.md)."""

    FICHIERS = {**PROJET_INVENTE, "go/a.go": "package a\n", "go/b.go": "package b\n", "go/c.go": "package c\n"}

    def avec(self, graphe_dit, fichiers=None, nom="c", **plus):
        with mock.patch.object(modules, "branches", lambda _: True), mock.patch.object(modules, "rassembler", lambda *_, **__: [{"graphe": graphe_dit, **plus}]):
            return self.index(fichiers or self.FICHIERS, nom=nom)

    def test_il_remplace_ce_que_l_outil_lirait(self):
        i = self.avec({"source": "un outil", "liens": {"go/a.go": ["go/b.go", "api"], "api/routes.py": ["seul/a.py"], "api/base.py": []}, "supposes": {"go/a.go": ["go/c.go", "go/b.go"]}})
        self.assertEqual(i.liens["go/a.go"], ((lieux.PROJET, "go/b.go"), (lieux.PROJET, "api/"), (lieux.GRAPHE, "go/c.go")))
        self.assertEqual(i.liens["api/routes.py"], ((lieux.PROJET, "seul/a.py"),))  # et non l'import qu'on y lirait
        self.assertEqual(i.liens["tests/test_routes.py"], ((lieux.IMPORT, "api/routes.py"),))  # il n'en dit rien : lu ici
        vu = i.fiche("go/a.go")
        self.assertEqual((vu["langue"], vu["lue"], vu["utilise"][0]), ("Go", True, {"chemin": "go/b.go", "genre": lieux.PROJET, "raison": "un outil"}))
        self.assertEqual(self.mesurer("go/b.go", index=i)["non_lus"], [{"langue": "Go", "ici": 1, "depot": 3}])  # a.go, lui, est connu

    def test_il_ne_fait_foi_que_de_ce_qui_n_a_pas_change(self):
        vieux = "a" * 40
        self.git.commit(vieux, {**self.FICHIERS, "go/a.go": "package avant\n", "api/routes.py": "x = 1\n", "parti.go": ""})
        i = self.avec({"commit": vieux, "liens": {"go/a.go": ["go/b.go"], "go/b.go": ["go/c.go", "parti.go"], "api/routes.py": ["seul/a.py"], "parti.go": ["go/a.go"]}})
        self.assertEqual(i.liens["go/a.go"], ((lieux.GRAPHE, "go/b.go"),))  # changé depuis, et l'outil ne lit pas ce langage : supposé
        self.assertEqual(i.liens["go/b.go"], ((lieux.PROJET, "go/c.go"),))
        self.assertEqual(i.liens["api/routes.py"], ((lieux.IMPORT, "api/base.py"),))  # changé depuis : l'outil le lit
        self.assertFalse(i.fiche("go/a.go")["lue"])

    def test_mal_ecrit_il_se_laisse_de_cote(self):
        dits, seul = [], self.index(self.FICHIERS, nom="s").liens
        with mock.patch.object(commun, "dire", dits.append), mock.patch.object(arbre, "fichiers", side_effect=[arbre.fichiers(self.git.commit("c", self.FICHIERS)), RuntimeError("inconnu")]):
            self.assertEqual(self.avec({"commit": "b" * 40, "liens": {"go/a.go": ["go/b.go"]}}).liens, seul)
        self.assertIn("graphe laissé de côté", dits[0])
        for faux in ([], "x", {"liens": [1]}, {"liens": {"go/a.go": "go/b.go", "../x": ["go/a.go"]}}, {"commit": "HEAD", "liens": {"go/a.go": ["go/b.go"]}}, {"liens": {"go/a.go": ["../../etc", 3, None, "go/a.go", "absent"]}}):
            self.assertEqual(self.avec(faux).liens, seul, faux)

    def test_l_exemple_du_guide(self):
        bloc = next(b for b in re.findall(r"```python\n(.*?)```", lire("docs/modules.md"), re.S) if '"graphe"' in b)
        espace = {"modules": modules, "open": mock.mock_open(read_data='{"commit": null, "liens": {"go/a.go": ["go/b.go"]}}')}
        with mock.patch.object(modules, "_branches", {"impact": []}):
            exec(compile(bloc, "docs/modules.md", "exec"), espace)
        self.assertEqual(self.avec(espace["graphe"]("c", ())["graphe"]).liens["go/a.go"], ((lieux.PROJET, "go/b.go"),))

    def test_cent_mille_liens(self):
        gros = {f"d{n % 100}/f{n}.zig": str(n) for n in range(10000)}
        dit = {"liens": {c: [f"d{(k := (n * 7 + x) % 10000) % 100}/f{k}.zig" for x in range(1, 11)] for n, c in enumerate(gros)}}
        debut = time.process_time()
        i = self.avec(dit, gros)
        i.composants()
        self.assertLess(time.process_time() - debut, 15)  # une seconde d'ordinaire
        self.assertGreater(sum(map(len, i.liens.values())), 99000)


class Explorateur(AvecService):
    enregistrer, git, tache = Depot.enregistrer, Depot.git, Depot.tache
    NOTES = {**PROJET_INVENTE, "docs/plan.md": "# Le plan\n\n[la base](../api/base.py) et `routes.py`, dans `api/routes.py`.\n", "prod/.env": f"MOT={MOT}\n", "web/cle.js": f'const token = "{MOT}";\n', "web/é <b>.js": "a\r\nb\n"}

    def setUp(self):
        AvecService.setUp(self)
        for cible, nom, valeur in ((modules, "_routes", []), (modules, "_charges", True), (calcul, "_rates", cache.Recents(9)), (graphe, "_gardes", {}), (explorer, "_arbres", cache.Recents(3)), (explorer, "_changes", cache.Recents(9))):
            patch = mock.patch.object(cible, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)
        Depot.setUp(self)
        with open(f"{self.racine}/image.bin", "wb") as f:
            f.write(b"\x89PNG\0\0")
        with open(f"{self.racine}/gros.txt", "w", encoding="utf-8") as f:
            f.write("ligne\n" * 100000)
        with open(f"{self.racine}/long.js", "w", encoding="utf-8") as f:
            f.write("x" * 5000 + "\ny")
        self.git("update-index", "--add", "--cacheinfo", f"160000,{'c' * 40},sous-module")
        os.symlink("/etc/passwd", f"{self.racine}/lien")
        self.git("add", "image.bin", "gros.txt", "long.js", "lien")
        self.git("commit", "-q", "-m", "Des fichiers à part")
        routes.brancher()
        self.tache("une", {"api/base.py": "x = 2\n", "seul/a.py": None, "neuf/n.py": "import api.base\n", "web/cle.js": "rien\n"})

    def lire(self, quoi, token="proprietaire-0123456789", **demande):
        return self.ask("GET", f"explorateur/{quoi}{'?' + urllib.parse.urlencode(demande) if demande else ''}", token)

    def test_au_proprietaire_seul(self):
        for quoi in (*explorer.ADRESSES, "rien"):
            self.assertEqual([self.lire(quoi, token, chemin="api/base.py")[0] for token in (AUTRE, MEMBRE, INCONNU)], [403, 403, 401], quoi)
        self.assertEqual((len(graphe._gardes), len(explorer._arbres)), (0, 0))  # rien n'a été lu pour eux

    def test_un_dossier_a_la_fois(self):
        code, vu = self.lire("dossier")
        self.assertEqual((code, vu["commit"], vu["total"], vu["changes"]), (200, self.git("rev-parse", "HEAD"), len(self.NOTES) + 3, []))
        self.assertEqual([(x["nom"], x["fichiers"]) for x in vu["dossiers"]][:2], [("api", 3), ("docs", 1)])
        self.assertEqual([x["nom"] for x in vu["fichiers"] if x.get("ailleurs")], ["lien", "sous-module"])
        self.assertEqual([x["nom"] for x in self.lire("dossier", chemin="paquets/ui/src")[1]["fichiers"]], ["bouton.test.ts", "bouton.ts", "index.ts"])
        self.assertEqual([self.lire("dossier", chemin=c)[0] for c in ("absent", "api/base.py", "..", "../etc", "/etc", "api/../api")], [404] * 6)

    def test_ce_qu_une_tache_change(self):
        vu = self.lire("dossier", branche="tache/une")[1]
        self.assertEqual({x["chemin"]: x["geste"] for x in vu["changes"]}, {"api/base.py": "change", "neuf/n.py": "ajoute", "seul/a.py": "retire", "web/cle.js": "change"})
        self.assertEqual({x["nom"]: x["touches"] for x in vu["dossiers"] if x["touches"]}, {"api": 1, "neuf": 1, "seul": 1, "web": 1})
        self.assertEqual(self.lire("dossier", tete=vu["commit"], chemin="seul")[1]["fichiers"], [{"nom": "a.py", "geste": "retire"}])
        code, fichier = self.lire("fichier", tete=vu["commit"], chemin="api/base.py")
        self.assertEqual((code, fichier["texte"], fichier["change"]), (200, "x = 2\n", {"geste": "change", "etat": "texte", "lignes": [["-", "x = 1"], ["+", "x = 2"]], "coupe": False}))
        fichier = self.lire("fichier", tete=vu["commit"], chemin="seul/a.py")[1]
        self.assertEqual((fichier["etat"], fichier["change"]["lignes"]), ("parti", [["-", "y = 2"]]))
        self.assertIsNone(self.lire("fichier", chemin="api/base.py")[1]["change"])

    def test_chercher_par_le_nom(self):
        self.assertEqual(self.lire("recherche", mot="ROUTES")[1]["resultats"], ["api/routes.py", "tests/test_routes.py"])
        self.assertEqual(self.lire("recherche", mot="ui bouton")[1]["total"], 2)
        self.assertEqual([self.lire("recherche", mot=mot)[1]["resultats"] for mot in ("", "e <B>", "x" * 9000)], [[], ["web/é <b>.js"], []])

    def test_ce_qui_ne_s_ouvre_pas_se_dit(self):
        etats = {c: self.lire("fichier", chemin=c)[1] for c in ("image.bin", "gros.txt", "lien", "sous-module", "long.js", "web/é <b>.js")}
        self.assertEqual({c: (x["etat"], x.get("octets")) for c, x in etats.items()}, {"image.bin": ("binaire", 6), "gros.txt": ("gros", 600000), "lien": ("ailleurs", None), "sous-module": ("ailleurs", None), "long.js": ("texte", 5002), "web/é <b>.js": ("texte", 5)})
        self.assertEqual([c for c, x in etats.items() if "texte" in x], ["long.js", "web/é <b>.js"])
        self.assertEqual((etats["long.js"]["rognees"], len(etats["long.js"]["texte"]), etats["web/é <b>.js"]["texte"]), (1, explorer.LIGNE + 4, "a\nb\n"))

    def test_un_secret_attend_une_confirmation(self):
        for chemin, ligne in (("prod/.env", 0), ("web/cle.js", 1)):
            code, vu = self.lire("fichier", chemin=chemin)
            self.assertEqual((code, vu["etat"], vu["ligne"]), (200, "secret", ligne), chemin)
            self.assertNotIn(MOT, repr(vu))
            self.assertIn(MOT, self.lire("fichier", chemin=chemin, montrer=1)[1]["texte"])
        vu = self.lire("fichier", branche="tache/une", chemin="web/cle.js")[1]  # la tâche l'a retiré : il est encore dans ce qui change
        self.assertEqual((vu["etat"], vu["change"]), ("texte", {"geste": "change", "etat": "secret"}))
        self.assertIn(MOT, repr(self.lire("fichier", branche="tache/une", chemin="web/cle.js", montrer=1)[1]["change"]))

    def test_autour_d_un_fichier(self):
        code, vu = self.lire("liens", chemin="api/base.py")
        self.assertEqual((code, [(x["chemin"], x["composant"]) for x in vu["utilise_par"]], [x["chemin"] for x in vu["notes"]]), (200, [("api/routes.py", "api")], ["docs/plan.md"]))
        self.assertEqual([x["chemin"] for x in self.lire("liens", chemin="api/routes.py")[1]["notes"]], ["docs/plan.md"])
        self.assertEqual(self.lire("liens", chemin="docs/plan.md")[1]["notes"], [])
        self.assertEqual([x["sujet"] for x in self.lire("histoire", branche="tache/une", chemin="api/base.py")[1]["commits"]], ["Tâche une", "Les notes"])
        self.assertEqual([x["sujet"] for x in self.lire("histoire", branche="tache/une", chemin="seul/a.py")[1]["commits"]][:1], ["Tâche une"])

    def test_les_composants_et_leurs_liens(self):
        code, vu = self.lire("composants", branche="tache/une")
        siens = {x["nom"]: x for x in vu["composants"]}
        self.assertEqual((code, siens["api"]["fichiers"], siens["api"]["langue"], siens["api"]["touches"], siens["paquets/ui"]["paquet"]), (200, 3, "Python", 1, "@x/ui"))
        liens = {(x["de"], x["vers"]): (x["surs"], x["supposes"]) for x in vu["liens"]}
        self.assertEqual((liens["taches", "api"], liens["paquets/site", "paquets/ui"], liens["paquets/outil", "paquets/site"]), ((1, 0), (0, 1), (0, 1)))
        self.assertEqual(self.lire("entre", de="tests", vers="api")[1], {"liens": [{"de": "tests/test_routes.py", "vers": "api/routes.py", "genre": "import", "raison": ""}], "total": 1})
        self.assertEqual(self.lire("entre", de="api", vers="tests")[1]["total"], 0)

    def test_pas_encore_pret_se_dit(self):
        with mock.patch.object(explorer, "PATIENCE", 0), mock.patch.object(calcul, "_mesurer", lambda *_: time.sleep(.2)):
            self.assertEqual([self.lire(quoi, chemin="api/base.py") for quoi in ("liens", "composants")], [(202, {"etat": "en_cours"})] * 2)
        self.assertEqual(self.lire("fichier", chemin="api/base.py")[0], 200)  # le fichier, lui, n'attend pas

    def test_une_adresse_fabriquee_ne_lit_rien(self):
        for tete in ("HEAD", "tache/une", "--help", "a" * 40, "b" * 40 + "^"):
            self.assertEqual([self.lire(quoi, tete=tete, chemin="api/base.py")[0] for quoi in explorer.ADRESSES], [404] * 7, tete)
        for branche in ("absente", "--help", "../HEAD", "tache/une^{commit}", "tache/une\n", "a b"):
            self.assertEqual(self.lire("dossier", branche=branche)[0], 404, branche)
        for chemin in ("../../../etc/passwd", "/etc/passwd", "api", "api/./base.py", "HEAD:api/base.py", "api/base.py\0", ""):
            self.assertEqual([self.lire(quoi, chemin=chemin)[0] for quoi in ("fichier", "liens", "histoire")], [404] * 3, chemin)

    def test_git_muet_se_dit_sans_rien_reveler(self):
        with mock.patch.object(arbre, "tete", side_effect=RuntimeError("fatal: /un/chemin/de/la/machine")):
            self.assertEqual(self.lire("dossier"), (500, {"erreur": "le dépôt ne se lit pas pour l'instant"}))


class DixMille(AvecIndex):
    def test_la_page_ne_recoit_jamais_la_liste_entiere(self):
        gros = {f"d{n % 50}/s{n % 7}/fichier-{n}.ts": "" for n in range(10000)} | {f"plat/f{n}.txt": "" for n in range(3000)}
        commit = self.git.commit("c" * 40, gros)
        with mock.patch.object(arbre, "tete", lambda: commit), mock.patch.object(arbre, "changements", lambda *_: []), mock.patch.object(explorer, "_arbres", cache.Recents(3)), mock.patch.object(explorer, "_changes", cache.Recents(3)):
            debut = time.process_time()
            demander = lambda quoi, **x: explorer.ADRESSES[quoi](lambda cle: x.get(cle, ""))[1]  # noqa: E731
            racine, plat, vus = demander("dossier"), demander("dossier", chemin="plat"), demander("recherche", mot="fichier")
            for n in range(20):
                demander("recherche", mot=f"fichier-{n}")
            self.assertLess(time.process_time() - debut, 5)  # moins d'une seconde d'ordinaire
        self.assertEqual((racine["total"], len(racine["dossiers"]), len(plat["fichiers"]), plat["de_plus"]), (13000, 51, explorer.ENTREES, 3000 - explorer.ENTREES))
        self.assertEqual((vus["total"], len(vus["resultats"])), (10000, explorer.TROUVES))


if __name__ == "__main__":
    unittest.main()
