"""De quelle version vient un profil, dans quelles conditions, et ce qui change de l'un à l'autre : le choix dans la page, la fiche, `trace comparer`, et la
marche entière d'un agent, de main à sa tâche. Aucun Chrome ici : un faux navigateur, et des piles faites à la main.

    python3 -m unittest tests.test_profils_compares"""

import contextlib
import gzip
import io
import json
import time
import unittest

from atboard.apercu import commande as voir
from atboard.jumelage import registre
from atboard.lab import commande as commande_lab
from atboard.lab import comparer_traces, fiches, routes, traces, visee
from atboard.navigateur import commande, enregistrer, ouvrir
from atboard.socle import reglages
from tests.avec_jumelage import JETON
from tests.avec_navigateur import APP, AvecNavigateur
from tests.test_fonctions import fil, noeud
from tests.test_lab_file import Depot, git
from tests.test_pr import regler
from tests.test_traces import MOI, AvecTraces

RACINE = noeud(1, "(root)", fichier="")


def profil(temps, fichier="app-1a2b3c4d5.js", ligne=10, tid=1, nom="CrRendererMain", pas=100, duree=1_000_000):
    """Un fil d'une seconde : chaque fonction de `temps` y tourne tant de µs, puis il se repose."""
    noeuds = [RACINE, *(noeud(k, f, 1, fichier, ligne + k) for k, f in enumerate(temps, 2)), noeud(99, "(idle)", 1, "")]
    lot = [(k, pas) for k, us in enumerate(temps.values(), 2) for _ in range(us // pas)]
    lot += [(99, pas)] * ((duree - sum(temps.values())) // pas)
    return fil(tid, nom, noeuds, [lot], duree)


class AvecProfils(AvecTraces):
    def profiler(self, evenements, nom="essai", **plus):
        ici = traces.neuf()
        with gzip.open(ici, "wb") as f:
            f.write(json.dumps(evenements).encode())
        try:
            return fiches.ranger(ici, nom, "import", **plus)
        finally:
            traces.jeter(ici)

    def atboard(self, *argv):
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(sortie):
            code = commande_lab.cmd_lab(["trace", *argv])
        return code, sortie.getvalue()


class Conditions(AvecProfils):
    def test_ce_que_la_trace_dit_d_elle_meme(self):
        dit = self.profiler({"traceEvents": profil({"a": 1000}), "metadata": {"product-version": "Chrome/150.0.1.2", "cpuThrottling": 4, "networkThrottling": "Slow 4G", "autre": "/home/quelqu-un"}})
        self.assertEqual((dit["duree"], dit["navigateur"], dit["reduite"], dit["ralenti"]), (1.0, "Chrome/150.0.1.2", None, "processeur ralenti 4 fois, réseau ralenti (Slow 4G)"))
        self.assertNotIn("quelqu-un", json.dumps(dit))
        muette = self.profiler(profil({"a": 1000}))
        self.assertEqual((muette["navigateur"], muette["machine"], muette["commit"], muette["version"]), ("", "", None, ""))
        self.assertIn("version inconnue · machine inconnue · navigateur inconnu · 1,0 s", self.atboard("voir")[1])
        self.assertEqual(self.profiler({"metadata": {"product-version": "X/1"}, "traceEvents": profil({"a": 1000})}, navigateur="Chrome/9")["navigateur"], "Chrome/9")  # ce que dit la machine passe avant

    def test_une_construction_reduite_se_reconnait_a_ses_colonnes(self):
        for colonne, attendu in ((40_000, True), (3, False)):
            noeuds = [noeud(k, f"f{k}", 1 if k > 1 else None) for k in range(1, 30)]
            for n in noeuds:
                n["callFrame"]["columnNumber"] = colonne
            self.assertIs(self.profiler(fil(1, "CrRendererMain", noeuds, [[(2, 0), (3, 100)]], 1000))["reduite"], attendu)

    def test_ce_qui_ne_se_lit_pas_au_terminal_se_garde_quand_meme(self):
        dit = self.profiler({"traceEvents": [{"ph": "P", "name": "ProfileChunk", "ts": 5, "args": 3}]})
        self.assertIsNone(dit["duree"])
        self.assertEqual(len(traces.liste()), 1)


class Versions(Depot, AvecProfils):
    """La version d'un profil est un nom que la page choisit dans une liste ; le serveur en tire le commit."""

    def setUp(self):
        super().setUp()
        self.planter()
        self.poser(voir.github, "github_prs", lambda: self.prs)
        self.poser(reglages, "APP_MAIN", "127.0.0.1:3000")
        self.prs, self.sha = [], self.tache("tri")

    def envoyer(self, version):
        brut = json.dumps(profil({"a": 1000})).encode()
        return self.importer(brut, MOI, **({} if version is None else {"X-atboard-Version": version}))

    def test_la_page_propose_main_et_les_taches(self):
        self.assertEqual(self.ici("etat")[1]["choix"], {"versions": ["main", "tri"], "seule": ""})
        self.poser(reglages, "APP_MAIN", "")
        self.assertIn("pas d'aperçu", self.ici("etat")[1]["choix"]["seule"])

    def test_un_fichier_importe_est_de_la_version_qu_on_dit(self):
        main = git(self.depot, "rev-parse", "HEAD")
        for dite, version, commit, branche, dit_la in ((None, "main", main, "main", True), ("main", "main", main, "main", True), ("tri", "tri", self.sha, "tache/tri", True), ("inconnue", "", None, None, False)):
            code, vu = self.envoyer(dite)
            self.assertEqual(code, 200, vu)
            self.assertEqual([vu["trace"][k] for k in ("version", "commit", "branche", "dite")], [version, commit, branche, dit_la])
        self.assertIn("version inconnue", vu["trace"]["conditions"])

    def test_rien_d_autre_qu_un_nom_de_la_liste(self):
        combien = len(traces.liste())
        for mauvais in (self.sha, "tache/tri", "https%3A%2F%2Fexample.com", "..%2Ftri", "HEAD", "#1", "%2D%2Dupload-pack"):
            self.assertEqual(self.envoyer(mauvais)[0], 400, mauvais)
            self.assertRaisesRegex(RuntimeError, "aucune tâche", visee.choisie, mauvais)
        self.assertEqual(len(traces.liste()), combien)

    def test_la_version_d_une_tache_est_celle_que_montre_voir(self):
        self.prs = [{"number": 7, "state": "OPEN", "headRefName": "tache/tri", "headRefOid": self.sha, "isCrossRepository": False}]
        self.commiter(self.dans, "pas encore poussé")
        self.assertEqual(visee.choisie("tri")["commit"], self.sha)  # la tête de sa PR
        self.prs = [{**self.prs[0], "isCrossRepository": True}]  # une PR venue d'ailleurs, du même nom de branche
        self.assertEqual(visee.choisie("tri")["commit"], git(self.dans, "rev-parse", "HEAD"))
        git(self.depot, "worktree", "add", "-q", "-b", "tache/vide", f"{self.racine}/vide")
        self.assertEqual(visee.choisie("vide")["vue"], "main")  # rien à elle encore

    def test_au_terminal_toute_version_du_projet(self):
        ici = f"{self.tmp.name}/t.json"
        with open(ici, "w", encoding="utf-8") as f:
            json.dump(profil({"a": 1000}), f)
        for version, commit in (((), git(self.depot, "rev-parse", "HEAD")), (("--version", self.sha), self.sha), (("--version", "inconnue"), None)):
            code, dit = self.atboard("importer", ici, *version, "--json")
            self.assertEqual((code, json.loads(dit)["trace"]["commit"]), (0, commit))
        self.assertNotEqual(self.atboard("importer", ici, "--version", "e" * 40)[0], 0)


class Comparer(AvecProfils):
    def deux(self, un, autre, **plus):
        meme = {"machine": "Portable", "navigateur": "Chrome/150.0.1.2", "commit": "a" * 40, "version": "main"}
        self.avant = self.profiler(un, "avant", **{**meme, **plus.pop("avant", {})})
        time.sleep(0.02)
        self.apres = self.profiler(autre, "après", **{**meme, "commit": "b" * 40, "version": "tri", **plus.pop("apres", {})})
        code, dit = self.atboard("comparer", self.avant["id"], "dernier", "--json", *plus.pop("argv", ()))
        self.assertEqual(code, 0, dit)
        return json.loads(dit)

    def test_ce_qui_sort_du_bruit_et_rien_d_autre(self):
        dit = self.deux(profil({"lourde": 100_000, "stable": 200_000, "partie": 50_000}), profil({"lourde": 160_000, "stable": 203_000, "neuve": 30_000}, "app-9z8y7x6w5.js", 400))
        [f] = dit["fils"]
        self.assertEqual([(x["fonction"], x["propre"]["avant"], x["propre"]["apres"], x["seule"]) for x in f["fonctions"]],
                         [("lourde app-*.js", 0.1, 0.16, ""), ("partie app-*.js", 0.05, 0, "avant"), ("neuve app-*.js", 0, 0.03, "apres")])  # fmt: skip
        self.assertEqual((f["tues"], dit["ecarts"], dit["conditions"]), (1, True, []))
        texte = self.atboard("comparer", self.avant["id"], self.apres["id"])[1]
        self.assertIn("  10,0 → 16,0   +6,0", texte)
        self.assertIn("bruit d'échantillonnage", texte)
        self.assertIn("un seul passage de chaque côté", texte)
        self.assertIn("compare/calltree/?profiles[]=", texte)
        self.assertNotIn("stable", texte)

    def test_le_bruit_depend_du_nombre_d_echantillons(self):
        fin = self.deux(profil({"f": 10_000}), profil({"f": 16_000}))
        self.assertTrue(fin["fils"][0]["fonctions"])
        gros = self.deux(profil({"f": 10_000}, pas=2000), profil({"f": 16_000}, pas=2000))  # cinq échantillons contre huit
        self.assertEqual((gros["fils"][0]["fonctions"], gros["ecarts"]), ([], False))
        self.assertGreater(gros["fils"][0]["occupe"]["bruit"], fin["fils"][0]["occupe"]["bruit"])

    def test_rapporte_a_la_duree(self):
        dit = self.deux(profil({"f": 100_000}), profil({"f": 200_000}, duree=2_000_000))
        self.assertEqual(dit["fils"][0]["fonctions"], [])
        self.assertIn("durées très inégales : 1,0 s avant, 2,0 s après", dit["conditions"])

    def test_le_total_compte_une_recursion_une_fois(self):
        def pile(us):
            noeuds = [RACINE, noeud(2, "a", 1), noeud(3, "b", 2), noeud(4, "a", 3), noeud(99, "(idle)", 1, "")]
            return fil(1, "CrRendererMain", noeuds, [[(4, 100)] * (us // 100) + [(99, 100)] * ((1_000_000 - us) // 100)], 1_000_000)

        dit = self.deux(pile(100_000), pile(300_000))
        vus = {x["fonction"]: (x["propre"]["apres"], x["total"]["apres"]) for x in dit["fils"][0]["fonctions"]}
        self.assertEqual(vus, {"a app.js": (0.3, 0.3), "b app.js": (0, 0.3)})

    def test_les_workers_se_retrouvent_par_ce_qu_ils_font(self):
        worker = lambda tid, **temps: profil(temps, tid=tid, nom="DedicatedWorker thread")  # noqa: E731
        dit = self.deux([*profil({"a": 1000}), *worker(2, trier=400_000), *worker(3, lire=300_000)], [*profil({"a": 1000}), *worker(2, lire=500_000), *worker(3, trier=400_000), *worker(4, neuf=100_000)])
        self.assertEqual([[x["fonction"] for x in f["fonctions"]] for f in dit["fils"]], [["lire app-*.js"], [], []])
        self.assertEqual((dit["seuls_avant"], [x["occupe"] for x in dit["seuls_apres"]]), ([], [0.1]))
        self.assertEqual(len(json.loads(self.atboard("comparer", self.avant["id"], self.apres["id"], "--fil", "principal", "--json")[1])["fils"]), 1)

    def test_des_conditions_differentes_se_disent_en_tete(self):
        dit = self.deux(profil({"a": 1000}), profil({"a": 1000}), apres={"machine": "Fixe", "navigateur": "Firefox/3", "reduite": True, "commit": "a" * 40}, avant={"reduite": False, "navigateur": "", "coupee": True})
        for mot in ("machine : Portable avant, Fixe après", "navigateur : pas connu avant", "construction réduite contre", "avant est incomplet", "même commit"):
            self.assertIn(mot, " | ".join(dit["conditions"]))
        self.assertIn("Attention, machine : Portable avant, Fixe après.", self.atboard("comparer", self.avant["id"], self.apres["id"])[1])
        proche = comparer_traces.conditions({**self.avant, "navigateur": "Chrome/150.1", "coupee": False}, {**self.avant, "navigateur": "Chrome/150.2", "coupee": False, "commit": None})
        self.assertEqual(proche, [])

    def test_ce_qui_ne_se_compare_pas(self):
        seule = self.profiler(profil({"a": 1000}))["id"]
        for argv, mot in (((seule, seule), "deux fois la même"), ((seule, "reference"), "gardée pour référence"), ((seule, "20200101-000000-aaaa"), "aucune trace")):
            code, dit = self.atboard("comparer", *argv, "--json")
            self.assertEqual((code != 0, mot in dit), (True, True), dit)
        autre = self.profiler([{"ph": "X", "name": "x", "ts": 1, "pid": 1, "tid": 1}])["id"]
        self.assertIn("aucune pile", self.atboard("comparer", seule, autre, "--json")[1])

    def test_dans_la_page_un_lien_et_une_reference(self):
        self.deux(profil({"a": 1000}), profil({"a": 2000}))
        ici = f"trace-comparer/{self.avant['id']}/{self.apres['id']}"
        self.assertEqual(self.lire(ici)[0], 302)
        self.assertNotEqual(self.lire(ici, "autre-admis-0123456789")[0], 302)
        self.assertEqual([self.lire(f"trace-comparer/{x}")[0] for x in ("a/b", "../x/y", self.avant["id"])], [404] * 3)
        code, dit = self.ici("trace-reference", {"trace": self.avant["id"]})
        self.assertEqual((code, dit["trace"]["reference"], traces.trouver("reference")["id"]), (200, True, self.avant["id"]))
        self.assertEqual(self.ici("trace-reference", {"trace": self.avant["id"], "retirer": True})[1]["trace"]["reference"], False)
        self.assertEqual(self.ici("trace-reference", {"trace": "x"}, token="autre-admis-0123456789")[0], 403)


class DeBoutEnBout(Depot, AvecNavigateur):
    """La tâche, main, le faux navigateur : tout est vrai sauf Chrome."""

    def setUp(self):
        super().setUp()
        self.planter()
        regler(self, LAB=True, STATE=self.tmp.name)
        for ou, nom, valeur in ((voir.github, "github_prs", lambda: []), (ouvrir, "REGARD", 0.05), (enregistrer, "_ou", {"etape": ""}), (enregistrer, "REGARD", 0.05), (routes, "_preparer", self.preparer)):
            self.poser(ou, nom, valeur)
        self.addCleanup(enregistrer._arret.set)
        self.demandes = []

    def preparer(self, sha):
        self.demandes.append(sha)
        self.servir(sha, "preparation", etape="construction")
        return sha, None

    def jusqua(self, etape):
        fin = time.monotonic() + 6
        while (vu := enregistrer.etat())["etape"] != etape:
            self.assertLess(time.monotonic(), fin, vu)
            time.sleep(0.02)
        return vu

    def temoins(self):
        return [x["cookies"][0]["value"] for x in self.recu("Storage.setCookies")]

    def test_un_agent_mesure_main_puis_sa_version(self):
        self.ouverte()
        sha = self.tache("tri")
        x = self.servir(sha)
        code, dit = self.atboard("profiler", "--comparer", "--page", "/partie", "--nom", "essai", "saisir", "#jouer", "secret", "+", "toucher", "#jouer")
        self.assertEqual(code, 0, dit)
        self.assertEqual(self.temoins(), ["main", f"apercu.{x['adresse']}"])
        self.assertEqual({a["url"] for a in self.recu("Page.navigate")}, {f"{APP}/partie"})
        self.assertEqual([dit[k]["commit"] for k in ("avant", "apres")], [git(self.depot, "rev-parse", "HEAD"), sha])
        self.assertEqual([dit[k]["navigateur"] for k in ("avant", "apres")], ["Chrome/150.0.1.2"] * 2)
        self.assertEqual((dit["avant"]["scenario"], dit["apres"]["nom"], dit["avertissements"], dit["conditions"]), ("saisir #jouer … + toucher #jouer", "essai, après", [], []))
        self.assertNotIn("secret", json.dumps([dit, traces.liste()]))
        self.assertIsNone(self.navigateur()["ouverture"])  # la machine est rendue

    def test_l_apercu_se_prepare_et_s_attend(self):
        self.ouverte()
        sha = self.tache("tri")
        self.poser(voir, "ouvrir", lambda commit, *_, **__: self.prepares.append(commit) or self.servir(commit, "pret"))
        self.assertEqual((self.atboard("profiler", "--comparer", "attendre", "1")[0], self.prepares), (0, [sha]))

    def test_un_geste_manque_se_dit_et_rend_la_machine(self):
        self.ouverte()
        self.servir(self.tache("tri"))
        code, dit = self.atboard("profiler", "--comparer", "toucher", "#absent")
        self.assertEqual((code, len(dit["avertissements"])), (0, 2), dit)
        self.assertIn("avant, un geste a manqué", dit["avertissements"][0])
        self.assertIsNone(self.navigateur()["ouverture"])

    def test_ce_qui_manque_se_dit_avant_d_occuper_la_machine(self):
        code, dit = self.atboard("profiler", "--comparer", "attendre", "1")
        self.assertEqual((code, dit["raison"]), (commande.AUCUNE, "aucune"))
        for mot in ("« Réglages », « Machines »", "importer dans le Lab", "lab trace comparer <avant> <apres>"):
            self.assertIn(mot, dit["message"])
        ident = self.jumelee()
        self.assertEqual(self.atboard("profiler", "--comparer", "attendre", "1")[0], commande.PAS_ACCORDE)
        registre.accorder(ident, "navigateur", True)
        registre.contact(JETON, accepte=["navigateur"])
        self.assertIn("au moins un commit", self.atboard("profiler", "--comparer", "attendre", "1")[1]["message"])  # depuis main
        self.tache("tri", pousser=False)
        self.assertIn("n'est pas poussé", self.atboard("profiler", "--comparer", "attendre", "1")[1]["message"])
        self.assertEqual(self.atboard("profiler", "--page", "/x", "attendre", "1")[0], commande.USAGE)
        self.assertEqual(traces.liste(), [])

    def test_le_proprietaire_choisit_la_version_d_une_tache(self):
        self.ouverte()
        sha = self.tache("tri")
        self.assertEqual(enregistrer.agir("ouvrir", version="tri")["version"], f"tri ({sha[:8]})")
        vu = self.jusqua("prepare")
        fin = time.monotonic() + 5
        while not (vu := enregistrer.etat())["apercu"] and time.monotonic() < fin:
            time.sleep(0.02)
        self.assertEqual((vu["apercu"], self.demandes, self.navigateur()["ouverture"]), ("construction", [sha], None))  # la machine n'est pas occupée pour rien
        x = self.servir(sha)
        self.jusqua("ouverte")
        self.assertEqual(self.temoins(), [f"apercu.{x['adresse']}"])
        enregistrer.agir("commencer")
        self.jusqua("enregistre")
        enregistrer.agir("arreter")
        vu = self.jusqua("ouverte")
        self.assertEqual((vu["trace"]["commit"], vu["trace"]["branche"], vu["trace"]["scenario"], vu["erreur"]), (sha, "tache/tri", "", ""))

    def test_un_apercu_qui_echoue_ou_qu_on_n_attend_plus(self):
        self.ouverte()
        sha = self.tache("tri")
        enregistrer.agir("ouvrir", version="tri")
        self.jusqua("prepare")
        enregistrer.agir("arreter")
        self.assertEqual(self.jusqua("")["erreur"], "")
        enregistrer.agir("ouvrir", version="tri")
        self.servir(sha, "echec", message="plus de place")
        self.assertIn("plus de place", self.jusqua("")["erreur"])
        self.assertEqual(self.demandes, [sha])  # l'échec se lit, il ne relance rien
        for mauvaise in (sha, "tache/tri", "https://example.com"):
            self.assertRaisesRegex(enregistrer.Refus, "aucune tâche", enregistrer.agir, "ouvrir", "", mauvaise)

    def test_main_qui_avance_se_dit(self):
        self.ouverte()
        enregistrer.agir("ouvrir")
        self.jusqua("ouverte")
        self.commiter(self.depot, "main avance")
        enregistrer.agir("commencer")
        self.jusqua("enregistre")
        enregistrer.agir("arreter")
        self.assertIn("main a avancé", self.jusqua("ouverte")["avertissements"][0])


del AvecTraces, AvecNavigateur, AvecProfils, Depot

if __name__ == "__main__":
    unittest.main()
