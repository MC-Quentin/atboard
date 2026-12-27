"""La question d'un agent dans Discord : entière, rappelée une fois, effacée dès qu'elle a sa réponse (pr/questions.py, discord/questions.py).

Aucun message réel : Discord est en mémoire (tests/faux_discord.py)."""

import json
import time
import unittest
from unittest import mock

from atboard.conversations import attentes
from atboard.discord import annonces
from atboard.discord import questions as messages
from atboard.moteurs import ecriture, faits
from atboard.pr import decider, questions
from atboard.socle import commun, depot, reglages, systeme
from tests.faux_discord import PAGE, AvecFaux
from tests.test_pr import regler

COULEUR = {"question": "Quelle couleur pour le bouton ?", "header": "Couleur", "multiSelect": False, "options": [{"label": "Rouge", "description": "comme les autres"}, {"label": "Bleu"}]}
ECRANS = {"question": "Quels écrans ?", "header": "Écrans", "multiSelect": True, "options": [{"label": "Téléphone"}, {"label": "Ordinateur"}]}


class Questions(AvecFaux):
    def setUp(self):
        super().setUp()
        self.tenues, self.vue = [], {"etat": "attend", "detail": None, "question": None, "attentes": [], "dernier": time.time(), "url": "https://claude.ai/code/session_x"}
        commun.ecrire_json(f"{reglages.REGISTRE}/tri.json", {"titre": "Trier la liste"})
        for objet, nom, valeur in ((attentes, "de", lambda nom: self.tenues), (decider, "taches", lambda: [("tri", "tache/tri", True, self.vue)])):
            patch = mock.patch.object(objet, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)
        questions.accorder()  # le premier appel relève seulement ce qui attend déjà

    def demander(self, *posees, ident="a" * 16, il_y_a=10, outil=attentes.QUESTION, entree=None):
        self.tenues.append({"id": ident, "tache": "tri", "outil": outil, "entree": entree or {"questions": list(posees)}, "t": time.time() - il_y_a, "tenue": True})

    def test_la_question_entiere_ses_reponses_et_le_lien(self):
        self.demander(COULEUR, ECRANS)
        questions.accorder()
        self.assertEqual(self.sonnent(), ["**Trier la liste** a une question\n\n**Quelle couleur pour le bouton ?**\n- Rouge : comme les autres\n- Bleu\n\n"
                                          "**Quels écrans ?** (plusieurs réponses possibles)\n- Téléphone\n- Ordinateur"])  # fmt: skip
        (message,) = self.faux.messages.values()
        self.assertEqual([(b["label"], b["url"]) for b in message["components"][0]["components"]], [("Répondre", f"{PAGE}#ouvrir=tri"), ("Dans l'app Claude", "https://claude.ai/code/session_x")])
        questions.accorder()
        self.assertEqual(self.verbes(), ["POST"])

    def test_un_rappel_au_bout_d_une_heure_puis_plus_rien(self):
        self.demander(COULEUR)
        questions.accorder()
        self.tenues[0]["t"] -= 3600
        for _ in range(3):
            questions.accorder()
        self.assertEqual(self.sonnent()[1:], ["Rappel : **Trier la liste** a une question, depuis plus d'une heure."])
        self.tenues.clear()  # répondue, où que ce soit
        questions.accorder()
        self.assertEqual(self.textes(), [])

    def test_repondue_pendant_que_discord_se_tait(self):
        self.demander(COULEUR)
        questions.accorder()
        self.tenues.clear()
        self.faux.panne = "muet"
        questions.accorder()
        self.assertEqual(len(self.faux.messages), 1)
        self.faux.panne = None
        questions.accorder()
        self.assertEqual((self.textes(), commun.lire_json(f"{reglages.STATE_DISCORD}/questions.json")["dites"]), ([], {}))

    def test_un_envoi_sans_reponse_ne_se_double_pas(self):
        self.demander(COULEUR)
        self.faux.panne = "reponse perdue"
        questions.accorder()
        self.faux.panne = None
        questions.accorder()
        self.assertEqual(len(self.faux.messages), 1)
        self.demander(ECRANS, ident="b" * 16)
        self.faux.panne = "reponse perdue"
        questions.accorder()
        self.faux.panne = None
        self.tenues.clear()  # répondue avant qu'on ait su si le message était parti
        questions.accorder()
        self.assertEqual(self.textes(), [])

    def test_une_question_trop_longue_tient_en_plusieurs_messages(self):
        self.demander({**COULEUR, "question": "\n".join(f"ligne {i} " + "x" * 90 for i in range(40))})
        questions.accorder()
        self.assertGreater(len(self.faux.messages), 2)
        self.assertEqual((len(self.sonnent()), "ligne 39" in "".join(self.textes()), "- Bleu" in self.textes()[-1]), (1, True, True))
        self.assertEqual([bool(m["components"]) for m in self.faux.messages.values()], [False] * (len(self.faux.messages) - 1) + [True])
        self.tenues.clear()
        questions.accorder()
        self.assertEqual(self.textes(), [])

    def test_une_autorisation_ne_dit_que_l_outil(self):
        """Une commande peut porter un secret : elle se lit dans la page."""
        self.demander(outil="Bash", entree={"command": "envoyer --jeton SECRET", "description": "SECRET"})
        questions.accorder()
        self.assertTrue(self.sonnent()[0].startswith("**Trier la liste** attend ton autorisation : "), self.sonnent())
        self.assertNotIn("SECRET", json.dumps(list(self.faux.messages.values())) + self.erreurs.getvalue())

    def test_la_production_dit_que_le_silence_ne_vaut_pas_oui(self):
        mot = "ton silence ne vaut pas oui"
        for i, texte in enumerate(("Je mets en production maintenant ?", "Je déploie ?", "Je bascule le site sur la nouvelle version ?", "On passe en prod ?")):
            self.tenues.clear()
            self.demander({**COULEUR, "question": texte}, ident=f"{i:016}")
            questions.accorder()
            self.assertIn(mot, self.sonnent()[0], texte)
        self.tenues.clear()
        self.demander(COULEUR, ident="c" * 16)
        questions.accorder()
        self.assertNotIn(mot, self.sonnent()[0])
        self.tenues.clear()
        self.demander(outil="Bash", entree={"command": "./deploy.sh"}, ident="d" * 16)
        questions.accorder()
        self.assertIn(mot, self.sonnent()[0])

    def test_la_question_d_une_tache_de_livraison_le_dit_toujours(self):
        commun.ecrire_json(f"{reglages.REGISTRE}/tri.json", {"titre": "Préparer la mise à jour", "livraison": True})
        self.demander({**COULEUR, "question": "J'y vais ?"})
        questions.accorder()
        self.assertIn("Il s'agit d'une mise en production : ton silence ne vaut pas oui", self.sonnent()[0])
        self.assertEqual([e["genre"] for e in decider.lire()["elements"]], ["livraison"])

    def test_une_question_en_clair_attend_cinq_minutes(self):
        self.vue["question"] = "Je garde les accents ?"
        questions.accorder()
        self.assertEqual(self.textes(), [])  # il est peut-être en train de lui répondre
        self.vue["dernier"] -= questions.CLAIRE
        questions.accorder()
        self.assertEqual(self.sonnent(), ["**Trier la liste** a une question\n\n**Je garde les accents ?**"])

    def test_sans_identifiant_elle_part_sans_sonner(self):
        for ident in ("", "@tout-le-monde", "４２"):
            self.faux.messages.clear()
            with mock.patch.dict(reglages.DISCORD, {"proprietaire": ident}):
                self.tenues.clear()
                self.demander(COULEUR, ident=f"{len(ident):016}")
                questions.accorder()
            self.assertEqual((self.sonnent(), len(self.faux.messages)), ([], 1))

    def test_son_niveau(self):
        self.demander(COULEUR)
        questions.accorder()
        self.niveaux(question="point")  # ce qui avait sonné s'efface ; le relevé, lui, se fait toujours
        questions.accorder()
        self.assertEqual((self.textes(), [e["genre"] for e in decider.lire()["elements"]]), ([], ["question"]))

    def test_sans_discord_et_a_l_essai(self):
        self.demander(COULEUR)
        with mock.patch.object(annonces, "ESSAI", True):
            questions.accorder()
        self.assertIn("[question] **Trier la liste** a une question", self.sortie.getvalue())
        self.assertEqual(decider.lire()["elements"], [])  # l'essai n'écrit rien
        self.regler_discord(salons={})
        questions.accorder()
        self.assertEqual((self.faux.appels, len(decider.lire()["elements"])), ([], 1))

    def test_rien_de_son_texte_ne_reste_sur_le_disque(self):
        self.demander({**COULEUR, "question": "SECRET ?"})
        questions.accorder()
        for fichier in (f"{reglages.STATE_DISCORD}/questions.json", reglages.A_DECIDER):
            self.assertNotIn("SECRET", commun.lire(fichier, 100_000), fichier)


class AutreAgent(AvecFaux):
    """Un agent qui n'est pas Claude Code ne pose ses questions qu'en clair, au bout de son message : de son vrai journal jusqu'à Discord."""

    def test_sa_question_arrive_comme_les_autres(self):
        regler(self, AGENTS=f"{self.tmp}/agents", PROFILS={}, AUTRES={"mis": "mistral"})
        for objet, nom, valeur in ((depot, "worktrees", lambda: [{"nom": "tri", "chemin": "/wt/tri", "branche": "tache/tri"}]), (systeme, "processes", lambda: ([], False)), (systeme, "session_alive", lambda *_: True)):
            patch = mock.patch.object(objet, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)
        questions.accorder()
        conversation = ecriture.Conversation("mis", "/wt/tri")
        conversation.demande("Trie la liste")
        conversation.ranger(faits.Texte("La liste est triée.\n\nJe garde les accents ?"))
        conversation.fin(1)
        questions.accorder()
        self.assertEqual((self.textes(), [(e["genre"], e["tache"]) for e in decider.lire()["elements"]]), ([], [("question", "tri")]))  # le relevé la dit déjà
        with mock.patch.object(questions, "CLAIRE", 0):
            questions.accorder()
            self.assertEqual(self.sonnent(), ["**tri** a une question\n\n**Je garde les accents ?**"])
            (message,) = self.faux.messages.values()
            self.assertEqual([b["label"] for b in message["components"][0]["components"]], ["Répondre"])  # pas d'app où la retrouver
            conversation.demande("Oui")
            questions.accorder()
        self.assertEqual(self.textes(), [])


class PremierAppel(AvecFaux):
    def test_ce_qui_attendait_deja_ne_sonne_pas(self):
        anciennes = [{"ident": f"{i:016}", "t": 0, "marque": "m", "texte": "t", "rappel": "r", "boutons": []} for i in range(20)]
        messages.accorder(lambda: anciennes)
        messages.accorder(lambda: anciennes)
        self.assertEqual(self.faux.appels, [])
        messages.accorder(lambda: [*anciennes, {**anciennes[0], "ident": "neuve", "t": time.time()}])
        self.assertEqual(self.sonnent(), ["t"])


if __name__ == "__main__":
    unittest.main()
