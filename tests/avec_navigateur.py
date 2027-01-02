"""De quoi jouer un agent, et une machine jumelée dont le navigateur est faux (faux_navigateur.py) : pour test_navigateur.py et test_profils_compares.py."""

import contextlib
import io
import json
import sys
from unittest import mock

from atboard.jumelage import registre
from atboard.navigateur import commande, ouvrir
from tests import OUTIL
from tests.avec_jumelage import JETON, AvecCompagnon, AvecJumelage
from tests.test_pr import regler

FAUX = f"{OUTIL}/tests/faux_navigateur.py"
APP = "https://app.example.org"


class AvecAgent(AvecJumelage):
    """La commande de l'agent, sans compagnon : la machine est jouée par le test."""

    def setUp(self):
        super().setUp()
        regler(self, APP_MAIN="127.0.0.1:3000", APP_SERVIE=APP, JUMELAGE_ADRESSES=[])
        for objet, nom, valeur in ((ouvrir.visee, "tache_ici", lambda: None), (commande.bornes, "qui", lambda: ("agent", self.agent))):
            change = mock.patch.object(objet, nom, valeur)
            change.start()
            self.addCleanup(change.stop)
        self.agent = "ma-tache"

    def atboard(self, *argv, entree=""):
        """(code, ce qui est dit) de `atboard navigateur … --json`."""
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(sortie), mock.patch.object(sys, "stdin", io.StringIO(entree)):
            code = commande.cmd_navigateur([argv[0], "--json", *argv[1:]])
        return code, json.loads(sortie.getvalue())

    def prete(self):
        ident = self.jumelee()
        registre.accorder(ident, "navigateur", True)
        registre.contact(JETON, accepte=["navigateur"])
        return ident


class AvecNavigateur(AvecAgent, AvecCompagnon):
    """Tout est vrai, sauf le navigateur."""

    def setUp(self):
        super().setUp()
        self.journal = f"{self.tmp.name}/recu"
        self.plus = {"ATBOARD_NAVIGATEUR": FAUX, "FAUX_JOURNAL": self.journal}

    def ouverte(self):
        """Une machine jumelée qui a dit oui, des deux côtés ; le compagnon tourne."""
        enfant = self.lancer("jumeler", self.adresse, self.page("inviter", duree="toujours")["code"], APP, entree="o\no\n")
        self.jusqu_a(enfant, "« Confirmer »")
        [m] = self.etat()["machines"]
        self.page("confirmer", id=m["id"])
        self.jusqu_a(enfant, "Ctrl+C arrête tout")
        self.page("accorder", id=m["id"], capacite="navigateur", oui=True)
        return enfant, m["id"]

    def recu(self, methode):
        with open(self.journal, encoding="utf-8") as f:
            return [x[1] for x in map(json.loads, f) if x[0] == methode]

    def navigateur(self):
        [m] = self.etat()["machines"]
        return m["navigateur"]
