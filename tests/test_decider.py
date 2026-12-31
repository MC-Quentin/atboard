"""Ce qui attend le propriétaire (pr/decider.py) : une seule règle, ce qu'on en écrit, ce qu'on n'en écrit jamais ; et les lignes que
les modules du projet ajoutent au point (socle/modules.py). Aucune commande n'est lancée.

    python3 -m unittest tests.test_decider
"""

import itertools
import json
import tempfile
import threading
import time
import unittest
from unittest import mock

from atboard import conversations
from atboard.contexte import fiche
from atboard.pr import decider, github, regles, rendu
from atboard.socle import commun, depot, modules, reglages, systeme
from atboard.versions import donnees
from tests.aides import REQUIS, TETE, check, pr

VERTE = {"baseRefName": "main", "mergeable": "MERGEABLE", "headRefName": "tache/tri", "url": "https://example.org/pull/7", "title": "feat(liste): trier la liste",
         "statusCheckRollup": [{**REQUIS, "completedAt": "2026-01-05T08:00:00Z"}, check("Tests et construction", "SUCCESS")]}  # fmt: skip


def demande(outil="AskUserQuestion", entree=None, **plus):
    entree = entree or {"questions": [{"question": "SECRET : quelle couleur ?", "options": [{"label": "Rouge"}]}]}
    return {"id": "a" * 16, "tache": "tri", "outil": outil, "entree": entree, "t": 500.7, "tenue": True, **plus}


class Regle(unittest.TestCase):
    def test_une_pr_se_fusionne_au_regard_d_elle_seule(self):
        self.assertTrue(regles.fusionnable(pr(**VERTE), "faible"))
        self.assertFalse(regles.fusionnable(pr(**VERTE), None))  # risque inconnu
        for change in ({"state": "MERGED"}, {"isDraft": True}, {"baseRefName": "autre"}, {"headRefOid": ""}, {"mergeable": "CONFLICTING"}, {"statusCheckRollup": [check("Vérifications", "FAILURE")]}):
            self.assertFalse(regles.fusionnable(pr(**{**VERTE, **change}), "faible"), change)
        self.assertTrue(regles.fusionnable(pr(**{**VERTE, "mergeable": "UNKNOWN"}), "faible"))  # GitHub calcule encore : la page la propose déjà

    def test_ce_qui_se_fusionne_ne_l_est_pas_toujours_a_lui_de_decider(self):
        """Toutes les combinaisons : tout est poussé, et le tour de l'agent est fini. Une session fermée ne retient rien."""
        for possible, reste, session, etat, detail in itertools.product((True, False), (0, 2), (True, False), ("travaille", "attend"), (None, "autorisation", "arriere_plan")):
            attendu = possible and not reste and not (session and (etat == "travaille" or detail is not None))
            self.assertIs(decider.prete(possible, reste, session, {"etat": etat, "detail": detail}), attendu)
        self.assertTrue(decider.prete(True, 0))  # une PR sans tâche ici
        self.assertTrue(decider.prete(True, 0, True, None))  # une session dont rien ne se lit : la page la propose aussi


class Etat(unittest.TestCase):
    """Le relevé dans un dossier du test, une tâche « tri », rien de la machine."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tenues, self.dit, self.vue = [], [], {"etat": "attend", "detail": None, "question": None, "attentes": [], "dernier": 400}
        for objet, nom, valeur in ((reglages, "A_DECIDER", f"{tmp.name}/a_decider.json"), (reglages, "REGISTRE", f"{tmp.name}/taches"), (reglages, "SUIVI", f"{tmp.name}/suivi.json"),
                                   (conversations.attentes, "de", lambda nom: [d for d in self.tenues if d["tache"] == nom]), (commun, "dire", self.dit.append),
                                   (depot, "worktrees", lambda: [{"nom": "tri", "chemin": "/w/tri", "branche": "tache/tri"}]), (systeme, "processes", lambda: ([], False)),
                                   (systeme, "session_alive", lambda *_: True), (conversations, "situation", lambda *_: self.vue), (github, "fetch_pr_head", lambda p: p["headRefOid"]),
                                   (github, "pr_files", lambda _: ["app/x.ts"]), (decider, "_non_pousses", lambda *_: 0), (rendu, "a_faire", lambda _: [rendu.CONSEIL])):  # fmt: skip
            patch = mock.patch.object(objet, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)


class Questions(Etat):
    def test_chaque_demande_tenue_puis_a_defaut_la_question_en_clair(self):
        self.assertEqual(decider.questions_de("tri", self.vue), [])
        self.vue["question"] = "Je garde les accents ?"
        (claire,) = decider.questions_de("tri", self.vue)
        self.assertEqual((claire["genre"], claire["clair"], claire["texte"], claire["t"]), ("question", True, "Je garde les accents ?", 400))
        self.assertEqual(decider.questions_de("tri", {**self.vue, "dernier": 900})[0]["ident"], claire["ident"])  # la même question reste la même
        self.tenues = [demande(), demande("Bash", {"command": "rm SECRET"}, id="b" * 16)]
        vues = decider.questions_de("tri", self.vue)
        self.assertEqual([(q["ident"], q["genre"], q["outil"], q["t"], len(q["questions"])) for q in vues], [("a" * 16, "question", "Question", 500, 1), ("b" * 16, "autorisation", "Commande", 500, 0)])

    def test_une_session_sans_notre_crochet_et_une_demande_qui_vient_d_avoir_sa_reponse(self):
        self.vue["attentes"] = [{"id": None, "genre": "autorisation", "parties": []}]
        self.assertEqual([(q["genre"], q["clair"]) for q in decider.questions_de("tri", self.vue)], [("autorisation", False)])
        self.vue["attentes"] = [{"id": "a" * 16, "genre": "autorisation"}]  # lue à l'instant, sa fiche a disparu depuis
        self.assertEqual(decider.questions_de("tri", self.vue), [])

    def test_une_question_dit_qu_elle_attend_jamais_ce_qu_elle_demande(self):
        self.tenues = [demande()]
        commun.ecrire_json(f"{reglages.REGISTRE}/tri.json", {"consigne": "SECRET : la consigne"})
        self.assertEqual(decider.attentes()["questions"][0]["texte"], "SECRET : quelle couleur ?")  # au point du matin, dans un salon à lui
        ecrit = commun.lire(reglages.A_DECIDER)
        self.assertNotIn("SECRET", ecrit)
        self.assertEqual(json.loads(ecrit)["elements"], [{"genre": "question", "tache": "tri", "titre": "tri", "pr": None, "depuis": 500, "lien": f"{reglages.ADRESSE_PAGE}#ouvrir=tri"}])


class Explicites(Etat):
    """Ce que l'agent demande en le disant passe avant ce qui se devine à sa dernière phrase."""

    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.parole = 0
        for objet, nom, valeur in ((reglages, "CONTEXTES", tmp.name), (reglages, "STATE", tmp.name), (reglages, "LIVRAISONS", f"{tmp.name}/atboard-etat/livraisons.json"), (conversations, "derniere_parole", lambda _: self.parole)):
            patch = mock.patch.object(objet, nom, valeur)
            patch.start()
            self.addCleanup(patch.stop)

    def vues(self, **plus):
        return [(q["texte"], q["clair"], q["livraison"]) for q in decider.questions_de("tri", {**self.vue, **plus})]

    def livraison(self, etat="accord", tache="tri", **plus):
        commun.ecrire_json(reglages.LIVRAISONS, {"livraisons": [{"id": "x", "maj": 600, "suite": {"tache": tache}, "composants": {"site": {"etat": etat, "t": 600, **plus}}, "reserves": ["« SECRET » en échec", "pas essayée"]}]})

    def test_une_question_posee_n_a_pas_besoin_de_point_d_interrogation(self):
        point = fiche.demander("tri", "Dis-moi quelle couleur garder.", "principal")
        self.assertEqual(self.vues(question="On continue ?"), [("Dis-moi quelle couleur garder.", False, False)])
        self.assertEqual(decider.avec_sa_demande("tri", self.vue)["question"], "Dis-moi quelle couleur garder.")
        fiche.demander("tri", "Rouge ou bleu", "principal")  # une à la fois
        self.assertEqual(self.vues(), [("Rouge ou bleu", False, False)])
        self.tenues = [demande()]  # ce que Claude Code tient ouvert passe devant
        self.assertEqual([q["ident"] for q in decider.questions_de("tri", self.vue)], ["a" * 16])
        self.assertEqual([p["id"] for p in fiche.ouverts(fiche.lire("tri"))], [f"Q{int(point['id'][1:]) + 1}"])

    def test_elle_attend_jusqu_a_ce_qu_il_parle(self):
        point = fiche.demander("tri", "Rouge ou bleu", "principal")
        self.assertEqual(self.vues(etat="arretee"), [])  # fermée à la main : plus rien à attendre
        self.assertEqual(len(self.vues(etat="arretee", veille=True)), 1)
        self.parole = point["t"] + 1
        self.assertEqual(self.vues(), [])
        self.assertEqual(self.vues(question="Et la taille ?"), [("Et la taille ?", True, False)])  # le repli reprend la main
        fiche.repondues("tri", self.parole)
        self.assertEqual(fiche.ouverts(fiche.lire("tri")), [])
        fiche.ajouter("tri", "question", "Notée pour la suite", "principal")  # sans être posée à personne
        self.parole = 0
        self.assertEqual(self.vues(), [])

    def test_l_accord_d_une_livraison_se_lit_au_registre(self):
        commun.ecrire_json(f"{reglages.REGISTRE}/tri.json", {"livraison": True})
        fiche.demander("tri", "Quel numéro de version", "principal")
        self.assertEqual(self.vues(question="On y va ?"), [("Quel numéro de version", False, False)])  # une question posée n'est pas l'accord
        self.livraison(message="je bascule le site")
        self.assertEqual(self.vues(), [("je bascule le site", False, True)])
        (element,) = decider.retenir(decider.questions_de("tri", self.vue))
        self.assertEqual((element["genre"], element["reserves"]), ("livraison", ["un contrôle en échec", "pas essayée"]))  # lu sans session : ni la question, ni un nom noté
        self.livraison(tache="autre")
        self.assertEqual(self.vues(), [("Quel numéro de version", False, False)])
        self.livraison("en_cours")
        self.assertEqual(len(self.vues()), 1)

    def test_une_livraison_que_le_registre_a_annoncee_ne_se_redit_pas(self):
        dits = []
        with mock.patch.object(decider.niveaux, "signaler", lambda genre, texte: dits.append(texte)):
            decider.retenir([], [], ["site 1.0"])
            self.livraison("reussie", version="1.1")
            decider.retenir([], [], ["site 1.1"])
            decider.retenir([], [], ["site 1.1", "api 2.0"])
        self.assertEqual(dits, ["🚀 En production : api 2.0"])


class Releve(Etat):
    def pretes(self, *prs):
        return decider.pretes(prs, decider.taches())

    def test_les_pr_pretes_avec_leur_tache_et_leur_titre(self):
        self.assertEqual(self.pretes(pr(**VERTE), pr(**{**VERTE, "isDraft": True, "isCrossRepository": True}), pr(**{**VERTE, "state": "CLOSED"})),
                         [{"numero": 7, "tache": "tri", "titre": "Trier la liste", "url": VERTE["url"], "sha": TETE, "finie": 1_767_600_000, "a_faire": [rendu.CONSEIL], "reserves": ["pas relue", "pas essayée"]}])  # fmt: skip
        commun.ecrire_json(f"{reglages.REGISTRE}/tri.json", {"titre": "Le tri"})
        self.assertEqual(self.pretes(pr(**VERTE))[0]["titre"], "Le tri")
        self.assertIsNone(self.pretes(pr(**VERTE, isCrossRepository=True))[0]["tache"])  # la branche d'un fork porte parfois le nom d'une des nôtres
        self.vue["etat"] = "travaille"
        self.assertEqual(self.pretes(pr(**VERTE)), [])

    def test_une_pr_illisible_n_emporte_pas_les_autres(self):
        with mock.patch.object(github, "pr_files", side_effect=[RuntimeError("git"), ["x"]]):
            self.assertEqual([p["numero"] for p in self.pretes(pr(**VERTE, number=8), pr(**VERTE))], [7])
        self.assertEqual(self.dit, ["PR #8 : RuntimeError"])

    def test_la_plus_ancienne_d_abord_et_depuis_ne_bouge_plus(self):
        (p,) = self.pretes(pr(**VERTE))
        question = decider.questions_de("tri", {**self.vue, "question": "On y va ?"})
        vus = decider.retenir(question, [p])
        self.assertEqual([(e["genre"], e["depuis"]) for e in vus], [("question", 400), ("pr", 1_767_600_000)])  # au premier relevé : la fin de sa CI
        with mock.patch.object(decider.time, "time", lambda: 1_767_700_000):
            vus = decider.retenir(prs=[p, {**p, "numero": 9, "tache": None}])
        self.assertEqual([(e["genre"], e["pr"], e["depuis"], e["lien"]) for e in vus],
                         [("question", None, 400, f"{reglages.ADRESSE_PAGE}#ouvrir=tri"), ("pr", 7, 1_767_600_000, f"{reglages.ADRESSE_PAGE}#ouvrir=tri"), ("pr", 9, 1_767_700_000, VERTE["url"])])  # fmt: skip
        self.assertEqual([e["genre"] for e in decider.retenir([])], ["pr", "pr"])
        self.assertEqual(decider.retenir(prs=[]), [])
        self.assertEqual(set(vus[0]), {"genre", "tache", "titre", "pr", "depuis", "lien"})
        self.assertEqual([e.get("conseil") for e in vus], [None, rendu.CONSEIL, rendu.CONSEIL])  # l'aperçu n'est qu'un conseil : la PR est là, prête

    def test_seule_la_question_d_une_tache_de_livraison_est_une_livraison(self):
        genres = lambda vue: [e["genre"] for e in decider.retenir(decider.questions_de("tri", vue))]  # noqa: E731
        en_clair = {**self.vue, "question": "Je mets en production ?"}
        self.assertEqual(genres(en_clair), ["question"])  # n'importe quelle tâche peut en parler
        commun.ecrire_json(f"{reglages.REGISTRE}/tri.json", {"livraison": True})
        self.assertEqual((genres(en_clair), genres(self.vue)), (["livraison"], []))
        self.assertEqual([e["genre"] for e in decider.retenir(prs=[])], [])
        self.tenues = [demande()]
        self.assertEqual(genres(self.vue), ["livraison"])
        self.assertEqual([e["genre"] for e in decider.retenir(prs=[])], ["livraison"])  # un tour du suivi ne la perd pas
        self.tenues = [demande("Bash", {"command": "ls"})]
        self.assertEqual(genres(self.vue), ["question"])  # une autorisation en route n'est pas l'accord

    def test_une_mise_a_jour_possible_n_attend_personne(self):
        for vues in ({"livraison": {"attente": 12, "prs": 12, "production": ["site 1.0"]}}, {"publication": {"nombre": 3, "branches": 2, "derniere": "1.0"}}):
            donnees.noter_ce_qui_attend(vues, {}, [])
            self.assertEqual(decider.lire()["elements"], [])
            self.assertEqual(set(decider.attentes()), {"questions", "prs"})

    def test_un_essai_de_la_page_n_ecrit_rien(self):
        with mock.patch.object(decider, "ESSAI", True):
            self.assertEqual(len(decider.retenir([], self.pretes(pr(**VERTE)))), 1)
        self.assertEqual(decider.lire(), {})

    def test_la_page_met_le_releve_a_jour_sans_jamais_en_tomber(self):
        tache = {"nom": "tri", "conversation": {**self.vue, "question": "On y va ?"}}
        donnees.noter_ce_qui_attend({}, {"tache/tri": tache}, decider.GARDER)
        self.assertEqual([e["genre"] for e in decider.lire()["elements"]], ["question"])
        with mock.patch.object(decider, "retenir", side_effect=OSError("disque plein")):
            donnees.noter_ce_qui_attend({}, {}, [])
        self.assertEqual(self.dit, ["ce qui attend : OSError : disque plein"])


class LignesDesModules(unittest.TestCase):
    """`modules.rassembler` : ce que rendent les fonctions branchées, quoi que fasse l'une d'elles."""

    def rassembler(self, *fonctions, delai=0.05):
        dit = []
        with mock.patch.object(modules, "_charges", True), mock.patch.dict(modules._branches, brief=list(fonctions)), mock.patch.object(commun, "dire", dit.append):
            return modules.rassembler("brief", "matin", 5.0, delai=delai), dit

    def test_les_retours_dans_l_ordre(self):
        self.assertEqual(self.rassembler(), ([], []))
        self.assertEqual(self.rassembler(lambda *recu: recu, lambda *_: None), ([("matin", 5.0), None], []))

    def test_celle_qui_echoue_ou_traine_n_arrete_pas_les_autres(self):
        def casse(*_):
            raise ValueError("panne")

        def sort(*_):
            raise SystemExit(1)

        fin, debut = threading.Event(), time.monotonic()
        self.addCleanup(fin.set)
        self.assertEqual(self.rassembler(casse, lambda *_: fin.wait(20), sort, lambda *_: ["bon"]), ([["bon"]], ["module (brief) : ValueError : panne", "module (brief) : rien au bout de 0.05 s, la suite part sans lui"]))
        self.assertLess(time.monotonic() - debut, 5)


if __name__ == "__main__":
    unittest.main()
