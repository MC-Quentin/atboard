"""La fiche d'une tâche, la copie de ses échanges, ce que reçoit l'agent qui prend la suite, et ce qui en reste après son worktree.

De vrais journaux de deux comptes, un vrai dépôt jetable (tests/test_sans_pr.py) ; ni agent, ni GitHub.

    python3 -m unittest tests.test_contexte
"""

import json
import os
import sys
import time
import unittest
from unittest import mock

from atboard import conversations
from atboard.contexte import archives, constats, fiche
from atboard.conversations import copie, etat, transcription
from atboard.moteurs import ecriture, faits
from atboard.pr import decider, github, validation
from atboard.socle import depot, modules, reglages
from atboard.taches import lancement, menage, noter, registre, terminer, worktrees
from atboard.versions import contexte, echanges
from tests import test_page, test_sans_pr
from tests.aides import TETE, pr

LUI = fiche.LUI


class AvecTache(test_sans_pr.SansPR):
    """Une tâche dans son worktree, et deux comptes qui peuvent y parler."""

    def setUp(self):
        super().setUp()
        self.gardes = f"{self.tmp}/etat/contextes"
        for nom, valeur in (("CONTEXTES", self.gardes), ("AGENTS", f"{self.tmp}/agents"), ("PROFILS", {}), ("AUTRES", {"gem": "gemini", "mis": "mistral"}), ("STATE", f"{self.tmp}/etat"),
                            ("RELECTURE", f"{self.tmp}/etat/relecture"), ("NOMS_COMPTES", {"gem": "Gemini", "mis": "Mistral"})):  # fmt: skip
            self.remplacer(reglages, nom, valeur)
        self.chemin = self.tache("t")
        self.t = time.time() - 5000

    def parler(self, compte, *dits, outils=False):
        """Une conversation neuve de ce compte ; chaque journal est plus récent que le précédent."""
        c = ecriture.Conversation(compte, self.chemin)
        for demande, reponse in dits:
            c.demande(demande)
            if outils:
                c.ranger(faits.Outil("o1", "Bash", {"command": "cat secret.txt"}))
                c.ranger(faits.Rendu("o1", "CONTENU-D-UN-FICHIER", False))
            c.ranger(faits.Texte(reponse))
            c.fin(1)
        fichier = f"{ecriture.dossier(compte, self.chemin)}/{c.session}.jsonl"
        self.t += 100
        os.utime(fichier, (self.t, self.t))
        return fichier

    def textes(self, nom="t"):
        return [(m["compte"], m["qui"], m["texte"]) for m in copie.messages(nom)]


class Copie(AvecTache):
    def test_les_paroles_de_tous_les_agents_jamais_les_sorties_d_outils(self):
        self.parler("gem", ("Corrige le tri", "Deux pistes."), outils=True)
        self.parler("mis", ("La deuxième", "Faite."))
        copie.garder(self.chemin)
        attendu = [("gem", "moi", "Corrige le tri"), ("gem", "agent", "Deux pistes."), ("mis", "moi", "La deuxième"), ("mis", "agent", "Faite.")]
        self.assertEqual(self.textes(), attendu)
        with open(f"{self.gardes}/t/echanges.jsonl", encoding="utf-8") as f:
            texte = f.read()
        self.assertFalse("CONTENU-D-UN-FICHIER" in texte or "secret.txt" in texte)
        copie.garder(self.chemin)
        self.assertEqual(self.textes(), attendu)  # rien n'est redit

    def test_elle_s_allonge_sans_couper_une_ligne_qui_s_ecrit(self):
        fichier = self.parler("gem", ("un", "deux"))
        copie.garder(self.chemin)
        with open(fichier, encoding="utf-8") as f:
            ligne = json.dumps({**json.loads(f.readline()), "uuid": "neuf", "message": {"role": "user", "content": "trois"}}) + "\n"
        for morceau, attendu in ((ligne[:40], 2), (ligne[40:], 3)):
            with open(fichier, "a", encoding="utf-8") as f:
                f.write(morceau)
            copie.garder(self.chemin)
            self.assertEqual(len(self.textes()), attendu)

    def test_lisible_de_son_seul_proprietaire(self):
        avant = os.umask(0)
        self.addCleanup(os.umask, avant)
        self.parler("gem", ("un", "deux"))
        copie.garder(self.chemin)
        fiche.ajouter("t", "decision", "On garde SQLite", "gem")
        modes = {nom: oct(os.stat(f"{self.gardes}/{nom}").st_mode & 0o777) for nom in ("", "t", "t/echanges.jsonl", "t/lus.json", "t/fiche.json")}
        self.assertEqual(modes, {"": "0o700", "t": "0o700", "t/echanges.jsonl": "0o600", "t/lus.json": "0o600", "t/fiche.json": "0o600"})

    def test_sa_taille_est_bornee_et_elle_dit_ce_qui_manque(self):
        with mock.patch.multiple(copie, TACHE=9000, RESTE=6000, MESSAGE=600):
            self.parler("gem", ("La consigne", "ok"), *((f"demande {k}", f"réponse {k} " + "x" * 900) for k in range(20)))
            copie.garder(self.chemin)
            self.assertLess(os.path.getsize(f"{self.gardes}/t/echanges.jsonl"), 9000)
            dits = [t for _, _, t in self.textes()]
        self.assertEqual((dits[0], dits[1]), ("La consigne", "Des échanges plus anciens ne sont plus gardés"))
        self.assertTrue(dits[-1].startswith("réponse 19 ") and "\n[…]\n" in dits[-1])

    def test_rien_sans_dossier_ni_pour_un_nom_qui_en_sort(self):
        for nom in ("", "..", ".x", "a/b", None):
            self.assertIsNone(copie.dossier(nom))
        with mock.patch.object(reglages, "CONTEXTES", ""):
            self.parler("gem", ("un", "deux"))
            copie.garder(self.chemin)
            self.assertEqual((copie.messages("t"), archives.lister(), archives.existe("t")), ([], [], False))

    def test_une_page_apres_l_autre(self):
        self.parler("gem", *((f"d{k}", f"r{k}") for k in range(5)))
        copie.garder(self.chemin)
        fin, reste = copie.page("t", limite=4)
        self.assertEqual(([m["texte"] for m in fin], reste), (["d3", "r3", "d4", "r4"], True))
        avant, reste = copie.page("t", fin[0]["id"], limite=10)
        self.assertEqual(([m["texte"] for m in avant], reste), (["d0", "r0", "d1", "r1", "d2", "r2"], False))
        self.assertEqual(copie.page("t", "inconnu"), ([], False))


class Chronologie(AvecTache):
    def test_un_seul_fil_apres_un_changement_d_agent(self):
        self.parler("gem", ("Corrige le tri", "Deux pistes."))
        seule = etat.lire(self.chemin, False)
        self.assertEqual(([m["compte"] for m in seule["messages"]], os.path.exists(self.gardes)), (["gem", "gem"], False))  # un seul journal : rien à copier pour l'afficher
        self.parler("mis", ("La deuxième", "Faite."))
        vu = etat.lire(self.chemin, False)
        self.assertEqual([(m["compte"], m["texte"]) for m in vu["messages"]], [("gem", "Corrige le tri"), ("gem", "Deux pistes."), ("mis", "La deuxième"), ("mis", "Faite.")])
        self.assertEqual((vu["compte"], vu["tronque"]), ("mis", False))
        self.assertTrue(etat.lire(self.chemin, False, limite=3)["tronque"])

    def test_un_etat_qui_ne_s_ecrit_pas_ne_cache_pas_la_conversation(self):
        self.parler("gem", ("un", "deux"))
        self.parler("mis", ("trois", "quatre"))
        with mock.patch.object(copie, "ouvrir", side_effect=PermissionError), mock.patch.object(copie.commun, "dire"):
            self.assertEqual([m["texte"] for m in etat.lire(self.chemin, False)["messages"]], ["trois", "quatre"])


class Fiche(AvecTache):
    def test_noter_regler_corriger_verifier(self):
        for genre, texte in (("decision", "On garde SQLite"), ("decision", "Pas de cache"), ("reste", "Essayer sur un téléphone")):
            fiche.ajouter("t", genre, texte, "gem")
        self.assertEqual(fiche.ajouter("t", "decision", "On garde  SQLite", "gem")["id"], "D1")  # le même ne se note pas deux fois
        fiche.regler("t", "d2", "gem")
        self.assertEqual(fiche.ajouter("t", "decision", "Un index", "gem")["id"], "D3")  # une référence ne sert qu'une fois
        fiche.corriger("t", "D1", "On garde SQLite, en lecture seule")
        self.assertEqual(fiche.verifier("t", "R1")["id"], "V1")
        self.assertEqual([(p["id"], p["texte"], p["par"]) for p in fiche.ouverts(fiche.lire("t"))],
                         [("D1", "On garde SQLite, en lecture seule", LUI), ("V1", "Essayer sur un téléphone", "gem"), ("D3", "Un index", "gem")])  # fmt: skip
        for geste in (lambda: fiche.regler("t", "D1", "gem"), lambda: fiche.regler("t", "D2", LUI), lambda: fiche.ajouter("t", "avis", "une phrase", "gem"), lambda: fiche.ajouter("t", "decision", "x" * 401, "gem")):
            self.assertRaises(ValueError, geste)

    def test_l_objectif_du_proprietaire_n_est_change_que_par_lui(self):
        fiche.ajouter("t", "objectif", "Un tri stable", "gem")
        fiche.ajouter("t", "objectif", "Un tri stable et rapide", LUI)
        self.assertRaises(ValueError, fiche.ajouter, "t", "objectif", "Tout réécrire", "gem")
        self.assertEqual([p["texte"] for p in fiche.ouverts(fiche.lire("t"), "objectif")], ["Un tri stable et rapide"])

    def test_declare_n_est_pas_verifie(self):
        fiche.ajouter("t", "verifie", "Le tri marche sur mobile", "gem")
        fiche.prouver("t", "npm test", 1, TETE, [], "gem")
        fiche.prouver("t", "npm test", 0, TETE, ["a.txt"], "gem")  # relancé : le dernier fait foi
        dit = fiche.en_texte("t", [{"dit": "CI de la PR #7 réussie"}], "b" * 40)
        vu, declare = dit.split("Déclaré par un agent, que personne n'a vérifié :\n")
        self.assertEqual(declare, "- V1 Le tri marche sur mobile")
        self.assertIn("- CI de la PR #7 réussie\n", vu)
        self.assertIn(f"npm test — test réussi au commit {TETE[:8]} avec des modifications non commitées, le code a changé depuis", vu)
        self.assertNotIn("échec", vu)
        fiche.corriger("t", "V1", "Le tri marche sur mobile et tablette")
        self.assertEqual(fiche.preuve(fiche.ouverts(fiche.lire("t"), "verifie")[0]), "")  # récrit n'est pas vérifié

    def test_trop_longue_elle_garde_les_decisions_et_dit_ce_qui_manque(self):
        for k in range(20):
            fiche.ajouter("t", "ref", f"référence {k} " + "x" * 300, "gem")
            fiche.ajouter("t", "decision", f"décision {k} " + "x" * 150, "gem")
        dit = fiche.en_texte("t")
        self.assertLess(len(dit), fiche.PLACE + 300)
        self.assertEqual((dit.count("décision"), "référence 0 " in dit), (20, False))
        self.assertRegex(dit, r"\(\d+ de plus : .+ noter\)$")

    def test_une_fiche_abimee_est_une_fiche_vide(self):
        copie.ouvrir("t")
        for contenu in ("{", "[]", '{"points": [1, {"genre": "x"}, {"id": "D1", "genre": "decision"}]}'):
            with open(f"{self.gardes}/t/fiche.json", "w", encoding="utf-8") as f:
                f.write(contenu)
            self.assertEqual((fiche.lire("t")["points"], fiche.en_texte("t")), ([], ""), contenu)

    def test_ce_que_l_outil_constate(self):
        self.remplacer(validation, "de", lambda numero: {"sha": TETE, "tetes": []} if numero == 7 else {})
        relue = {"sha": "b" * 40, "remarques": [{"id": "R1", "gravite": "important", "texte": "x"}]}
        os.makedirs(reglages.RELECTURE)
        with open(f"{reglages.RELECTURE}/7.json", "w", encoding="utf-8") as f:
            json.dump(relue, f)
        self.assertEqual([(c["par"], c["ok"]) for c in constats.de(pr())], [("ci", True), ("relecture", False), ("proprietaire", True)])
        self.assertEqual(constats.de(None), [])
        self.assertEqual(constats.de(pr(number=8, statusCheckRollup=[])), [])  # aucun contrôle joué ne prouve rien
        self.assertEqual([c["dit"] for c in constats.de(pr(number=8, state="MERGED", statusCheckRollup=[]))], ["PR #8 fusionnée dans main"])


class Noter(AvecTache):
    def noter(self, *args):
        return self.dire(noter.cmd_noter, *args, cwd=self.chemin)

    def test_une_phrase_a_la_fois_au_nom_de_l_agent_qui_parle(self):
        self.parler("mis", ("un", "deux"))
        self.assertEqual(self.noter(), (0, f"Rien de noté. Genres : {', '.join(fiche.GENRES)}.\n"))
        self.assertEqual(self.noter("décision", "On garde SQLite", "question", "Quel format de date ?"), (0, "D1 noté, Q1 noté.\n"))
        self.assertEqual(self.noter("--regler", "Q1"), (0, "Q1 réglé.\n"))
        self.assertEqual([(p["id"], p["par"]) for p in fiche.ouverts(fiche.lire("t"))], [("D1", "mis")])
        self.assertIn("Décisions :\n- D1 On garde SQLite", self.noter()[1])
        self.assertEqual((self.noter("decision")[0], self.noter("avis", "une phrase")[0]), (2, 2))

    def test_ce_que_le_proprietaire_change_se_dit_une_fois_au_prochain_passage(self):
        self.noter("decision", "On garde SQLite")
        fiche.corriger("t", "D1", "On passe à PostgreSQL")
        self.assertIn("Le propriétaire a changé la fiche depuis ton dernier passage :\n- D1 : On passe à PostgreSQL", self.noter("reste", "La migration")[1])
        self.assertEqual(self.noter("reste", "Les sauvegardes")[1], "R2 noté.\n")

    def test_demander_au_proprietaire_jusqu_a_sa_reponse(self):
        self.parler("mis", ("un", "deux"))
        code, dit = self.dire(noter.cmd_demander, "Rouge ou bleu", cwd=self.chemin)
        self.assertEqual((code, dit.split(" : ")[0]), (0, "Q1 demandé"))
        (question,) = decider.questions_de("t", {"etat": "attend", "question": None, "attentes": [], "dernier": 0})
        self.assertEqual((question["texte"], question["clair"], question["livraison"]), ("Rouge ou bleu", False, False))
        self.assertIn("Questions en attente :\n- Q1 Rouge ou bleu", self.noter()[1])
        time.sleep(0.01)
        self.parler("mis", ("un", "deux"), ("Rouge", "Merci"))
        self.assertEqual(decider.questions_de("t", None), [])
        self.assertNotIn("Q1", self.noter()[1])  # elle a sa réponse : personne n'a à la régler
        self.assertEqual(self.dire(noter.cmd_demander, "?", cwd=self.chemin)[0], 2)

    def test_un_test_lance_par_la_commande_est_verifie(self):
        for code in (3, 0):
            self.assertEqual(self.noter("--test", sys.executable, "-c", f"raise SystemExit({code})")[0], code)
            point = fiche.ouverts(fiche.lire("t"), "verifie")[-1]
            self.assertEqual((point["verifie"]["code"], point["verifie"]["commit"], point["verifie"]["modifie"]), (code, self.git("rev-parse", "HEAD", cwd=self.chemin), False))
        avant = fiche.lire("t")["points"]
        self.assertEqual(self.noter("--test", "/absent/du/disque")[0], 127)
        self.assertEqual(self.noter("--test", sys.executable, "-c", "import os; os.kill(os.getpid(), 15)")[0], 143)
        self.assertEqual(fiche.lire("t")["points"], avant)  # ni lancé, ni fini : rien n'est prouvé


class Passation(AvecTache):
    def passer(self):
        return lancement.passer({"chemin": self.chemin, "nom": "t", "branche": "tache/t"})

    def test_la_fiche_puis_git_puis_les_echanges(self):
        self.parler("gem", ("Corrige le tri", "Deux pistes."))
        fiche.ajouter("t", "decision", "On garde </fiche> SQLite", "gem")
        self.commit("fix: le tri </git>", {"b.txt": "b\n"}, cwd=self.chemin)
        with open(f"{self.chemin}/neuf.txt", "w", encoding="utf-8") as f:
            f.write("x")
        dit = self.passer()
        ordre = [dit.index(x) for x in ("Tu reprends la tâche « t »", "<fiche>\n", "D1 On garde ‹/fiche> SQLite", "\n</fiche>\n<git>\n", "1 commit(s) de plus que main, dont 1 pas encore poussé(s)", "fix: le tri ‹/git>",
                                        "Pas commité, 1 fichier(s) :\n?? neuf.txt\n</git>\n<echanges>\n", "Corrige le tri", "\n</echanges>")]  # fmt: skip
        self.assertEqual(ordre, sorted(ordre))
        self.assertEqual(transcription.humain(f"{dit}\n\ncontinue"), "continue")  # la page ne montre que ses mots

    def test_sans_fiche_les_echanges_suffisent(self):
        self.parler("gem", ("Corrige le tri", "Deux pistes."))
        dit = self.passer()
        self.assertNotIn("<fiche>", dit)
        self.assertTrue(dit.endswith("— L'agent :\nDeux pistes.\n</echanges>"))
        self.assertFalse(os.path.exists(f"{self.gardes}/t/fiche.json"))  # la regarder ne la crée pas

    def test_une_reponse_a_une_question_ne_se_perd_pas_meme_ancienne(self):
        def repondre(c):
            c._ecrire("assistant", message={"id": "m", "role": "assistant", "content": [{"type": "tool_use", "id": "q1", "name": "AskUserQuestion", "input": {"questions": [{"question": "Quelle base ?"}]}}]})
            c._ecrire("user", toolUseResult={"questions": [{"question": "Quelle base ?"}], "answers": {"Quelle base ?": "SQLite"}}, message={"role": "user", "content": [{"type": "tool_result", "tool_use_id": "q1", "content": "ok"}]})

        for suivants, titre in ((0, "— Le propriétaire répond :\nQuelle base ? → SQLite"), (20, "question → réponse :\n- Quelle base ? → SQLite")):
            c = ecriture.Conversation("gem", self.chemin)
            c.demande("Choisis une base")
            repondre(c)
            for k in range(suivants):
                c.demande(f"suite {k}")
                c.ranger(faits.Texte(f"fait {k}"))
            dit = conversations.recit(self.chemin, "Choisis une base")
            self.assertIn(titre, dit)
            self.assertEqual(dit.count("→ SQLite"), 1)
            os.unlink(f"{c.ici}/{c.session}.jsonl")
            os.unlink(f"{self.gardes}/t/echanges.jsonl")

    def test_les_echanges_survivent_au_journal_efface_par_son_programme(self):
        fichier = self.parler("gem", ("Corrige le tri", "Deux pistes."))
        self.parler("mis", ("La deuxième", "Faite."))
        copie.garder(self.chemin)
        os.unlink(fichier)
        dit = conversations.recit(self.chemin, "Corrige le tri")
        self.assertEqual([dit.count(x) for x in ("Corrige le tri", "Deux pistes.", "La deuxième", "Faite.")], [1] * 4)


class Archives(AvecTache):
    def test_la_fiche_et_les_echanges_survivent_au_worktree(self):
        self.parler("gem", ("Corrige le tri", "Fait."))
        fiche.ajouter("t", "decision", "On garde SQLite", "gem")
        self.commit("fix: le tri", {"b.txt": "b\n"}, cwd=self.chemin)
        self.pousser(self.chemin)
        self.prs = [pr(headRefName="tache/t", state="MERGED")]
        worktrees.remove_worktree(self.chemin)
        self.assertEqual((os.path.exists(self.chemin), registre.reg_read("t")), (False, {}))
        (finie,) = archives.lister()
        self.assertEqual({k: finie[k] for k in ("nom", "titre", "compte", "pr")}, {"nom": "t", "titre": "Tri de la liste", "compte": "gem", "pr": 7})
        self.assertEqual([m["texte"] for m in copie.messages("t")], ["Corrige le tri", "Fait."])
        self.assertIn("PR #7 fusionnée dans main", [c["dit"] for c in fiche.lire("t")["fin"]["constats"]])
        self.assertEqual((self.git("branch", "--list", "tache/t"), worktrees.unique_name("t")), ("", "t-2"))  # une autre tâche n'écrit pas dans son histoire

    def test_terminer_une_question_garde_sa_reponse(self):
        self.parler("gem", ("Pourquoi ce tri ?", "Parce que."))
        self.dire(terminer.cmd_terminer, "t")
        self.assertEqual((os.path.exists(self.chemin), [m["texte"] for m in copie.messages("t")]), (False, ["Pourquoi ce tri ?", "Parce que."]))

    def test_un_contexte_illisible_n_empeche_pas_de_retirer(self):
        with mock.patch.object(copie, "garder", side_effect=OSError("disque plein")), mock.patch.object(archives.commun, "dire") as dit:
            worktrees.remove_worktree(self.chemin)
        self.assertFalse(os.path.exists(self.chemin))
        dit.assert_called_once_with("contexte de t pas gardé : OSError")

    def test_le_menage_copie_clot_et_borne(self):
        self.parler("gem", ("Corrige le tri", "Fait."))
        for k, nom in enumerate(("vieille", "recente")):
            copie.ouvrir(nom)
            with open(f"{self.gardes}/{nom}/echanges.jsonl", "w", encoding="utf-8") as f:
                f.write("x" * 600)
            fiche.changer(nom, lambda f, k=k: f.update(fin={"t": k + 1, "titre": "x"}))
        copie.ouvrir("disparue")  # son worktree est parti sans passer par l'outil
        with mock.patch.object(archives, "TOUTES", 1400):
            self.dire(menage.cmd_menage, "--oui")
        self.assertEqual({nom: os.path.exists(f"{self.gardes}/{nom}/echanges.jsonl") for nom in ("t", "vieille", "recente")}, {"t": True, "vieille": False, "recente": True})
        self.assertEqual({x["nom"] for x in archives.lister()}, {"vieille", "recente", "disparue"})  # la fiche, elle, reste


class Routes(AvecTache, test_page.AvecService):
    def setUp(self):
        AvecTache.setUp(self)
        gardes = self.tmp  # l'autre `setUp` prend ce nom pour son dossier à lui
        test_page.AvecService.setUp(self)
        self.tmp = gardes
        self.addCleanup(modules.oublier_routes, contexte.ICI)
        self.addCleanup(modules._branches["donnees"].clear)
        contexte.brancher()

    def test_au_proprietaire_seul(self):
        self.parler("gem", ("un", "deux"))
        for route in ("fiche/t", "transmis/t", "echanges/t", "finies"):
            self.assertEqual([self.ask("GET", f"contexte/{route}", qui)[0] for qui in ("autre-admis-0123456789", "inconnu-0123456789", "proprietaire-0123456789")], [403, 401, 200], route)
        geste = {"tache": "t", "geste": "ajouter", "genre": "decision", "texte": "On garde SQLite"}
        self.assertEqual([self.post("contexte/fiche", geste, *x) for x in (("autre-admis-0123456789",), ("proprietaire-0123456789", reglages.APP_ORIGIN), ("proprietaire-0123456789", None))], [403] * 3)
        self.assertEqual(fiche.lire("t")["points"], [])
        self.assertEqual(self.post("contexte/fiche", geste), 200)
        self.assertEqual([p["par"] for p in fiche.lire("t")["points"]], [LUI])

    def test_ce_qui_ne_se_peut_pas(self):
        for route in ("fiche/absente", "fiche/..%2F..", "transmis/", "autre/t", ""):
            self.assertEqual(self.ask("GET", f"contexte/{route}")[0], 404, route)
        for corps, code in (({"tache": "t", "geste": "effacer"}, 404), ({"tache": "absente", "geste": "ajouter"}, 404), ([], 400), ({"tache": "t", "geste": "ajouter", "genre": "decision", "texte": ""}, 400)):
            self.assertEqual(self.post("contexte/fiche", corps), code, corps)

    def test_la_page_montre_mot_pour_mot_ce_qui_part(self):
        self.parler("gem", ("Corrige le tri", "Deux pistes."))
        fiche.ajouter("t", "decision", "On garde SQLite", "gem")
        self.remplacer(lancement, "launch_hidden", mock.Mock())
        self.remplacer(lancement, "tmux", mock.Mock())
        for module, nom, valeur in ((lancement.place, "faire", lambda nom: None), (lancement, "exiger_programme", lambda compte: None), (lancement.systeme, "exiger_compte", lambda compte: None),
                                    (lancement.comptes, "est_claude", lambda compte: False), (lancement, "avec_defaut", lambda *a: ("", "")), (lancement.niveaux, "signaler", mock.Mock())):  # fmt: skip
            self.remplacer(module, nom, valeur)
        self.remplacer(lancement, "lancer_agent", partie := mock.Mock())
        montre = self.ask("GET", "contexte/transmis/t/mis")[1]["texte"]
        self.dire(lancement.cmd_reprendre, "t", "--compte", "mis", "--consigne", "applique la deuxième")
        self.assertEqual(partie.call_args.args[3], f"{montre}\n\napplique la deuxième")
        self.assertIn("D1 On garde SQLite", montre)
        self.assertIn("Lis d'abord AGENTS.md, CLAUDE.md et GEMINI.md", montre)  # ce programme ne les lit pas toutes de lui-même

    def test_elle_montre_ce_que_l_agent_en_place_a_recu_et_les_regles_du_projet(self):
        recu = "Tu reprends la tâche « t » (branche tache/t), dans son worktree. Voilà.\n<fiche>\nD1 On garde SQLite\n</fiche>\n\nApplique la deuxième"
        self.assertIsNone(self.ask("GET", "contexte/transmis/t")[1]["recu"])  # il n'a encore rien reçu
        self.parler("gem", ("Corrige le tri", "Deux pistes."))
        self.parler("mis", (recu, "Fait."), ("Et le reste ?", "Aussi."))
        for nom, texte in (("AGENTS.md", "Teste avant de pousser."), ("secret", "hors du dépôt")):
            with open(f"{self.chemin}/{nom}" if nom != "secret" else f"{self.tmp}/secret", "w", encoding="utf-8") as f:
                f.write(texte)
        os.symlink(f"{self.tmp}/secret", f"{self.chemin}/CLAUDE.md")
        self.assertEqual(self.ask("GET", "contexte/transmis/t")[1]["regles"], [])  # pas commitées : ce n'est pas la règle du projet
        for args in (("add", "-A"), ("commit", "-qm", "règles")):
            depot.git(*args, cwd=self.chemin)
        vu = self.ask("GET", "contexte/transmis/t")[1]
        self.assertEqual((vu["recu"]["compte"], vu["recu"]["texte"]), ("mis", recu))  # le dernier agent, son premier message, ajouts compris
        self.assertEqual(vu["regles"], [{"fichier": "AGENTS.md", "texte": "Teste avant de pousser.", "lien": ""}, {"fichier": "CLAUDE.md", "texte": "", "lien": f"{self.tmp}/secret"}])
        self.assertNotIn("Lis d'abord", self.ask("GET", "contexte/transmis/t")[1]["texte"])

    def test_une_tache_finie_se_relit_et_ne_se_recrit_plus(self):
        self.parler("gem", ("Corrige le tri", "Fait."))
        fiche.ajouter("t", "decision", "On garde SQLite", "gem")
        self.prs = [pr(headRefName="tache/t", state="MERGED")]
        worktrees.remove_worktree(self.chemin)
        self.assertIsNone(echanges.task_path("t"))
        self.assertEqual([m["texte"] for m in self.ask("GET", "contexte/echanges/t")[1]["messages"]], ["Corrige le tri", "Fait."])
        vue = self.ask("GET", "contexte/fiche/t")[1]
        self.assertEqual((vue["fin"]["pr"], [p["texte"] for p in vue["points"]]), (7, ["On garde SQLite"]))
        self.assertEqual([x["nom"] for x in self.ask("GET", "contexte/finies")[1]["finies"]], ["t"])
        self.assertEqual(self.post("contexte/fiche", {"tache": "t", "geste": "retirer", "ref": "D1"}), 404)
        donnees = {}
        modules.appeler("donnees", donnees)
        self.assertEqual(donnees["finies"], {"nombre": 1, "pr": {"7": "t"}, "commits": {}})


class Prs(unittest.TestCase):
    def test_le_service_ne_lit_jamais_les_pr_d_un_seul_lancement(self):
        """`github.prs` les garde pour toute la vie du processus : dans un service, elles seraient celles de son démarrage."""
        with mock.patch.object(github, "github_prs", lambda: [pr(headRefName="a"), pr(headRefName="a", number=3), pr(headRefName="b", isCrossRepository=True)]), mock.patch.object(github, "prs", side_effect=AssertionError):
            self.assertEqual({k: x["number"] for k, x in contexte._prs().items()}, {"a": 7})


if __name__ == "__main__":
    unittest.main()
