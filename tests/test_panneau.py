"""Un panneau de Claude Code ouvert à côté de la conversation (un plan à commenter, `/btw`) : tout marche pendant qu'il est ouvert.

    python3 -m unittest tests.test_panneau

Aucune session n'est ouverte ; le terminal d'ici réagit comme Claude Code 2.1.358, relevé touche après touche sur une vraie session."""

import subprocess
import time
import unittest
from unittest import mock

from atboard.conversations import arret, dialogue, fermeture, restes, selecteur, session
from atboard.socle import systeme
from tests.faux_session import AUTORISATION, CHEMIN, CONSEIL, INCONNU, TRAIT, Faux

# L'écran du défaut, en réduit : la proposition à droite, la saisie libre dessous.
VECU = """\
● Ma proposition est ouverte à côté.                 │   - Premier point, avec une question ?
                                                     │   ↓ 35 more
✻ Worked for 2m 10s                                  │   [ Start ]  enter to start · → to comment · esc to close
                                                     │
──────────────────────────────────────────── nom-de-la-tache ─
❯
──────────────────────────────────────────────────────────────
  ⏵⏵ auto mode on (shift+tab to cycle)"""
PIEDS = {"repos": "[ Start ]  enter to start · → to comment · esc to close", "travail": "→ to comment", "brouillon": "[ Start ]  clear the prompt to comment",
         "clavier": "[ Start ]  type to comment · ↑/↓ to move · esc to go back", "commentaire": "esc to cancel"}  # fmt: skip


def a_cote(gauche, pied, large=100, haut=14):
    """La conversation à gauche, un plan à droite, sur toute la hauteur au-dessus de la saisie."""
    gauche, droite = gauche.split("\n"), ["", "  Mon plan", "", "  1. Une étape, avec une question ?", "  ❯ 1. Yes", ""]
    haut = max(haut, len(gauche), len(droite) + 2)
    gauche, droite = gauche + [""] * (haut - len(gauche)), droite + [""] * (haut - 2 - len(droite)) + [f"  {pied}", ""]
    return "\n".join(f"{g:<{large}}│ {d}" for g, d in zip(gauche, droite, strict=True))


class ClaudeCode:
    """La saisie et le panneau, chacun pouvant avoir le clavier. `demarre` : Entrée sur une saisie vide a lancé le plan sans qu'on l'ait dit."""

    def __init__(self, journal=None, tour=False, clavier="saisie", zone="", dialogue_ouvert="", sans_curseur=False):
        self.journal, self.tour, self.clavier, self.zone, self.dialogue, self.sans_curseur = journal, tour, clavier, zone, dialogue_ouvert, sans_curseur
        self.panneau, self.existe, self.demarre, self.recus, self.touches, self.commentaire = True, True, False, [], [], "ébauche" if clavier == "commentaire" else ""

    def ecran(self):
        etat = self.clavier if self.clavier != "saisie" else "travail" if self.tour else "brouillon" if self.zone else "repos"
        gauche = "● Voici mon plan.\n\n✻ Worked for 12s" + (f"\n{TRAIT[:90]}\n{self.dialogue}" if self.dialogue else "")
        bas = "  ⏵⏵ auto mode on" + (" · esc to interrupt" if self.tour and self.clavier == "saisie" and not self.zone else "")
        return "\n".join([a_cote(gauche, PIEDS[etat]) if self.panneau else gauche, TRAIT, *f"❯ {self.zone}".split("\n"), TRAIT, bas])

    def __call__(self, *args, entree=None):
        sortie = ""
        if args[0] == "capture-pane":
            sortie = self.ecran()
        elif args[0] == "display-message":
            ligne = next(n for n, l in enumerate(self.ecran().split("\n")) if l.startswith("❯")) if self.clavier == "saisie" else 3
            sortie = "" if self.sans_curseur else f"1 {ligne}\n"
        elif args[0] == "load-buffer":
            self.tampon = entree
        elif args[0] == "paste-buffer":
            self.touches.append("collage")
            if self.clavier == "saisie":
                self.zone += self.tampon
            else:
                self.clavier, self.commentaire = "commentaire", self.commentaire + self.tampon
        elif args[0] == "send-keys":
            self.touches.append(args[-1])
            self.touche(args[-1])
        elif args[0] == "kill-session":
            self.existe = False
        return subprocess.CompletedProcess(args, 0 if self.existe else 1, sortie, "")

    def touche(self, nom):
        if nom == "Escape" and self.clavier == "commentaire":
            self.clavier, self.commentaire = "clavier", ""
        elif nom == "Escape" and self.clavier == "clavier":
            self.clavier = "saisie"
        elif nom == "Escape" and self.tour:
            self.tour = False
            with open(self.journal, "a", encoding="utf-8") as f:
                f.write('{"type":"user","message":{"content":[{"type":"text","text":"[Request interrupted by user]"}]}}\n')
        elif nom == "Escape":
            self.panneau = False
        elif nom == "Enter" and self.zone:
            self.recus.append(self.zone)
            self.zone = ""
        elif nom == "Enter":
            self.demarre = True


class Lecture(unittest.TestCase):
    def test_l_ecran_vecu(self):
        saisie, ouvert = session._lire_ecran(VECU)
        self.assertEqual((saisie.brouillon, ouvert), ("", None))
        self.assertEqual(session._lire_ecran(VECU.replace("❯", "❯ à finir"))[0].brouillon, "àfinir")

    def test_chaque_pied_du_panneau(self):
        for pied in PIEDS.values():
            for gauche in ("● Fini.", "● Un 🟢 et des 表 plus larges que leur compte ⚠️ ✅", "● " + "│ une | table │ de l'agent │"):
                saisie, ouvert = session._lire_ecran("\n".join([a_cote(gauche, pied), TRAIT, "❯ ", TRAIT, "  ⏵⏵ auto mode on"]))
                self.assertEqual((saisie and saisie.brouillon, ouvert), ("", None), (pied, gauche))

    def test_un_vrai_dialogue_reste_vu_a_cote_du_panneau(self):
        """Dans la conversation à gauche, la saisie dessinée dessous ou non ; ou sur toute la largeur, sous le panneau."""
        for texte, titre, options in ((AUTORISATION, "Do you want to proceed?", 3), (INCONNU, "Try the new renderer?", 2), (CONSEIL, "Teach auto mode about your environment?", 3)):
            colonne = a_cote(f"● Fini.\n{TRAIT[:90]}\n{texte}", PIEDS["repos"], 130)
            for vu in ("\n".join([colonne, TRAIT, "❯ ", TRAIT, "  ⏵⏵ auto mode on"]), colonne, "\n".join([a_cote("● Fini.", PIEDS["repos"]), TRAIT, texte])):
                saisie, ouvert = session._lire_ecran(vu)
                self.assertIsNone(saisie, titre)
                self.assertEqual((ouvert.titre, len(ouvert.options), ouvert.ici), (titre, options, 0))
                self.assertEqual(dialogue.est_conseil(ouvert), texte == CONSEIL)

    def test_un_cadre_ou_une_table_ne_sont_pas_un_panneau(self):
        for lignes in (["│ a", "│ b", "│ c", "│ d"], [" " * 40 + "│ x"] * 2 + ["fin"], ["● Fini.", *[" " * 40 + "│ x"] * 9], []):
            self.assertEqual(dialogue.bord(lignes), [], lignes)
        cadre = "\n".join(["╭" + "─" * 60 + "╮", *(f"│{l:<60}│" for l in AUTORISATION.split("\n")), "╰" + "─" * 60 + "╯"])
        self.assertEqual(session._lire_ecran(cadre)[1].titre, "Do you want to proceed?")


class Gestes(Faux):
    def lance(self, action, **etat):
        self.moi("Vas-y", 100)
        if not etat.get("tour"):
            self.agent("Fini.", il_y_a=60)
        self.claude = ClaudeCode(self.ecrit(age=60), **etat)
        horloge = iter(range(10**6))
        with mock.patch.object(session, "tmux", self.claude), mock.patch.object(time, "sleep"), mock.patch.object(time, "monotonic", lambda: next(horloge) / 4), \
                mock.patch.object(systeme, "session_ouverte", return_value={"startedAt": 0}), mock.patch.object(restes, "laisses", return_value=[]), \
                mock.patch.object(systeme, "statut_session", lambda _: "travaille" if self.claude.tour else "repos"):  # fmt: skip
            return action()

    def test_ecrire_et_commander_pendant_qu_il_est_ouvert(self):
        for clavier, avant in (("saisie", []), ("clavier", ["Escape"])):  # il a pris le clavier : Échap le rend, sans rien fermer
            self.assertIsNone(self.lance(lambda: session.envoyer("ma-tache", "bonjour"), clavier=clavier))
            self.assertEqual((self.claude.recus, self.claude.touches), (["bonjour"], [*avant, "collage", "Enter"]))
            self.assertEqual((self.claude.panneau, self.claude.demarre), (True, False))
            self.assertIsNone(self.lance(lambda: session.commander("ma-tache", "/compact"), clavier=clavier))
            self.assertEqual(self.claude.recus, ["/compact "])
            self.assertTrue(self.lance(lambda: session.libre("ma-tache"), clavier=clavier))

    def test_un_commentaire_commence_ne_s_efface_pas(self):
        for etat in ({"clavier": "commentaire"}, {"sans_curseur": True}):  # ou tmux ne dit pas où est le curseur : on n'en sait rien
            for action in (lambda: session.envoyer("ma-tache", "bonjour"), lambda: selecteur.regler("ma-tache", "opus"), lambda: arret.interrompre("ma-tache", CHEMIN)[1],
                           lambda: fermeture.mettre_en_veille("ma-tache", CHEMIN)[1]):  # fmt: skip
                self.assertIn("panneau ouvert à côté", self.lance(action, **etat))
                self.assertEqual((self.claude.touches, self.claude.existe), ([], True))

    def test_une_autorisation_a_cote_du_panneau_ne_recoit_rien(self):
        for action in (lambda: session.envoyer("ma-tache", "bonjour"), lambda: arret.interrompre("ma-tache", CHEMIN)[1], lambda: fermeture.mettre_en_veille("ma-tache", CHEMIN)[1]):
            self.assertIn("Do you want to proceed?", self.lance(action, dialogue_ouvert=AUTORISATION))
            self.assertEqual(self.claude.touches, [])

    def test_arreter(self):
        for etat, touches in (({}, ["Escape"]), ({"clavier": "clavier"}, ["Escape", "Escape"]), ({"zone": "à finir"}, ["Escape"])):
            self.assertEqual(self.lance(lambda: arret.interrompre("ma-tache", CHEMIN), tour=True, **etat), ("agent", None), etat)
            self.assertEqual((self.claude.touches, self.claude.tour, self.claude.panneau, self.claude.zone), (touches, False, True, etat.get("zone", "")))

    def test_au_repos_rien_n_est_touche(self):
        self.assertEqual(self.lance(lambda: arret.interrompre("ma-tache", CHEMIN)), (None, arret.RIEN))
        self.assertEqual((self.claude.touches, self.claude.panneau), ([], True))

    def test_il_finit_juste_avant_la_touche(self):
        """Échap ferme alors le panneau et ne coupe rien : l'arrêt ne s'en attribue pas le mérite."""
        vrai = ClaudeCode.touche

        def trop_tard(claude, nom):
            claude.tour = False
            vrai(claude, nom)

        with mock.patch.object(ClaudeCode, "touche", trop_tard):
            self.assertEqual(self.lance(lambda: arret.interrompre("ma-tache", CHEMIN), tour=True), (None, arret.RIEN))
        self.assertFalse(self.claude.panneau)


if __name__ == "__main__":
    unittest.main()
