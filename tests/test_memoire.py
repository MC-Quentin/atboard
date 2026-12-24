"""Un service qui dure : ce qu'il lit et ce qu'il garde ne grossit ni avec les journaux, ni avec le temps.

    python3 -m unittest tests.test_memoire
"""

import json
import re
import tempfile
import threading
import tracemalloc
import unittest

from atboard.conversations import demandes, etat, fil, presentation, skills, sous_agents, transcription
from atboard.machine import autres
from atboard.socle import cache
from installation import rendre

MO = 1 << 20


class Retenus(unittest.TestCase):
    def test_le_plus_ancien_s_oublie(self):
        d = cache.Recents(3)
        for cle in "abc":
            d[cle] = cle
        d["a"] = "relu"  # réécrit : le plus récent
        d["d"] = "d"
        self.assertEqual(dict(d), {"c": "c", "a": "relu", "d": "d"})
        self.assertEqual((d.get("b"), "b" in d), (None, False))

    def test_plusieurs_fils_a_la_fois(self):
        d, rates = cache.Recents(5), []

        def ecrire(k):
            try:
                for n in range(2000):
                    d[(k, n % 9)] = n
            except Exception as exc:  # noqa: BLE001 — une clé partie sous les pieds d'un autre fil
                rates.append(exc)

        fils = [threading.Thread(target=ecrire, args=(k,)) for k in range(4)]
        for f in fils:
            f.start()
        for f in fils:
            f.join()
        self.assertEqual((rates, len(d)), ([], 5))

    def test_ce_qui_se_garde_par_conversation_a_une_borne(self):
        for module, nom in ((transcription, "_DEBUTS"), (sous_agents, "_DEBUTS"), (presentation, "_PREMIERS"), (skills, "_SKILLS"),
                            (demandes, "_LUS"), (etat, "_RESUMES"), (autres, "_conteneurs")):  # fmt: skip
            self.assertIsInstance(getattr(module, nom), cache.Recents, f"{module.__name__}.{nom}")


class Lecture(unittest.TestCase):
    def setUp(self):
        self.fichier = tempfile.NamedTemporaryFile(suffix=".jsonl")
        self.addCleanup(self.fichier.close)

    def ecrire(self, lignes):
        with open(self.fichier.name, "wb") as f:
            for ligne in lignes:
                f.write(json.dumps(ligne, separators=(",", ":")).encode() + b"\n")
            return f.tell()

    def message(self, n, poids=0):
        return {"type": "user", "uuid": f"u{n}", "timestamp": "2026-01-05T10:00:00Z", "origin": {"kind": "human"},
                "message": {"content": [{"type": "text", "text": f"message {n}"}]}, "toolUseResult": "x" * poids}  # fmt: skip

    def test_un_gros_journal_se_lit_par_petits_bouts(self):
        """Ses lignes sont lourdes de ce que la page ne montre pas (résultats d'outils, images) : tout le remonter ne doit pas le tenir."""
        taille = self.ecrire(self.message(n, 200_000) for n in range(150))
        self.assertGreater(taille, 28 * MO)
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        faits, tout = transcription.remonter(self.fichier.name, taille, lambda x: False, 1 << 40)
        pic = tracemalloc.get_traced_memory()[1]
        self.assertEqual((len(fil.messages(faits, tout)[0]), tout), (150, True))
        self.assertLess(pic, 5 * MO)

    def test_une_ligne_plus_longue_qu_un_bloc(self):
        """Une image de plusieurs Mo : elle se lit entière, ce qui l'entoure aussi, dans l'ordre et une seule fois."""
        poids = {3: 3 * MO, 4: MO, 7: 5 * MO}
        taille = self.ecrire(self.message(n, poids.get(n, 50)) for n in range(12))
        faits, tout = transcription.remonter(self.fichier.name, taille, lambda x: False, 1 << 40)
        self.assertEqual([m["texte"] for m in fil.messages(faits, tout)[0]], [f"message {n}" for n in range(12)])
        self.assertTrue(tout)


class Unites(unittest.TestCase):
    def test_les_services_permanents_bornent_les_reserves_de_la_libc(self):
        permanents = {nom: texte for nom, texte in rendre.unites().items() if re.search(r"(?m)^MemoryMax=", texte) and "Restart=always" in texte}
        self.assertEqual(len(permanents), 2)
        for nom, texte in permanents.items():
            self.assertIn("\nEnvironment=MALLOC_ARENA_MAX=2\n", texte, nom)


if __name__ == "__main__":
    unittest.main()
