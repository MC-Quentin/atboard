"""Changer le modèle et la réflexion par l'écran `/model`.

    python3 -m unittest discover -s tests -t .
"""

import unittest
import subprocess
import time
from unittest import mock

from atboard.conversations import etat, selecteur, session
from atboard.socle import reglages
from tests.faux_session import AUTORISATION, CONSEIL, Faux, INCONNU, Ouvert, ecran

SELECTEUR = """❯ 1. une liste de la conversation, au-dessus
▔▔▔▔▔▔▔▔▔▔
  Select model
  Your pick is the default for new sessions. For other models, use --model.

{lignes}
    ▸   More models

  ◐ {niveau} effort{defaut} ←/→ to adjust

  ↑/↓ to navigate · s to use this session only · enter to save · esc to cancel"""
DIALOGUE_MODELE = """  Switch model?
  Your next response will be slower and use more tokens

  ❯ 1. Yes, switch to Fable 5.2
    2. No, go back

  enter to confirm · esc to cancel"""


class FauxSelecteur:
    """L'écran `/model` de Claude Code 2.1.353, en mémoire."""

    NIVEAUX = ("Low", "Medium", "High", "xHigh", "Max")

    def __init__(self, modeles=("Default", "Opus", "Fable", "Sonnet", "Haiku"), chaud=True, sourd=(), zone="", ouverts=()):
        self.modeles, self.chaud, self.sourd, self.zone, self.ouverts = modeles, chaud, sourd, zone, list(ouverts)
        self.ici, self.niveau, self.ecran, self.regle, self.touches, self.dit = 1, 3, "saisie", None, [], ""

    def valide(self):
        self.regle, self.ecran = (self.modeles[self.ici], self.NIVEAUX[self.niveau]), "saisie"
        self.dit = f"  ⎿  Set model to {self.regle[0]} 5.5 for this session only with {self.regle[1].lower()} effort"

    def __call__(self, *args, entree=None):
        sortie = ""
        devant = next((x for x in self.ouverts if x.ouvert), None)
        if devant and args[0] == "send-keys":  # la saisie reste dessinée dessous, mais c'est lui qui prend la touche
            self.touches.append(args[-1])
            devant.touche(args[-1])
        elif args[0] == "capture-pane":
            if devant:
                sortie = ecran(f"❯ {self.zone}", dessus=devant.rendu())
            elif self.ecran == "saisie":
                sortie = self.dit + "\n" + ecran(f"❯ {self.zone}")
            elif self.ecran == "dialogue":
                sortie = DIALOGUE_MODELE
            else:
                lignes = "\n".join(f"  {'❯' if k == self.ici else ' '} {k + 1}.  {m} 5.5 {'✔' if k == 1 else ''}   Texte" for k, m in enumerate(self.modeles))
                sortie = SELECTEUR.format(lignes=lignes, niveau=self.NIVEAUX[self.niveau], defaut=" (default)" if self.niveau == 1 else "")
        elif args[0] == "send-keys":
            touche = args[-1]
            self.touches.append(touche)
            if touche in self.sourd:
                pass
            elif self.ecran == "saisie":
                if touche == "Enter":
                    self.zone, self.ecran = "", "selecteur"
                else:
                    self.zone = "" if touche == "C-u" else self.zone + touche
            elif touche == "Escape":
                self.ecran = "saisie"
            elif self.ecran == "dialogue":
                self.valide()
            elif touche in ("Up", "Down"):
                self.ici = (self.ici + (1 if touche == "Down" else -1)) % len(self.modeles)
            elif touche in ("Left", "Right"):
                self.niveau = max(0, min(4, self.niveau + (1 if touche == "Right" else -1)))
            elif touche == "s":
                if self.chaud and self.ici != 1:
                    self.ecran = "dialogue"
                else:
                    self.valide()
        return subprocess.CompletedProcess(args, 0, sortie, "")


class Regler(Faux):
    def regler(self, modele=None, effort=None, **etat):
        self.faux = FauxSelecteur(**etat)
        horloge = iter(range(10**6))
        with mock.patch.object(session, "tmux", self.faux), mock.patch.object(time, "sleep"), \
                mock.patch.object(time, "monotonic", lambda: next(horloge) / 4):  # fmt: skip
            return selecteur.regler("ma-tache", modele, effort)

    def test_pour_la_session_seule(self):
        for demande, regle in ((("fable", "max"), ("Fable", "Max")), ((None, "low"), ("Opus", "Low")), (("haiku", None), ("Haiku", "xHigh"))):
            for chaud in (True, False):  # cache chaud : l'outil demande de confirmer
                self.assertIsNone(self.regler(*demande, chaud=chaud))
                self.assertEqual(self.faux.regle, regle)
                self.assertEqual(self.faux.touches[:2], ["/model", "Enter"])
                # Entrée dans la liste, ou un nom tapé après /model, changerait le défaut du compte.
                self.assertEqual(self.faux.touches.count("Enter"), 2 if chaud and demande[0] else 1)

    def test_un_modele_absent_referme_l_ecran(self):
        self.assertEqual(self.regler("fable", "max", modeles=("Default", "Opus", "Sonnet")), "Fable n'est pas proposé dans cette session")
        self.assertEqual((self.faux.ecran, self.faux.regle, self.faux.touches[-1]), ("saisie", None, "Escape"))

    def test_echap_jamais_hors_de_l_ecran(self):
        self.assertEqual(self.regler("fable", sourd=("Enter",)), selecteur.PAS_OUVERT)
        self.assertNotIn("Escape", self.faux.touches)  # elle couperait l'agent qui travaille
        self.assertEqual(self.faux.zone, "")
        self.assertEqual(self.regler("fable", sourd=("s",)), selecteur.PAS_CONFIRME)
        self.assertEqual(self.faux.ecran, "saisie")

    def test_rien_n_est_tape_sur_un_brouillon(self):
        self.assertEqual(self.regler("fable", zone="déjà là"), session.BROUILLON)
        self.assertEqual(self.faux.touches, [])
        self.assertIsNone(self.regler())

    def test_un_conseil_ouvert_se_referme_puis_le_reglage_passe(self):
        """Il avalait « /model », et la page disait seulement « pas changés »."""
        self.assertIsNone(self.regler("fable", "max", ouverts=[Ouvert(CONSEIL)]))
        self.assertEqual(self.faux.regle, ("Fable", "Max"))
        self.assertEqual(self.faux.touches[:4], ["Down", "Escape", "/model", "Enter"])
        self.assertEqual(self.faux.ouverts[0].choisis, [])

    def test_un_dialogue_inconnu_ne_recoit_rien_et_se_nomme(self):
        for texte, titre in ((INCONNU, "Try the new renderer?"), (AUTORISATION, "Do you want to proceed?")):
            self.assertIn(titre, self.regler("fable", ouverts=[Ouvert(texte)]))
            self.assertEqual((self.faux.touches, self.faux.regle), ([], None))

    def test_chaque_compte_n_offre_que_ce_qu_il_accepte(self):
        self.assertIn("fable", reglages.MODELES["principal"])
        self.assertNotIn("fable", reglages.MODELES["second"])


if __name__ == "__main__":
    unittest.main()
