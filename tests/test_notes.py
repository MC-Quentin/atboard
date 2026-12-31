"""La mémoire du projet (atboard/memoire/) : une note lue, les notes d'un dépôt inventé, ce qui est à vérifier, ce que proposent les tâches.

    python3 -m unittest tests.test_notes
"""

import json
import os
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from atboard.memoire import arbre, dossiers, index, notes, propositions
from atboard.socle import cache, commun, reglages

FUSEE = """---
name: moteur-de-la-fusee
description: "Pourquoi deux étages"
metadata:
  type: decision
  status: Terminé
modified: 2026-01-05
---
# Le moteur

Voir [[carburant|le carburant]], [le plan](plans/plan.md#etage) et `outils/pompe.py`.
La PR #12 est encore en brouillon.
"""


def note(texte, chemin="docs/x.md"):
    return notes.lire(chemin, "b", texte.encode())


class UneNote(unittest.TestCase):
    def test_l_en_tete(self):
        n = note(FUSEE)
        self.assertEqual((n.nom, n.titre, n.description, n.genre, n.statut, n.statut_dit), ("moteur-de-la-fusee", "Le moteur", "Pourquoi deux étages", "decision", notes.TERMINE, "Terminé"))
        self.assertEqual(time.strftime("%Y-%m-%d", time.gmtime(n.modifiee)), "2026-01-05")
        self.assertEqual((n.liens, n.chemins), (("[[carburant]]", "plans/plan.md#etage"), ("outils/pompe.py",)))
        self.assertEqual(n.prs, ((12, "brouillon", "La PR #12 est encore en brouillon."),))

    def test_sans_en_tete_ou_mal_ferme_elle_reste_lisible(self):
        for texte, titre in (("Juste une phrase.\n", "x"), ("# Titre *penché*\ncorps", "Titre penché"), ("---\nname: a\njamais fermé\n# Vrai titre\n", "Vrai titre"), ("", "x"), ("\ufeff# Marque\n", "Marque")):
            with self.subTest(texte=texte):
                n = note(texte)
                self.assertEqual((n.titre, n.statut, n.lue), (titre, notes.ACTIF, True))
        self.assertTrue(notes.lire("a.md", "b", b"\xff\xfe\x00 pas de l'UTF-8").lue)

    def test_l_etat(self):
        for dit, attendu in (("", notes.ACTIF), ("en cours", notes.ACTIF), ("done", notes.TERMINE), ("Terminée", notes.TERMINE), ("obsolète", notes.CADUC), ("superseded", notes.CADUC), ("mot inconnu", notes.ACTIF)):
            with self.subTest(dit=dit):
                self.assertEqual(note(f"---\nstatus: {dit}\n---\ncorps").statut, attendu)

    def test_ce_qui_est_dans_un_bloc_de_code_ne_cite_rien(self):
        n = note("```\n[[absente]] docs/rien.md PR #3 en brouillon\n```\nfin")
        self.assertEqual((n.liens, n.chemins, n.prs), ((), (), ()))

    def test_un_chemin_en_est_un(self):
        vus = note("Voir docs/z.md. et `a/x.py:12`, `foo/a-b*`, `x/{y}`, https://example.org/a/b.md, (docs/c.md), et/ou, `main.js`").chemins
        self.assertEqual(set(vus), {"a/x.py", "main.js", "docs/z.md", "docs/c.md"})

    def test_une_pr_fusionnee_ne_se_dit_pas_ouverte(self):
        self.assertEqual(note("La PR #13 est ouverte, la #14 fusionnée.").prs, ((13, "ouverte", "La PR #13 est ouverte, la #14 fusionnée."),))
        self.assertEqual(note("La PR #15 est fusionnée.").prs, ())

    def test_un_texte_fait_pour_couter_cher_se_lit_d_un_trait(self):
        longs = ["[" * 256000, "[a" * 128000, "a/" * 128000, "`a" * 128000, "#1 open " * 32000, "a.b-" * 64000, "---\n" + "a: b\n" * 50000, "a" * 256000, "../" * 85000, "[[a" * 85000, "://" * 85000, "**" * 128000]
        debut = time.process_time()
        for texte in longs:
            note(texte)
        self.assertLess(time.process_time() - debut, 10)  # une demi-seconde d'ordinaire ; des minutes, si une forme revenait sur ses pas

    def test_plier_garde_les_longueurs(self):
        texte = "Élève ŒUVRE ﬁn İstanbul ß 𝔄"
        self.assertEqual(len(notes.plier(texte)), len(texte))
        self.assertIn("eleve", notes.plier(texte))


class Depot(unittest.TestCase):
    """Un dépôt inventé, sa branche principale et ses tâches."""

    NOTES = {
        "docs/fusee.md": FUSEE, "docs/carburant.md": "# Le carburant\n\nCité par la fusée. Kérosène.\n\nIl se garde au Frais.\n", "docs/plans/plan.md": "# Plan\n\n[retour](../fusee.md) et [[inconnue]] et [x](../../../../etc/passwd)\n",
        "docs/vieux.md": "---\nstatus: caduc\n---\n# Vieux\n\n[[inconnue]] `outils/pompe.py`\n", "outils/pompe.py": "pompe = 1\n", "LISEZMOI.md": "# Accueil\n",
    }  # fmt: skip

    def setUp(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.racine, self.taches = f"{dossier.name}/projet", f"{dossier.name}/taches/"
        os.makedirs(self.racine)
        for cible, nom, valeur in (
            (reglages, "MAIN", self.racine), (reglages, "STATE", f"{dossier.name}/etat"), (reglages, "WT_PREFIXES", (self.taches,)), (reglages, "ESSAI", False),
            (index, "_garde", {"index": None}), (propositions, "_changes", cache.Recents(200)), (commun, "dire", lambda *_: None),
        ):  # fmt: skip
            patch = mock.patch.object(cible, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)
        self.git("init", "-q", "-b", reglages.BRANCHE)
        self.git("config", "user.name", "Essai")
        self.git("config", "user.email", "essai@example.org")
        self.enregistrer(self.NOTES, "Les notes")

    def git(self, *args, ou=None):
        return subprocess.run(["git", *args], cwd=ou or self.racine, check=True, capture_output=True, text=True).stdout.strip()

    def enregistrer(self, fichiers, sujet="Un changement", ou=None):
        """Un commit de ces fichiers ; None : retiré."""
        for chemin, texte in fichiers.items():
            entier = os.path.join(ou or self.racine, chemin)
            if texte is None:
                os.remove(entier)
                continue
            os.makedirs(os.path.dirname(entier), exist_ok=True)
            with open(entier, "w", encoding="utf-8") as f:
                f.write(texte)
        self.git("add", "-A", ou=ou)
        self.git("commit", "-q", "-m", sujet, ou=ou)

    def tache(self, nom, fichiers):
        self.git("worktree", "add", "-q", "-b", f"tache/{nom}", self.taches + nom)
        self.enregistrer(fichiers, f"Tâche {nom}", ou=self.taches + nom)

    def avis(self):
        return {(x["chemin"], x["genre"], x["quoi"]) for x in index.courant().avis}


class Index(Depot):
    def test_les_notes_et_leurs_liens(self):
        i = index.courant()
        self.assertEqual((i.dossiers, sorted(i.notes)), (("docs",), ["docs/carburant.md", "docs/fusee.md", "docs/plans/plan.md", "docs/vieux.md"]))
        self.assertEqual(i.liens["docs/fusee.md"], {"[[carburant]]": ("note", "docs/carburant.md"), "plans/plan.md#etage": ("note", "docs/plans/plan.md")})
        self.assertEqual(i.liens["docs/plans/plan.md"], {"../fusee.md": ("note", "docs/fusee.md"), "[[inconnue]]": ("absente", "inconnue"), "../../../../etc/passwd": ("dehors", "")})
        self.assertEqual(i.citee_par, {"docs/carburant.md": ["docs/fusee.md"], "docs/plans/plan.md": ["docs/fusee.md"], "docs/fusee.md": ["docs/plans/plan.md"]})
        self.assertTrue(all(i.dates.get(chemin) for chemin in i.notes))

    def test_a_verifier(self):
        self.assertEqual(self.avis(), {("docs/plans/plan.md", "note", "[[inconnue]]")})  # rien d'une note caduque
        self.enregistrer({"outils/pompe.py": None}, "La pompe s'en va")
        self.assertEqual(self.avis(), {("docs/plans/plan.md", "note", "[[inconnue]]"), ("docs/fusee.md", "chemin", "outils/pompe.py")})
        self.enregistrer({"docs/inconnue.md": "# Inconnue\n", "outils/pompe.py": "pompe = 2\n"})
        self.assertEqual(self.avis(), set())

    def test_un_chemin_qui_n_a_jamais_existe_est_un_exemple(self):
        self.enregistrer({"docs/exemple.md": "Un module s'écrit `mon/module.py`, et `pompe.py` est dans outils.\n"})
        self.assertEqual({x for x in self.avis() if x[0] == "docs/exemple.md"}, set())

    def test_garde_tant_que_la_branche_ne_bouge_pas_puis_relit_ce_qui_change(self):
        avant, lues = index.courant(), []
        self.assertIs(index.courant(), avant)
        self.enregistrer({"docs/carburant.md": "# Le méthane\n"})
        vrai = notes.lire
        with mock.patch.object(notes, "lire", lambda chemin, *a: (lues.append(chemin), vrai(chemin, *a))[1]):
            apres = index.courant()
        self.assertEqual((lues, apres.notes["docs/carburant.md"].titre), (["docs/carburant.md"], "Le méthane"))
        self.assertEqual(apres.dates.keys(), apres.dates.keys() | apres.notes.keys())

    def test_une_histoire_reecrite_se_relit(self):
        index.courant()
        self.git("commit", "-q", "--amend", "-m", "Une autre racine", "--date", "2020-01-01T00:00:00")
        self.assertEqual(index.courant().commit, self.git("rev-parse", "HEAD"))
        self.assertEqual(len(index.courant().dates), 4)

    def test_chercher(self):
        chercher = lambda mots: [x["chemin"] for x in index.courant().chercher(mots)["resultats"]]  # noqa: E731
        self.assertEqual(chercher("CARBURANT"), ["docs/carburant.md", "docs/fusee.md"])  # le titre d'abord
        self.assertEqual(chercher("etages"), ["docs/fusee.md"])  # sans accent, dans la description
        self.assertEqual((chercher("kerosene fusee"), chercher("kerosene absent"), chercher("  ")), (["docs/carburant.md"], [], []))
        extrait = lambda mot: index.courant().chercher(mot)["resultats"][0]["extrait"]  # noqa: E731
        self.assertEqual((extrait("kerosene"), extrait("FRAÎS")[-6:]), ("", "Frais."))  # ce qui se lit déjà dans sa description ne se répète pas

    def test_rien_hors_du_depot_ni_par_un_lien_symbolique(self):
        with tempfile.TemporaryDirectory() as ailleurs:
            with open(f"{ailleurs}/secret.md", "w", encoding="utf-8") as f:
                f.write("# Secret\n")
            os.symlink(f"{ailleurs}/secret.md", f"{self.racine}/docs/lien.md")
            os.symlink(ailleurs, f"{self.racine}/docs/dossier")
            self.enregistrer({}, "Deux liens symboliques")
            i = index.courant()
            self.assertEqual([c for c in i.notes if "lien" in c or "dossier" in c], [])
            self.assertEqual(i.chercher("secret")["total"], 0)

    def test_un_fichier_pas_encore_enregistre_ne_se_voit_pas(self):
        with open(f"{self.racine}/docs/brouillon.md", "w", encoding="utf-8") as f:
            f.write("# Brouillon\n")
        self.assertNotIn("docs/brouillon.md", index.courant().notes)

    def test_une_note_trop_longue_se_montre_sans_s_ouvrir(self):
        self.enregistrer({"docs/longue.md": "a" * (index.OCTETS_NOTE + 1)})
        self.assertFalse(index.courant().notes["docs/longue.md"].lue)

    def test_l_histoire_muette_n_empeche_pas_de_lire(self):
        def muet(*_):
            raise subprocess.TimeoutExpired("git", 60)

        with mock.patch.object(arbre, "dates", muet), mock.patch.object(arbre, "disparus", muet):
            self.assertEqual((len(index.courant().notes), index.courant().dates), (4, {}))

    def test_des_centaines_de_notes(self):
        self.enregistrer({f"docs/lot{n % 20}/note{n}.md": f"---\nname: note-{n}\n---\n# Note {n}\n\n[[note-{n + 1}]] `outils/pompe.py`\n" + "Du texte. " * 300 for n in range(800)})
        debut = time.process_time()
        i = index.courant()
        self.assertEqual((len(i.notes), i.liens["docs/lot0/note0.md"]["[[note-1]]"][1]), (804, "docs/lot1/note1.md"))
        self.assertLess(time.process_time() - debut, 10)  # moins d'une seconde d'ordinaire
        debut = time.process_time()
        for _ in range(20):
            index.courant()
            i.chercher("texte note")
        self.assertLess(time.process_time() - debut, 10)


class Dossiers(Depot):
    def chemins(self):
        return [f.chemin for f in arbre.fichiers(arbre.tete())[0]]

    def test_deduits_puis_choisis_puis_rendus(self):
        self.enregistrer({"Memory/a.md": "# A\n", "wiki/image.png": "x"})
        self.assertEqual(index.courant().dossiers, ("Memory", "docs"))  # sous leur nom d'ici ; un dossier sans note n'en est pas
        dossiers.regler(["docs/plans/", "./Memory"], self.chemins())
        self.assertEqual((index.courant().dossiers, sorted(index.courant().notes)), (("docs/plans", "Memory"), ["Memory/a.md", "docs/plans/plan.md"]))
        dossiers.regler(["."], self.chemins())
        self.assertIn("LISEZMOI.md", index.courant().notes)
        dossiers.regler(None, self.chemins())
        self.assertEqual((dossiers.choisis(), index.courant().dossiers), (None, ("Memory", "docs")))

    def test_un_dossier_hors_du_depot_ou_sans_note_est_refuse(self):
        for voulu in (["../ailleurs"], ["/etc"], ["docs/../../x"], ["outils"], ["absent"], [""], [3], [], "docs", ["a\nb"], ["docs\\plans"], ["d"] * 21, [":(top)docs"], ["doc*"]):
            with self.subTest(voulu=voulu), self.assertRaises(ValueError):
                dossiers.regler(voulu, self.chemins())
        self.assertFalse(os.path.exists(f"{reglages.STATE}/memoire.json"))

    def test_un_reglage_abime_ne_choisit_rien(self):
        os.makedirs(reglages.STATE)
        for ecrit in ("{", "[]", '{"dossiers": ["../.."]}', '{"dossiers": "docs"}', json.dumps({"dossiers": []})):
            with open(f"{reglages.STATE}/memoire.json", "w", encoding="utf-8") as f:
                f.write(ecrit)
            with self.subTest(ecrit=ecrit):
                self.assertIsNone(dossiers.choisis())

    def test_a_l_essai_rien_ne_s_ecrit(self):
        with mock.patch.object(reglages, "ESSAI", True), self.assertRaises(ValueError):
            dossiers.regler(["docs"], self.chemins())


class Propositions(Depot):
    def test_ce_qu_une_tache_ajoute_change_et_retire(self):
        self.tache("methane", {"docs/carburant.md": "# Le carburant\n\nCité par la fusée. Méthane.\n\nIl se garde au Frais.\n", "docs/neuve.md": "# Neuve\n\n[[carburant]] [[aussi neuve]]\n", "docs/vieux.md": None, "outils/pompe.py": "pompe = 3\n"})
        self.tache("ailleurs", {"outils/autre.py": "x = 1\n"})
        self.enregistrer({"docs/carburant.md": "# Le carburant\n\nCité par la fusée. Hydrogène.\n"})
        i = index.courant()
        (vue,) = propositions.lister(i)
        self.assertEqual((vue["tache"], vue["branche"]), ("methane", "tache/methane"))
        self.assertEqual({(n["chemin"], n["geste"], n["titre"], n["main_aussi"]) for n in vue["notes"]},
                         {("docs/carburant.md", "change", "Le carburant", True), ("docs/neuve.md", "ajoute", "Neuve", False), ("docs/vieux.md", "retire", "Vieux", False)})  # fmt: skip
        change = propositions.comparer(i, "methane", "docs/carburant.md")
        self.assertEqual([x for x in change["lignes"] if x[0]], [("-", "Cité par la fusée. Kérosène."), ("+", "Cité par la fusée. Méthane.")])  # depuis le départ de la branche
        self.assertIn("a changé les mêmes lignes", change["empeche"])
        neuve = propositions.comparer(i, "methane", "docs/neuve.md")
        self.assertEqual((neuve["geste"], neuve["lignes"][0], neuve["liens"]["[[carburant]]"]["chemin"], neuve["liens"]["[[aussi neuve]]"]), ("ajoute", ("+", "# Neuve"), "docs/carburant.md", {"genre": "fichier", "chemin": ""}))
        self.assertIn("Vieux", propositions.comparer(i, "methane", "docs/vieux.md")["texte"])

    def test_une_note_arrivee_telle_quelle_n_est_plus_proposee(self):
        self.tache("neuve", {"docs/neuve.md": "# Neuve\n"})
        self.assertEqual(len(propositions.lister(index.courant())), 1)
        self.enregistrer({"docs/neuve.md": "# Neuve\n"}, "La PR, écrasée en un commit")
        self.assertEqual(propositions.lister(index.courant()), [])

    def test_un_nom_fabrique_ne_mene_nulle_part(self):
        self.tache("neuve", {"docs/neuve.md": "# Neuve\n"})
        for tache, chemin in (("--all", "docs/neuve.md"), ("../neuve", "docs/neuve.md"), ("", "docs/neuve.md"), ("neuve", "../docs/neuve.md"), ("neuve", "docs/fusee.md"), ("neuve", "")):
            with self.subTest(tache=tache, chemin=chemin):
                self.assertIsNone(propositions.comparer(index.courant(), tache, chemin))


if __name__ == "__main__":
    unittest.main()
