"""Le journal technique d'une livraison : à l'abri, borné, sans rien qui s'exécute, et sans ce qui ressemble à un secret.

    python3 -m unittest tests.test_journal
"""

import contextlib
import io
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from atboard.livraison import commande, journal, registre
from atboard.socle import commun, reglages, secret
from tests.test_pr import regler
from tests.test_livraisons_notees import DuRegistre

ICI = "0123456789ab-17"
# Aucun vrai secret, et rien qui en ait l'air dans le dépôt : ils s'assemblent ici.
JETON, CLE = "gh" + "p_" + "A1b2" * 9, "PRIVATE" + " KEY"


class Journal(unittest.TestCase):
    def setUp(self):
        dossier = tempfile.TemporaryDirectory()
        self.addCleanup(dossier.cleanup)
        self.t, self.dits = dossier.name, []
        regler(self, LIVRAISONS=f"{self.t}/livraisons.json")
        p = mock.patch.object(commun, "dire", self.dits.append)
        p.start()
        self.addCleanup(p.stop)

    def textes(self, ident=ICI):
        return [x.get("etape") or x.get("texte") or f"-{x['coupe']}" for x in journal.lire(ident)["entrees"]]

    def python(self, code, **options):
        return journal.suivre(ICI, [sys.executable, "-c", code], **options)


class Ecrire(Journal):
    def test_ce_qu_ecrit_une_commande_erreurs_comprises(self):
        code = self.python("import sys; print('un', flush=True); print('deux', file=sys.stderr); sys.exit(3)", titre="Construction", timeout=30)
        self.assertEqual((code, self.textes()[0], "\n".join(self.textes()[1:])), (3, "Construction", "un\ndeux\ncode de sortie : 3"))

    def test_droits_stricts_et_a_cote_du_registre(self):
        ancien = os.umask(0)
        try:
            journal.etape(ICI, "Une")
        finally:
            os.umask(ancien)
        dossier = f"{self.t}/livraisons"
        self.assertEqual((stat.S_IMODE(os.stat(dossier).st_mode), stat.S_IMODE(os.stat(f"{dossier}/{ICI}.jsonl").st_mode)), (0o700, 0o600))

    def test_un_nom_fabrique_ne_mene_nulle_part(self):
        for faux in ("", "..", "../livraisons", "0123456789ab-17/../x", "0123456789ab-17\n", None, 3, "0123456789ab"):
            self.assertEqual((journal.etape(faux, "x"), journal.lire(faux), journal.ecrit_le(faux)), (False, None, 0), faux)
        self.assertEqual(os.listdir(self.t), [])
        os.makedirs(f"{self.t}/livraisons")
        os.symlink("/dev/full", f"{self.t}/livraisons/{ICI}.jsonl")  # un lien posé là n'est pas suivi
        self.assertFalse(journal.ecrire(ICI, "x"))

    def test_un_journal_impossible_n_arrete_pas_la_livraison(self):
        with open(f"{self.t}/livraisons", "w", encoding="utf-8"):  # un fichier là où il faut un dossier
            pass
        self.assertEqual((self.python("print('un')"), journal.lire(ICI), bool(self.dits)), (0, None, True))
        with mock.patch.object(reglages, "LIVRAISONS", ""):
            self.assertEqual(self.python("print('un')"), 0)

    def test_une_commande_trop_longue_est_arretee_avec_ce_qu_elle_a_lance(self):
        with self.assertRaises(subprocess.TimeoutExpired):
            journal.suivre(ICI, ["sh", "-c", "echo pid $$; sleep 60 & sleep 60"], timeout=1)
        dit = self.textes()
        groupe = int(dit[0].split()[1])
        for _ in range(50):
            with contextlib.suppress(ProcessLookupError):
                os.killpg(groupe, 0)
                time.sleep(0.1)
                continue
            break
        with self.assertRaises(ProcessLookupError):
            os.killpg(groupe, 0)
        self.assertEqual(dit[-1], "arrêtée avant la fin")
        with self.assertRaises(OSError):
            journal.suivre(ICI, ["/un/programme/absent"])

    def test_rien_ne_commande_l_ecran_de_qui_le_lit(self):
        journal.ecrire(ICI, "\x1b[31mrouge\x1b[0m \x1b]0;titre\x07fin\n10 %\r50 %\r100 %\r\nsens \u202eenvers\u2066\x07\n<img src=x onerror=alert(1)>")
        self.assertEqual("\n".join(self.textes()), "rouge fin\n100 %\nsens envers\n<img src=x onerror=alert(1)>")  # la page l'écrit comme du texte


class Bornes(Journal):
    def test_trop_long_il_perd_son_milieu_jamais_ses_etapes(self):
        journal.etape(ICI, "Première")
        for i in range(30):
            journal.etape(ICI, f"Étape {i}")
            journal.ecrire(ICI, "\n".join(f"{i} {'x' * 70} {n}" for n in range(500)))
        journal.ecrire(ICI, "la fin")
        dit, vu = self.textes(), journal.lire(ICI)
        self.assertLess(os.path.getsize(f"{self.t}/livraisons/{ICI}.jsonl"), journal.OCTETS + 50_000)
        self.assertEqual((dit[0], dit[-1], [x for x in dit if x.startswith("Étape")]), ("Première", "la fin", [f"Étape {i}" for i in range(30)]))
        self.assertEqual(sum("coupe" in x for x in vu["entrees"]), 1)
        self.assertGreater(next(x["coupe"] for x in vu["entrees"] if "coupe" in x), 300_000)
        self.assertGreater(vu["tour"], 1)

    def test_qui_le_suit_ne_recoit_que_la_suite_ou_tout_s_il_a_ete_resserre(self):
        journal.etape(ICI, "Une")
        vu = journal.lire(ICI)
        self.assertTrue(vu["entier"])
        self.assertEqual(journal.lire(ICI, vu["tour"], vu["depuis"]), {**vu, "entier": False, "entrees": []})
        journal.etape(ICI, "Deux")
        suite = journal.lire(ICI, vu["tour"], vu["depuis"])
        self.assertEqual((suite["entier"], [x["etape"] for x in suite["entrees"]]), (False, ["Deux"]))
        for tour, depuis in ((vu["tour"] + 1, vu["depuis"]), (vu["tour"], 10**9), (vu["tour"], 0)):
            self.assertEqual((journal.lire(ICI, tour, depuis)["entier"], len(journal.lire(ICI, tour, depuis)["entrees"])), (True, 2))

    def test_une_ligne_en_train_de_s_ecrire_attend(self):
        journal.etape(ICI, "Une")
        with open(f"{self.t}/livraisons/{ICI}.jsonl", "a", encoding="utf-8") as f:
            f.write('{"t": 1, "texte": "à moit')
        vu = journal.lire(ICI)
        self.assertEqual((len(vu["entrees"]), vu["depuis"] < os.path.getsize(f"{self.t}/livraisons/{ICI}.jsonl")), (1, True))

    def test_une_ligne_sans_fin_se_coupe(self):
        self.python("import sys, time\nfor _ in range(3):\n    sys.stdout.write('y' * 40000); sys.stdout.flush(); time.sleep(.1)\nprint(); print('après')")
        self.assertEqual("\n".join(self.textes()).split("\n"), ["y" * journal.LIGNE + " […]", "après"])  # sa suite n'est pas une ligne de plus

    def test_les_plus_vieux_s_effacent(self):
        with mock.patch.object(journal, "GARDES", 3):
            for i in range(5):
                journal.etape(f"0123456789ab-{i}", "x")
                os.utime(f"{self.t}/livraisons/0123456789ab-{i}.jsonl", (i, i))
        self.assertEqual(sorted(x for x in os.listdir(f"{self.t}/livraisons") if x.endswith(".jsonl")), [f"0123456789ab-{i}.jsonl" for i in (2, 3, 4)])


class Secrets(Journal):
    def test_ce_qui_ressemble_a_un_secret_n_est_jamais_ecrit(self):
        lignes = {
            f"remote: {JETON} refusé": "remote: [masqué] refusé",
            "DB_PASSWORD=hunter2hunter2 make": "DB_PASSWORD=[masqué] make",
            '{"api_key": "abc def", "x": 1}': '{"api_key": [masqué], "x": 1}',
            "outil --token abcdef --verbose": "outil --token [masqué] --verbose",
            "postgres://moi:motdepasse@example.org/base": "postgres://moi:[masqué]@example.org/base",
            "Authorization: Bearer abc.def.ghi": "Authorization: Bearer [masqué]",
            "Mot_de_passe : soleil": "Mot_de_passe : [masqué]",
            "12 fichiers, tokenizer construit": "12 fichiers, tokenizer construit",
            "https://example.org:8080/chemin@2x.png": "https://example.org:8080/chemin@2x.png",
        }
        for ligne in lignes:
            journal.ecrire(ICI, ligne)
        self.assertEqual(self.textes(), list(lignes.values()))

    def test_une_cle_privee_sur_plusieurs_lignes(self):
        journal.ecrire(ICI, f"avant\n-----BEGIN RSA {CLE}-----\n{'QUJD' * 16}\n{'REVG' * 5}==\n-----END RSA {CLE}-----\naprès\n-----BEGIN {CLE}-----\n{'QUJD' * 16}\nune phrase : ce n'est plus la clé")
        self.assertEqual("\n".join(self.textes()), "avant\n[masqué]\naprès\n[masqué]\nune phrase : ce n'est plus la clé")

    def test_un_secret_coupe_en_deux_ecritures(self):
        self.python(f"import sys, time\nsys.stdout.write({JETON[:12]!r}); sys.stdout.flush(); time.sleep(.3); print({JETON[12:]!r})")
        self.assertEqual(self.textes(), ["[masqué]"])

    def test_ceux_de_l_environnement_ou_qu_ils_soient(self):
        env = {**os.environ, "DEPOT_TOKEN": "soleil-couchant", "TOKEN_FILE": "/etc/mon-projet/jeton", "SECRET_COURT": "abc"}
        self.python("print('vers soleil-couchant, lu dans /etc/mon-projet/jeton, abc')", env=env)
        self.assertEqual(self.textes(), ["vers [masqué], lu dans /etc/mon-projet/jeton, abc"])

    def test_dans_un_titre_aussi(self):
        journal.etape(ICI, f"Envoi avec {JETON}")
        self.assertEqual(self.textes(), ["Envoi avec [masqué]"])

    def test_une_ligne_hostile_ne_retient_pas_le_programme(self):
        masque, debut = secret.Masque({}), time.monotonic()
        for ligne in ("password" * 5000, "a:" * 20000, "://" * 20000, "token " + " " * 40000, "-" * 40000, "secret=" * 9000, "bearer " * 9000, '"' * 40000):
            masque(ligne)
        self.assertLess(time.monotonic() - debut, 2)


class Commande(DuRegistre):
    def dire(self, *argv, entree=b""):
        sortie = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", write_through=True)
        with mock.patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(entree))), contextlib.redirect_stdout(sortie):
            self.assertEqual(commande.journal(list(argv)), 0)
        return sortie.buffer.getvalue().decode()

    def test_un_script_y_ecrit_et_on_le_relit(self):
        with self.assertRaisesRegex(ValueError, "aucune livraison n'a de journal"):
            commande.journal([])
        op = self.ouvrir(vu=7)
        self.assertEqual(self.dire(op["commit"][:9], "--etape", "Construction", "--ajouter", entree=b"DB_PASSWORD=soleil\nfait\n"), "DB_PASSWORD=soleil\nfait\n")  # il laisse passer ce qu'il copie
        dit = self.dire()
        self.assertRegex(dit, r"\d\d:\d\d:\d\d  Construction\nDB_PASSWORD=\[masqué\]\nfait\n$")
        self.assertEqual(self.dire(op["id"]), dit)
        for faux, mots in ((["--etape", "x"], "dis de quelle livraison"), (["abcdef0", "--etape", "x"], "aucune livraison de ce commit")):
            with self.assertRaisesRegex(ValueError, mots):
                commande.journal(faux)

    def test_l_identifiant_du_registre_est_celui_d_un_journal(self):
        for vu in (7, int(time.time())):
            self.assertTrue(journal.ID.fullmatch(self.ouvrir(vu=vu)["id"]))
        registre.noter(self.un, "reussie", ["site"], version="1.1")  # notée sans passer par la page
        self.assertTrue(all(journal.ID.fullmatch(op["id"]) for op in registre.toutes()))


if __name__ == "__main__":
    unittest.main()
