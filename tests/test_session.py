"""Écrire dans la session vivante : la saisie lue à l'écran, les commandes, la fermeture.

    python3 -m unittest discover -s tests -t .
"""

import time
import unittest
from unittest import mock

from atboard.conversations import dialogue, etat, fermeture, session, skills, transcription
from atboard.socle import systeme
from tests.faux_session import AUTORISATION, CHEMIN, CONSEIL, Faux, FauxTmux, INCONNU, Ouvert, TRAIT, ecran


class CommandeLocale(Faux):
    """« /compact » est exécutée par le CLI : aucune réponse de l'agent ne suit. La session reste au repos, sinon rien ne l'y
    ramènerait (carte « au travail » pour toujours, fermeture après fusion refusée)."""

    COMPACT = "<command-name>/compact</command-name>\n<command-message>compact</command-message>\n<command-args></command-args>"

    def test_une_conversation_resumee_reste_au_repos(self):
        self.moi("Corrige.", 100)
        self.agent("Fait.", il_y_a=90)
        self.entree("system", 70, subtype="compact_boundary")
        self.moi("Résumé caché", 69, origin=None, isCompactSummary=True)
        self.moi(self.COMPACT, 68, origin=None)
        self.moi("<local-command-stdout>Compacted</local-command-stdout>", 67, origin=None)
        self.ecrit()
        self.assertEqual(self.resume()["etat"], "attend")
        self.assertEqual(self.textes()[-1], ("moi", "/compact", 0))  # elle se voit toujours dans le fil
        with mock.patch.object(session, "tmux", FauxTmux()) as faux:
            self.assertEqual(fermeture.fermer("ma-tache"), "close")
            self.assertFalse(faux.existe)

    def test_un_skill_ouvre_un_tour(self):
        self.agent("Fait.", il_y_a=90)
        self.moi("<command-message>simplify</command-message>\n<command-name>/simplify</command-name>", 60)
        self.ecrit()
        self.assertEqual(self.resume()["etat"], "travaille")
        self.assertEqual(self.textes()[-1], ("moi", "/simplify", 0))

    def test_l_heure_de_la_derniere_reponse(self):
        self.ecrit()
        self.assertIsNone(self.resume()["reponse"])
        self.agent("Un.", il_y_a=90, mid="a")
        self.ecrit()
        un = self.resume()["reponse"]
        self.assertAlmostEqual(un, time.time() - 90, delta=5)
        self.moi("Encore.", 50)  # un message de moi n'est pas une réponse
        self.outil(il_y_a=40)
        self.ecrit()
        deux = self.resume()["reponse"]
        self.assertGreater(deux, un)
        self.agent("Suite du même appel.", il_y_a=30, mid=f"m{self.n - 1}")
        self.ecrit()
        self.assertEqual(self.resume()["reponse"], deux)


def annonce(*skills, **champs):
    return {"attachment": {"type": "skill_listing", "isInitial": True, "names": [n for n, _ in skills],
                           "content": "\n".join(f"- {n}: {d}" for n, d in skills), **champs}}  # fmt: skip


class Commandes(Faux):
    """Ce que « /nom » lance : les commandes du CLI qui se tapent d'un trait, puis les skills annoncés à la session."""

    def setUp(self):
        super().setUp()
        patch = mock.patch.object(skills, "_SKILLS", {})
        patch.start()
        self.addCleanup(patch.stop)

    def test_les_skills_de_la_session(self):
        self.assertEqual(skills.commandes(CHEMIN), [{"nom": "compact", "description": "Résumer la conversation"}])  # aucun journal
        self.entree("attachment", **annonce(("graphe", "Use for any question about a codebase"), ("simplify", "Review the changed code"),
                                            ("claude_ai_Un_Connecteur:auditer", "Audit every server"), ("mon skill", "nom impossible à taper")))  # fmt: skip
        self.entree("attachment", **{"attachment": {**annonce(("plus-tard", "x"))["attachment"], "isInitial": False}})
        self.moi("Corrige.")
        self.ecrit()
        noms = [x["nom"] for x in skills.commandes(CHEMIN)]
        self.assertEqual(noms, ["compact", "simplify", "graphe"])  # ceux de Claude Code devant, puis ceux que le projet ajoute
        self.assertEqual([x["description"] for x in skills.commandes(CHEMIN)[1:]], [skills.EN_FRANCAIS["simplify"], "Use for any question about a codebase"])

    def test_un_message_n_est_une_commande_que_s_il_la_nomme_en_tete(self):
        self.entree("attachment", **annonce(("simplify", "Review the changed code")))
        self.ecrit()
        for texte, commande in (("/compact", "/compact"), ("  /compact garde\tle plan\x1b\n", "/compact garde le plan"), ("/simplify api/", "/simplify api/"),
                                ("/inconnue", None), ("/model fable", None), ("voir /compact", None), ("", None), (None, None)):  # fmt: skip
            self.assertEqual(skills.commande_de(CHEMIN, texte), commande, texte)

    def test_tapee_telle_quelle_une_espace_referme_les_completions(self):
        for commande, recu in (("/compact", "/compact "), ("/compact garde le plan", "/compact garde le plan")):
            faux = FauxTmux()
            horloge = iter(range(10**6))
            with mock.patch.object(session, "tmux", faux), mock.patch.object(time, "sleep"), mock.patch.object(time, "monotonic", lambda: next(horloge) / 4):
                self.assertIsNone(session.commander("ma-tache", commande))
            self.assertEqual(faux.recus, [recu])
        indice = saisie_de(ecran("❯ \x1b[38;5;153m/compact  \x1b[38;5;248m<optional custom summarization instructions>\x1b[39m"))
        self.assertEqual(indice.brouillon, "/compact")  # l'indication grise du CLI n'est pas tapée
        self.assertTrue(session._est_la_commande(indice, "/compact "))
        self.assertFalse(session._est_a_nous(indice, "/compact "))
        self.assertFalse(session._est_la_commande(indice, "/compactage "))
        self.assertFalse(session._est_la_commande(None, "/compact "))
        faux = FauxTmux(dialogue=True)
        with mock.patch.object(session, "tmux", faux), mock.patch.object(time, "sleep"):
            self.assertEqual(session.commander("ma-tache", "/compact"), session.DIALOGUE)
        self.assertEqual(faux.touches, [])
        with mock.patch.object(session, "tmux", FauxTmux(existe=False)):
            self.assertEqual(session.commander("ma-tache", "/compact"), session.HORS_TMUX)


def saisie_de(texte):
    return session._lire_ecran(texte)[0]


class SaisieEcran(unittest.TestCase):
    def test_libre(self):
        for zone in ("❯", "❯\xa0", "\x1b[38;5;248m❯\xa0\x1b[39m", '❯ \x1b[7mT\x1b[27m\x1b[2mry "x"\x1b[22m', '❯ \x1b[2mTry "x"\x1b[0m',
                     "❯ \x1b[38;5;246mTry\x1b[39m"):  # fmt: skip
            self.assertEqual(saisie_de(ecran(zone)).brouillon, "", zone)

    def test_brouillon(self):
        for zone in ("❯ ok", "❯ a\x1b[7m \x1b[27m", "❯ \x1b[38;5;2mvert\x1b[39m", "❯ \x1b[48;2;2;2;2mfond\x1b[0m"):
            self.assertTrue(saisie_de(ecran(zone)).brouillon, zone)
        self.assertEqual(saisie_de(ecran("❯ un", "  deux", "❯ trois")).texte.split(), ["un", "deux", "❯", "trois"])

    def test_un_dialogue_n_est_pas_une_saisie(self):
        self.assertIsNone(saisie_de(ecran("❯ 1. Yes", "  2. No", cadre=False)))
        self.assertIsNone(saisie_de("\n".join([TRAIT, " Bash command", " ❯ 1. Yes", "   2. No", " Esc to cancel"])))
        self.assertIsNone(saisie_de(ecran("❯ ", dessous=("❯ 1. Yes", "  2. No"))))
        self.assertIsNone(saisie_de("\n".join([TRAIT, "❯ "])))
        self.assertIsNone(saisie_de(""))


class DialogueOuvert(Faux):
    """Un dialogue au-dessus d'une saisie qui reste dessinée : c'est lui qui prend les touches."""

    def lance(self, action, *ouverts, **etat):
        self.faux = FauxTmux(ouverts=[Ouvert(x) for x in ouverts], **etat)
        horloge = iter(range(10**6))
        with mock.patch.object(session, "tmux", self.faux), mock.patch.object(time, "sleep"), \
                mock.patch.object(time, "monotonic", lambda: next(horloge) / 4):  # fmt: skip
            return action()

    def test_lu_a_l_ecran(self):
        for texte, titre, options in ((CONSEIL, "Teach auto mode about your environment?", ("Yes", "Not now", "Don't show again")),
                                      (AUTORISATION, "Do you want to proceed?", ("Yes", "Yes, and don't ask again for rm commands", "No")),
                                      (INCONNU, "Try the new renderer?", ("Yes", "No"))):  # fmt: skip
            for vu in (ecran("❯ ", dessus=texte), texte):  # la saisie dessinée dessous, ou remplacée
                saisie, ouvert = session._lire_ecran(vu)
                self.assertIsNone(saisie, titre)
                self.assertEqual((ouvert.titre, ouvert.options, ouvert.ici), (titre, options, 0))
            self.assertEqual(dialogue.est_conseil(ouvert), texte == CONSEIL)

    def test_la_conversation_n_est_pas_un_dialogue(self):
        for texte in ("  Tape « esc to cancel » pour sortir.\n\n✻ Worked for 12s", "✻ Compacting conversation… (esc to cancel)", "  ❯ 1. Yes\n    2. No", "⏺ Fini."):
            saisie, ouvert = session._lire_ecran(ecran("❯ ", dessus=texte))
            self.assertEqual((saisie.brouillon, ouvert), ("", None), texte)

    def test_un_conseil_connu_se_referme_et_le_message_part(self):
        self.assertIsNone(self.lance(lambda: session.envoyer("ma-tache", "bonjour"), CONSEIL))
        self.assertEqual(self.faux.recus, ["bonjour"])
        self.assertEqual(self.faux.touches, ["Down", "Escape", "collage", "Enter"])
        self.assertEqual(self.faux.choisis, [])  # ni « Yes » ni « Don't show again »

    def test_ni_une_autorisation_ni_un_inconnu_ne_recoivent_de_touche(self):
        presque = CONSEIL.replace("3. Don't show again", "3. Always allow")  # le même titre, d'autres choix : inconnu
        for texte, titre in ((AUTORISATION, "Do you want to proceed?"), (INCONNU, "Try the new renderer?"), (presque, "Teach auto mode")):
            for action in (lambda: session.envoyer("ma-tache", "bonjour"), lambda: session.commander("ma-tache", "/compact")):
                erreur = self.lance(action, texte)
                self.assertIn(titre, erreur)
                self.assertIn("app Claude", erreur)
                self.assertEqual((self.faux.touches, self.faux.choisis, self.faux.recus), ([], [], []))
            self.assertFalse(self.lance(lambda: session.libre("ma-tache"), texte))
        self.assertTrue(self.lance(lambda: session.libre("ma-tache")))

    def test_un_conseil_devant_une_autorisation(self):
        erreur = self.lance(lambda: session.envoyer("ma-tache", "bonjour"), CONSEIL, AUTORISATION)
        self.assertIn("Do you want to proceed?", erreur)
        self.assertEqual((self.faux.touches, self.faux.choisis), (["Down", "Escape"], []))

    def test_un_texte_qui_ressemble_au_conseil_ne_vaut_pas_echap(self):
        """Écrit par l'agent dans sa réponse : la flèche n'y déplace rien, et Échap couperait son travail."""
        self.assertIn("Teach auto mode", self.lance(lambda: session.envoyer("ma-tache", "bonjour"), dessus=CONSEIL))
        self.assertEqual(self.faux.touches, ["Down"])

    def test_ouvert_pendant_l_envoi_jamais_entree(self):
        erreur = self.lance(lambda: session.envoyer("ma-tache", "bonjour"), apres_collage=[Ouvert(INCONNU)])
        self.assertIn("envoi non confirmé", erreur)
        self.assertIn("Try the new renderer?", erreur)
        self.assertEqual((self.faux.touches, self.faux.choisis), (["collage"], []))


class Envoi(Faux):
    def envoyer(self, message="bonjour", **etat):
        self.faux = FauxTmux(**etat)
        horloge = iter(range(10**6))  # le temps passe à chaque lecture de l'heure : aucune attente réelle
        with mock.patch.object(session, "tmux", self.faux), mock.patch.object(time, "sleep"), \
                mock.patch.object(time, "monotonic", lambda: next(horloge) / 4):  # fmt: skip
            return session.envoyer("ma-tache", message)

    def test_envoye(self):
        self.assertIsNone(self.envoyer("ligne 1\n\n- « é » $HOME `x`"))
        self.assertEqual(self.faux.recus, ["ligne 1\n\n- « é » $HOME `x`"])

    def test_jamais_une_commande(self):
        for brut in ("/compact", "!rm", "# note", "&va", "- liste", "  /compact", "\x1b/compact"):
            self.assertIsNone(self.envoyer(brut))
            self.assertTrue(self.faux.recus[0].startswith("Consigne :\n"), brut)
        self.assertEqual(session.en_message("a\x1b[201~\rb\x07"), "a[201~\nb")
        self.assertIsNone(self.envoyer("lis @app/src"))
        self.assertEqual(self.faux.recus, ["lis @app/src "])

    def test_rien_n_est_tape_hors_de_la_saisie(self):
        for etat, erreur in (({"dialogue": True}, session.DIALOGUE), ({"zone": "déjà là"}, session.BROUILLON), ({"existe": False}, session.HORS_TMUX)):
            self.assertEqual(self.envoyer(**etat), erreur)
            self.assertEqual(self.faux.touches, [])
        self.assertEqual(self.envoyer("  \n"), "message vide")

    def test_un_dialogue_ouvert_apres_le_collage_ne_recoit_pas_entree(self):
        self.assertEqual(self.envoyer(dialogue_apres=True), session.PAS_CONFIRME)
        self.assertEqual(self.faux.touches, ["collage"])

    def test_reste_dans_la_saisie(self):
        self.assertEqual(self.envoyer(bouche=True), session.PAS_PARTI)

    def test_nom_et_tmux_absent(self):
        for nom in ("", None, "a b", "x:1", "../x"):
            self.assertFalse(session.joignable(nom))
        with mock.patch.object(session, "tmux", side_effect=FileNotFoundError):
            self.assertFalse(session.joignable("ma-tache"))


class Fermeture(Faux):
    def fermer(self, attente=0, age=60, **etat):
        self.ecrit(age=age)
        self.faux = FauxTmux(**etat)
        with mock.patch.object(session, "tmux", self.faux):
            return fermeture.fermer("ma-tache", attente)

    def test_seulement_quand_elle_attend(self):
        self.outil()
        self.assertEqual(self.fermer(), "occupee")
        self.assertTrue(self.faux.existe)
        self.agent("Fini.")
        self.assertEqual(self.fermer(age=1), "occupee")  # un message vient peut-être de partir
        with mock.patch.object(systeme, "statut_session", return_value="arriere_plan"):  # une commande tourne encore
            self.assertEqual(self.fermer(), "occupee")
        self.assertEqual(self.fermer(), "close")
        self.assertFalse(self.faux.existe)
        self.assertTrue(transcription.journal(CHEMIN))
        self.assertEqual(self.fermer(existe=False), "absente")

    def test_sans_journal_jamais(self):
        with mock.patch.object(session, "tmux", FauxTmux()) as faux:
            self.assertEqual(fermeture.fermer("ma-tache"), "occupee")
            self.assertTrue(faux.existe)

    def test_attend_la_fin_du_tour(self):
        self.outil()
        self.ecrit()

        def dormir(_):
            self.agent("Fini.")
            self.ecrit()

        with mock.patch.object(session, "tmux", FauxTmux()), mock.patch.object(time, "sleep", dormir):
            self.assertEqual(fermeture.fermer("ma-tache", 60), "close")


if __name__ == "__main__":
    unittest.main()
