"""Les seuils de dépense d'une tâche (atboard/seuils/) : prévenir une fois, arrêter le tour et les sous-agents, attendre le propriétaire.

Ni tmux, ni Claude, ni Discord : l'agent est en mémoire (`Agent`), et répond comme conversations/arret.py.

    python3 -m unittest tests.test_seuils"""

import contextlib
import io
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from atboard.conversations import arret as arret_reel
from atboard.discord import niveaux, point
from atboard.jetons import releve
from atboard.pr import decider, questions
from atboard.seuils import accord, etat, regle, veiller
from atboard.socle import ajustes, commun, depot
from atboard.taches import lancement, trouver
from atboard.versions import echanges, tranche
from tests.test_ajustes import ALERTE, ARRET, AvecAjustes

OPUS, SANS_PRIX = "claude-opus-5-6", "gpt-6-sol"
JETONS_PAR_DOLLAR = 50_000  # d'Opus, écrits


class Agent:
    """Une session. `file` : les messages en attente, dont chacun part après un arrêt ; `echecs` : les arrêts qui ne prendront pas."""

    def __init__(self, tour=False, sous=0, file=0, demande=False, joignable=True):
        self.tour, self.sous, self.file, self.demande, self.joignable = tour, sous, file, demande, joignable
        self.echecs, self.non_lu, self.reveils, self.coupes, self.ecrit = 0, False, 0, [], 0

    def interrompre(self):
        if self.echecs:
            self.echecs -= 1
            return None, arret_reel.PAS_CONFIRME
        if self.tour:
            self.tour, fait = False, "message" if self.non_lu else "agent"
            self.non_lu = False
            if self.file:
                self.file, self.tour = self.file - 1, True
        elif self.sous:
            self.sous, fait = 0, "sous_agents"
            if self.reveils:
                self.reveils, self.tour = self.reveils - 1, True
        else:
            return None, arret_reel.RIEN
        self.coupes.append(fait)
        return fait, None

    def vue(self):
        return {"etat": "travaille" if self.tour or self.sous else "attend", "detail": "autorisation" if self.demande else "sous_agents" if self.sous and not self.tour else None,
                "nb_sous_agents": self.sous, "dernier": int(self.ecrit), "url": None, "question": None, "attentes": []}  # fmt: skip


class AvecTaches(AvecAjustes):
    def setUp(self):
        super().setUp()
        self.agents, self.couts, self.delegues, self.modele, self.dits = {}, {}, {}, OPUS, []
        faux = SimpleNamespace(
            arret=arret_reel, joignable=lambda nom: self.agents[nom].joignable, resume=lambda chemin, vivante: self.agents[chemin[3:]].vue(),
            interrompre=lambda nom, chemin: self.agents[nom].interrompre(), autre_demande=lambda chemin: self.agents[chemin[3:]].ecrit,
            attentes=SimpleNamespace(de=lambda nom: [{"id": "1", "t": 1, "outil": "Bash", "entree": {}}] if nom in self.agents and self.agents[nom].demande else [], QUESTION="AskUserQuestion"),
            contenu=SimpleNamespace(NOMS={}, questions=lambda entree: []), copie=SimpleNamespace(dossier=lambda nom: None))  # fmt: skip
        for objet, nom, valeur in ((veiller, "conversations", faux), (tranche, "conversations", faux), (decider, "conversations", faux), (veiller, "PAUSE", 0),
                                   (releve, "lire", self.resume), (depot, "worktrees", lambda: [{"nom": n, "chemin": f"/w/{n}", "branche": f"tache/{n}"} for n in self.agents]),
                                   (niveaux, "signaler", lambda genre, texte: self.dits.append((genre, texte)))):  # fmt: skip
            self.poser(objet, nom, valeur)

    def tache(self, nom="route", cout=0, delegue=0, titre="", **agent):
        commun.ecrire_json(f"{self.tmp}/taches/{nom}.json", {"nom": nom, "cree": "2026-01-01T00:00:00Z", **({"titre": titre} if titre else {})})
        self.agents[nom], self.couts[nom], self.delegues[nom] = Agent(**agent), cout, delegue
        return self.agents[nom]

    def resume(self):
        n = lambda dollars: {self.modele: [0, 0, 0, 0, round(dollars * JETONS_PAR_DOLLAR)]}  # noqa: E731
        maintenant = int(time.time())
        return {"v": releve.VERSION, "releve": maintenant, "taches": {nom: [{"debut": maintenant - 60, "fin": maintenant, "comptes": {"principal": n(cout)}, **({"delegue": n(self.delegues[nom])} if self.delegues.get(nom) else {})}]
                                                                     for nom, cout in self.couts.items()}}  # fmt: skip

    def releve(self, **couts):
        self.couts.update(couts)
        veiller.verifier(releve.lire())

    def arret(self, nom="route"):
        return (regle.arret_de(nom) or {}).get("etat")

    def situation(self, nom="route"):
        return regle.situation(nom, releve.de_tache(releve.lire(), nom))


class Alerte(AvecTaches):
    def test_une_fois_par_seuil_franchi(self):
        self.tache(titre="Trier la liste", cout=10)
        self.releve()
        self.delegues["route"] = 26
        self.releve(route=52)
        self.releve(route=60)
        self.assertEqual([genre for genre, _ in self.dits], ["question"])
        for mot in ("Trier la liste", "seuil d'alerte de 50 $", "52 $ d'équivalent API", "50 % par ses sous-agents", "#ouvrir=route"):
            self.assertIn(mot, self.dits[0][1])
        self.assertEqual((self.situation()["alerte"], self.situation()["arret"], self.situation()["atteint"]), (50, None, False))

    def test_changer_le_seuil_ne_la_redit_pas_un_seuil_plus_haut_si(self):
        self.tache(cout=10)
        self.releve()
        self.releve(route=52)
        for seuil in (40, 51, 0, 50):
            ajustes.regler({ALERTE: seuil})
            self.releve()
        self.assertEqual(len(self.dits), 1)
        ajustes.regler({ALERTE: 100})
        self.releve(route=90)
        self.assertEqual((len(self.dits), self.situation()), (1, None))
        self.releve(route=101)
        self.assertIn("seuil d'alerte de 100 $", self.dits[1][1])

    def test_le_premier_releve_ne_derange_pas_pour_les_vieilles_taches(self):
        self.tache("vieille", cout=300)
        self.tache("jeune", cout=20)
        self.releve()
        self.assertEqual((self.dits, self.situation("vieille")["alerte"]), ([], 50))  # la page, elle, le montre
        ajustes.regler({ALERTE: 15})  # baissé : la jeune est déjà au-dessus
        self.releve(jeune=22)
        self.assertEqual(self.dits, [])

    def test_eteinte_rien_ne_se_dit_ni_ne_se_montre(self):
        ajustes.regler({ALERTE: 0})
        agent = self.tache(cout=500, tour=True)
        self.releve()
        self.releve(route=900)
        self.assertEqual((self.dits, self.situation(), agent.coupes, regle.en_attente("route"), accord.refus("route"), accord.donner("route")), ([], None, [], [], None, None))

    def test_un_nom_qui_ressert_est_une_autre_tache(self):
        self.tache(cout=10)
        self.releve()
        self.releve(route=60)
        commun.ecrire_json(f"{self.tmp}/taches/route.json", {"nom": "route", "cree": "2026-02-02T00:00:00Z"})
        self.releve(route=10)
        self.releve(route=55)
        self.assertEqual(len(self.dits), 2)

    def test_au_prochain_point_si_le_niveau_le_dit(self):
        """L'alerte suit le niveau du genre « question » : une ligne au point, sous son titre."""
        self.assertEqual(point._evenements([{"genre": "question", "texte": "Trier passe ton seuil"}]), ["Seuils d'alerte passés :", "- Trier passe ton seuil"])


class SansPrix(AvecTaches):
    def test_le_seuil_ne_s_applique_pas_et_la_page_le_dit(self):
        ajustes.regler({ARRET: 60})
        self.modele = SANS_PRIX
        agent = self.tache(cout=1, tour=True)
        self.releve()
        self.releve(route=5000)
        self.assertEqual((self.dits, agent.coupes, self.situation(), accord.refus("route")), ([], [], {"sans_prix": True}, None))


class Arret(AvecTaches):
    def setUp(self):
        super().setUp()
        ajustes.regler({ALERTE: 0, ARRET: 100})

    def test_le_tour_puis_les_sous_agents(self):
        agent = self.tache(cout=104, delegue=52, tour=True, sous=3)
        self.releve()
        self.assertEqual((agent.coupes, self.arret()), (["agent", "sous_agents"], "arrete"))
        vu = self.situation()
        self.assertEqual((vu["atteint"], vu["limite"], vu["tranche"], vu["part"], vu["arret"]["etat"]), (True, 100, 100, 50, "arrete"))

    def test_sous_le_seuil_ou_au_repos_rien_n_est_coupe(self):
        jeune, finie = self.tache("jeune", cout=99, tour=True), self.tache("finie", cout=150)
        self.releve()
        self.assertEqual((jeune.coupes, finie.coupes, self.arret("jeune"), self.arret("finie")), ([], [], None, None))
        self.assertTrue(self.situation("finie")["atteint"])  # lui écrire vaudra accord

    def test_ce_qui_repart_juste_apres_est_coupe_aussi(self):
        agent = self.tache(cout=104, tour=True, sous=1, file=1)
        agent.reveils = 1  # un sous-agent coupé rend la main à l'agent
        self.releve()
        self.assertEqual((agent.coupes, self.arret()), (["agent", "agent", "sous_agents", "agent"], "arrete"))

    def test_un_arret_qui_n_a_pas_pris_se_dit_et_se_retente(self):
        agent = self.tache(cout=104, tour=True)
        agent.echecs = 1
        self.releve()
        self.assertEqual((self.arret(), self.situation()["arret"]["raison"], agent.tour), ("rate", arret_reel.PAS_CONFIRME, True))
        self.assertIn("L'arrêt n'a pas pris", regle.en_attente("route")[0]["texte"])
        depuis = regle.arret_de("route")["t"]
        self.releve(route=106)
        self.assertEqual((self.arret(), agent.tour, regle.arret_de("route")["t"], regle.arret_de("route")["montant"]), ("arrete", False, depuis, 106))

    def test_un_agent_qui_repart_sans_cesse_n_est_pas_dit_arrete(self):
        self.tache(cout=104, tour=True, file=50)
        self.releve()
        self.assertEqual((self.arret(), self.situation()["arret"]["raison"]), ("rate", veiller.REPART))

    def test_reveille_plus_tard_il_est_recoupe(self):
        agent = self.tache(cout=104, tour=True)
        self.releve()
        agent.tour = True  # une commande de fond qui finit
        self.releve(route=105)
        self.assertEqual((agent.coupes, agent.tour, self.arret()), (["agent"] * 2, False, "arrete"))

    def test_une_demande_ouverte_n_est_pas_touchee(self):
        agent = self.tache(cout=104, tour=True, demande=True)
        self.releve()
        self.assertEqual((agent.coupes, agent.demande, self.arret()), ([], True, "demande"))
        self.assertIn("on n'y a pas touché", regle.en_attente("route")[0]["texte"])
        agent.demande = False  # il a répondu : cela n'accorde rien
        self.releve()
        self.assertEqual((agent.coupes, self.arret()), (["agent"], "arrete"))

    def test_un_message_pas_encore_lu_ne_se_perd_pas_en_silence(self):
        self.tache(cout=104, tour=True).non_lu = True
        self.releve()
        self.assertTrue(self.situation()["arret"]["rendu"])
        self.assertIn("renvoie-le", regle.en_attente("route")[0]["texte"])

    def test_une_session_qui_n_est_pas_a_l_outil_n_est_jamais_arretee(self):
        agent = self.tache(cout=900, tour=True, joignable=False)  # ouverte depuis l'app Claude
        self.couts["hors-worktree"] = 900  # une conversation sans worktree de tâche
        self.releve()
        self.assertEqual((agent.coupes, self.arret(), self.arret("hors-worktree")), ([], None, None))

    def test_une_session_illisible_ne_laisse_pas_courir_les_autres(self):
        self.tache("a", cout=104, tour=True).interrompre = mock.Mock(side_effect=OSError("tmux"))
        autre = self.tache("b", cout=104, tour=True)
        with contextlib.redirect_stderr(io.StringIO()) as dit:
            self.releve()
        self.assertEqual((autre.coupes, "seuil d'arrêt de a : OSError" in dit.getvalue()), (["agent"], True))

    def test_sa_pr_n_est_pas_prete_tant_que_son_tour_est_coupe(self):
        self.tache(cout=104, tour=True)
        self.assertTrue(decider.prete(True, 0, False, None, "route"))
        self.releve()
        self.assertFalse(decider.prete(True, 0, False, None, "route"))
        accord.donner("route")
        self.assertTrue(decider.prete(True, 0, False, None, "route"))

    def test_relever_ou_eteindre_le_seuil_leve_l_arret(self):
        for seuil in (200, 0):
            ajustes.regler({ARRET: 100})
            self.tache(cout=104, tour=True)
            self.releve()
            self.assertEqual(self.arret(), "arrete")
            ajustes.regler({ARRET: seuil})
            self.assertEqual((self.arret(), accord.refus("route")), (None, None))
            self.releve()
            self.assertNotIn("arret", etat.de("route"))

    def test_il_attend_le_proprietaire_comme_une_question(self):
        self.tache(titre="Trier la liste", cout=104, delegue=26, tour=True)
        self.releve()
        [q] = decider.questions_de("route", self.agents["route"].vue())
        self.assertEqual((q["genre"], q["livraison"]), ("seuil", False))
        dit = questions._dit(q, None)
        self.assertEqual(dit["marque"], "**Trier la liste** s'est arrêtée à son seuil de dépense")
        self.assertIn("104 $ d'équivalent API, dont 25 % par ses sous-agents, pour un arrêt à 100 $. L'agent attend ta décision.", dit["texte"])
        self.assertEqual(dit["boutons"][0][0], "Décider")
        attend = {"questions": [{"titre": "Trier", "genre": "seuil", "depuis": 0, "texte": q["texte"], "lien": "https://example.org/"}], "prs": []}
        self.assertIn("**Trier** arrêtée à son seuil de dépense, depuis", point.ce_qui_attend(attend, 60)[0])


class Suite(AvecTaches):
    """Le propriétaire accorde ; personne d'autre."""

    def setUp(self):
        super().setUp()
        ajustes.regler({ARRET: 100})
        self.agent, self.partis, self.echec = self.tache(cout=104, tour=True), [], None
        self.releve()
        self.poser(echanges, "write_to_task", self.ecrire)
        self.poser(echanges, "task_path", lambda nom: f"/w/{nom}" if nom in self.agents else None)

    def ecrire(self, nom, message, *reglage, fichiers=(), compte=""):
        if self.echec:
            return None, self.echec
        self.partis.append(message)
        self.agents[nom].tour = bool(message)
        return "envoye", None

    def test_continuer_accorde_une_tranche_et_relance(self):
        self.assertEqual(tranche.continuer("route"), ("envoye", None))
        self.assertEqual((self.partis, self.arret(), self.agent.tour), ([tranche.CONTINUER], None, True))
        self.releve(route=203)
        self.assertEqual(self.agent.coupes, ["agent"])  # le premier arrêt, et lui seul
        self.releve(route=205)
        self.assertEqual((self.agent.coupes, regle.arret_de("route")["limite"]), (["agent"] * 2, 204))
        self.assertEqual(tranche.continuer("inconnue")[0], None)

    def test_lui_ecrire_vaut_accord_un_reglage_seul_non(self):
        tranche.ecrire("route", "", "opus", "high")
        self.assertEqual(self.arret(), "arrete")
        tranche.ecrire("route", "Finis vite")
        self.assertEqual((self.arret(), etat.de("route")["base"]), (None, 104))

    def test_lui_ecrire_depuis_l_app_claude_aussi(self):
        self.agent.ecrit, self.agent.tour = time.time() + 5, True
        self.releve(route=105)
        self.assertEqual((self.agent.coupes, self.arret(), etat.de("route")["base"]), (["agent"], None, 105))

    def test_un_message_pas_parti_n_accorde_rien(self):
        avant, self.echec = etat.de("route"), "un brouillon occupe déjà la saisie"
        self.assertEqual(tranche.continuer("route"), (None, self.echec))
        self.assertEqual(etat.de("route"), avant)
        with mock.patch.object(echanges, "write_to_task", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            tranche.ecrire("route", "x")
        self.assertEqual(etat.de("route"), avant)

    def test_au_dela_du_seuil_mais_au_repos_ecrire_accorde_aussi(self):
        self.tache("finie", cout=150)
        self.releve()
        tranche.ecrire("finie", "Encore un point")
        self.releve(finie=160)
        self.assertEqual((self.agents["finie"].coupes, etat.de("finie")["base"]), ([], 150))

    def test_devant_une_demande_continuer_accorde_sans_ecrire(self):
        self.agent.demande = True
        self.assertEqual(tranche.continuer("route"), ("accordee", None))
        self.assertEqual((self.partis, self.arret()), ([], None))

    def test_accorder_pendant_l_arret_l_emporte(self):
        """« Continuer », ou un message, touché alors que le relevé est en train de couper."""
        self.agent.tour = True
        coupe = self.agent.interrompre
        self.agent.interrompre = lambda: (accord.donner("route"), coupe())[1]
        self.releve(route=106)
        self.assertEqual((self.arret(), etat.de("route")["base"], len(self.agent.coupes)), (None, 106, 2))

    def test_ni_l_outil_ni_un_autre_agent_ne_la_relancent(self):
        envoye, ouverte = mock.Mock(return_value=None), mock.Mock()
        for vivante in (True, False):
            with mock.patch.object(trouver, "find_task", lambda nom: {"nom": nom, "chemin": f"/w/{nom}", "branche": f"tache/{nom}"}), mock.patch.object(lancement.systeme, "session_alive", lambda chemin: vivante), \
                    mock.patch.object(lancement.conversations, "envoyer", envoye), mock.patch.object(lancement, "launch_hidden", ouverte):  # fmt: skip
                for commande in (lancement.cmd_ecrire, *([] if vivante else [lancement.cmd_reprendre])):
                    with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()) as dit:
                        commande(["route", "--consigne=corrige ta PR"])
                    self.assertIn("seul le propriétaire la relance, depuis la page", dit.getvalue())
        envoye.assert_not_called()
        ouverte.assert_not_called()
        self.assertEqual(self.arret(), "arrete")

    def test_un_message_refuse_a_une_tache_finie_au_dela_du_seuil_se_voit(self):
        self.tache("finie", cout=150)
        self.releve()
        self.assertEqual(self.arret("finie"), None)
        self.assertIn("150 $ pour un arrêt à 100 $", accord.refus("finie"))
        self.assertEqual(self.arret("finie"), "arrete")


class Compte(AvecTaches):
    def test_a_la_suite_du_releve_et_sans_le_faire_echouer(self):
        self.tache(cout=60)
        with mock.patch.object(releve, "cmd_jetons", return_value=0) as fait, contextlib.redirect_stderr(io.StringIO()) as dit:
            self.assertEqual(veiller.cmd_jetons([]), 0)
            self.assertEqual(etat.de("route")["alerte"], 60)
            with mock.patch.object(depot, "worktrees", side_effect=RuntimeError("git")):
                self.assertEqual(veiller.cmd_jetons([]), 0)
        self.assertEqual((fait.call_count, "seuils : RuntimeError" in dit.getvalue()), (2, True))

    def test_une_tache_partie_s_oublie(self):
        self.tache(cout=60)
        self.releve()
        del self.agents["route"]
        self.releve()
        self.assertEqual(commun.lire_json(veiller.reglages.SEUILS)["taches"], {})

    def test_ce_qu_ont_coute_les_taches_recentes(self):
        for nom, cout in (("a", 4), ("b", 10), ("c", 74)):
            self.tache(nom, cout=cout)
        vieux = self.resume()
        vieux["taches"]["d"] = [{**vieux["taches"]["c"][0], "fin": vieux["releve"] - 40 * 86400}]
        self.assertEqual(releve.recentes(vieux), {"jours": 30, "combien": 3, "mediane": 10, "max": 74})
        self.assertIsNone(releve.recentes({}))


if __name__ == "__main__":
    unittest.main()
