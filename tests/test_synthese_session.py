"""Ce qu'une session apprend : des sessions dont la réponse est connue d'avance, et ce que la synthèse en dit. Et ce qui se garde sur le disque.

    python3 -m unittest tests.test_synthese_session
"""

import copy
import json
import os
import time
from unittest import mock

from atboard.lab import menage, missions, profils, releves, sessions, synthese_session
from atboard.socle import commun
from tests.test_sessions import PROFIL, AvecSession, moment

SANS_RIEN = {"genre": "calme", "sorte": "", "id": "", "etape": None}


def fil(duree, occupe=0, libre=0, nomme=(), **pistes):
    """Le profil d'un moment de `duree` ms : ce que fil.js a trouvé, et [(nom, ms)] que l'app nomme."""
    noms = [["(petits postes)", "", "", 0], ["(occupé, sans nom)", "", "", 0], ["(au repos)", "", "", 0], ["La sonde du Lab", "Lab", "", 0], *([n, "moteur", "", 0] for n, _ in nomme)]
    arbre = [0, 1, 1000 * (occupe - sum(ms for _, ms in nomme) - 1), 1, 0, 2, 1000 * libre, 1, 0, 3, 1000, 1, *(x for k, (_, ms) in enumerate(nomme) for x in (0, 4 + k, 1000 * ms, 10))]
    autres = [{"id": ident.replace("_", ":"), "arbre": [0, len(noms) - 1, 1000 * ms, 10]} for ident, ms in pistes.items()]
    return {"duree": 1000 * duree, "images": 10, "perdues": 0, "chevauches": 0, "muets": 0, "absents": {"piles": "navigateur", "memoire": "navigateur"}, "noms": noms, "pistes": [{"id": "fil", "arbre": arbre}, *autres]}


def secondes(debut, *trames, genre="glisser", profil=None, **plus):
    """Un moment, d'après ce que dit chacune de ses secondes : [images, la plus longue, retard, occupé, libre]."""
    n, duree = len(trames), 1000 * len(trames)
    images, pire, retard, occupe, libre = (f(t[k] for t in trames) for k, f in enumerate((sum, max, sum, sum, sum)))
    return moment(debut, debut + duree, genre, trame=[x for t in trames for x in t], fluidite={"nombre": images, "duree": duree, "p95": pire, "pire": pire, "longues": 0, "retard": retard},
                  demandees=images, profil=profil or fil(duree, occupe, libre), pire_fil=plus.pop("pire_fil", None), **{"sorte": "canvas", "id": "scene", **plus}) if n else None  # fmt: skip


VITE, LENTE_LIBRE, LENTE_PRISE = [60, 17, 0, 300, 650], [25, 42, 580, 150, 800], [25, 42, 580, 950, 20]


class Synthese(AvecSession):
    def faire(self, *envoyes, **plus):
        self.demander_session()
        _, jeton = self.prendre()
        code, dit = self.envoyer(jeton, *envoyes, raison="arret", **plus)
        self.assertEqual(code, 200, dit)
        s = sessions.trouver(dit["voir"].rpartition("session-")[2])
        return s, synthese_session.faire(s)

    def test_une_baisse_eclatee_en_quinze_moments_est_un_probleme(self):
        """Douze secondes à 25 images par seconde, coupées en moments d'une seconde par des doigts qui se relèvent."""
        genres = ("glisser", "pincer", "toucher")
        s, dit = self.faire(secondes(0, VITE, VITE), *(secondes(1000 * (2 + k), LENTE_LIBRE, genre=genres[k % 3]) for k in range(12)), secondes(14_000, VITE, VITE, id="fermer"))
        [p] = dit["problemes"]
        self.assertEqual((p["sorte"], p["debut"], p["fin"], len(p["moments"])), ("baisse", 2000, 14_000, 12))
        self.assertEqual(p["titre"], "12\u00a0s de suite à 25 images par seconde")
        self.assertEqual((p["nature"], p["perdu"]), (synthese_session.HORS_FIL, 12 * 580))
        self.assertIn("libre 80\u00a0%", p["appui"])
        self.assertIn("revenue d'un coup après « Glisser sur canvas #fermer »", p["indice"])
        self.assertTrue(p["manque"] and "gpu" in p["comment"])
        self.assertRegex(dit["verdict"], r"^Fluide 25\u00a0% du temps : 7\u00a0s d'attente, en 1 problème\. C'est 12\u00a0s de suite")
        gestes = synthese_session.gestes(s)
        self.assertEqual([(g["dit"], len(g["moments"])) for g in gestes], [("Glisser, pincer, toucher : canvas #scene (13 fois)", 13), ("Glisser sur canvas #fermer", 1)])

    def test_la_meme_baisse_le_fil_pris_puis_nomme(self):
        _, dit = self.faire(secondes(0, *[LENTE_PRISE] * 4))
        self.assertEqual((dit["problemes"][0]["nature"], dit["problemes"][0]["cause"]), (synthese_session.FIL, None))
        self.assertIn("atboardLab.suivre", dit["problemes"][0]["comment"])
        self.assertIn("l'app ne nomme encore rien", dit["verdict"])
        _, dit = self.faire(secondes(0, *[LENTE_PRISE] * 4, profil=fil(4000, 3800, 80, [("simuler", 3200), ("dessiner", 300)])))
        p = dit["problemes"][0]
        self.assertEqual((p["cause_dit"], p["manque"], p["comment"]), ("simuler (moteur), 80\u00a0% de ce temps", "", ""))
        self.assertIn("à cause de simuler (moteur)", dit["verdict"])
        self.assertEqual(dit["depenses"]["fil"]["expliquee"], round(3500 / (4000 - 80 - 1), 3))

    def test_un_a_coup_isole_n_est_pas_une_baisse(self):
        saccade = [41, 334, 317, 700, 250]
        _, dit = self.faire(secondes(0, VITE, saccade, VITE, VITE, pire_fil=[330, 0]))
        [p] = dit["problemes"]
        self.assertEqual((p["sorte"], p["titre"], p["nature"], p["perdu"]), ("a_coups", "Un à-coup de 334\u00a0ms", synthese_session.FIL, 317))
        _, dit = self.faire(secondes(0, VITE, saccade, VITE, VITE, pire_fil=[20, 300]))
        self.assertEqual(dit["problemes"][0]["nature"], synthese_session.HORS_FIL)

    def test_un_worker_charge_ne_se_compte_pas_sur_le_fil(self):
        s, dit = self.faire(secondes(0, VITE, VITE, profil=fil(2000, 600, 1300, [("dessiner", 500)], worker_calcul=1900)))
        self.assertEqual(dit["problemes"], [])
        self.assertIn("Rien n'a fait attendre", dit["verdict"])
        self.assertEqual({p["titre"]: p["postes"][0]["ms"] for p in dit["depenses"]["pistes"]}, {"Fil principal": 500, "Worker calcul": 1900})
        vu = dit["depenses"]["fil"]
        self.assertEqual((vu["occupe"], vu["libre"], vu["inconnu"], vu["nomme"], vu["sonde"]), (600, 1300, 100, 500, 1))
        self.assertEqual(vu["occupe"] + vu["libre"] + vu["inconnu"], s["duree"])

    def test_la_carte_graphique_que_dit_l_app(self):
        _, dit = self.faire(secondes(0, *[LENTE_LIBRE] * 3, profil=fil(3000, 450, 2400, [("dessiner", 100)], gpu=2600)))
        p = dit["problemes"][0]
        self.assertEqual((p["cause_dit"], p["nature"]), ("la carte graphique, d'après l'app, 87\u00a0% de ce temps", synthese_session.HORS_FIL))

    def test_l_ouverture_est_un_probleme_a_part(self):
        gele = [6, 690, 900, 960, 0]
        _, dit = self.faire(secondes(0, *[gele] * 4, genre="debut", sorte="", id=""), secondes(4000, *[LENTE_LIBRE] * 2))
        self.assertEqual([p["sorte"] for p in dit["problemes"]], ["ouverture", "baisse"])

    def test_une_reponse_lente_sans_image_lente(self):
        _, dit = self.faire(secondes(0, VITE, genre="toucher", reponse=640, signale=True))
        self.assertEqual([(p["sorte"], p["titre"], p["perdu"]) for p in dit["problemes"]], [("reponses", "Une réponse en 640\u00a0ms", 440)])

    def test_sans_cause_pas_d_arbre_et_tout_est_dans_le_moment(self):
        s, _ = self.faire(secondes(0, VITE), secondes(1000, VITE, profil=fil(1000, 300, 650, [("dessiner", 200)])))
        self.assertEqual([(m["fil"]["occupe"], sessions.a_un_arbre(m)) for m in s["moments"]], [(300, False), (300, True)])
        with open(sessions._chemin(s["id"], ".arbres.jsonl"), encoding="utf-8") as f:
            [ligne] = f.readlines()
        self.assertLess(len(ligne), 1200, ligne)
        with self.assertRaisesRegex(RuntimeError, "aucune cause connue"):
            sessions.arbre(s, 1)
        entier = next(p for p in sessions.arbre(s)["pistes"] if p["id"] == "fil")
        self.assertEqual(sum(entier["propre"][0]), 2_000_000)  # les deux moments, chacun une fois

    def test_une_session_d_avant_se_lit_toujours(self):
        """Le premier format : ses moments dans la tête, un arbre par ligne même quand il ne nomme que la sonde, ni trame ni occupation."""
        s, _ = self.faire(moment(0, 9000, "glisser", sorte="div", id="", pire=45, retard=4000, fluidite={"nombre": 225, "duree": 9000, "p95": 42, "pire": 45, "longues": 0, "retard": 4000}))
        vieille = {k: v for k, v in s.items() if k not in ("combien", "nomme")} | {"v": 1, "id": "20260105-090000-abcd"}
        for m in vieille["moments"]:
            for cle in ("trame", "pire_fil", "fil"):
                m.pop(cle)
            m["postes"], m["pistes"] = [["La sonde du Lab", "Lab", 0.4, 0.0]], ["Fil principal"]
        sonde = {"noms": [["La sonde du Lab", "Lab", "", 0, ""]], "pistes": [{"id": "fil", "noms": [-1, 0]}]}
        commun.ecrire_json(sessions._chemin(vieille["id"]), vieille)
        with open(sessions._chemin(vieille["id"], ".arbres.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps(sonde) + "\n")
        vue = synthese_session.montree(sessions.trouver(vieille["id"]))
        self.assertEqual((vue["synthese"]["problemes"][0]["nature"], vue["synthese"]["depenses"]["fil"]), (synthese_session.FORME_DESSIN, None))
        self.assertEqual((vue["moments"][0]["arbre"], vue["moments"][0]["dit"]), (False, "Glisser"))
        self.assertEqual(self.commande("session", "voir", vieille["id"])[0], 0)
        self.assertIn(vieille["id"], [x["id"] for x in sessions.liste()])

    def test_une_trame_illisible_ne_perd_pas_le_moment(self):
        for trame in ("x", [1, 2], [1, 2, 3, 4, -5], [1] * 50, [True] * 5):
            s, _ = self.faire(moment(trame=trame))
            self.assertIsNone(s["moments"][0]["trame"], trame)

    def test_une_longue_session_se_lit_vite(self):
        self.demander_session()
        _, jeton = self.prendre()
        arbre = fil(1000, 900, 50, [(f"calcul {k}", 2) for k in range(200)])
        for k in range(12):
            self.assertEqual(self.envoyer(jeton, *(secondes(1000 * (50 * k + n), LENTE_PRISE if n % 7 else VITE, profil=copy.deepcopy(arbre)) for n in range(50)))[0], 200)
        t, s = time.time(), sessions.trouver("dernier")
        vue = synthese_session.montree(s)
        self.assertLess(time.time() - t, 4)
        self.assertEqual((len(s["moments"]), len(vue["synthese"]["problemes"]) <= 5), (600, True))


class Disque(AvecSession):
    def test_ce_qui_s_ecrit_a_chaque_morceau_ne_grandit_pas_avec_la_session(self):
        """Un morceau ajoute ses lignes, et ne réécrit que deux petits fichiers."""
        for k in range(40):  # de vieilles demandes finies : elles ne se réécrivent pas
            missions.demander(missions.cibles.choisir("app")[0], [{"scenario": "repos", "protocole": {"chauffe": 0, "duree": 1, "passages": 1}}], note=str(k))
            missions.arreter()
        self.demander_session()
        _, jeton = self.prendre()
        reecrits, vrai = [], commun.ecrire
        with mock.patch.object(commun, "ecrire", lambda path, texte, mode=0o644: (reecrits.append((os.path.basename(path), len(texte))), vrai(path, texte, mode))[1]):
            for k in range(30):
                reecrits.append(None)
                self.envoyer(jeton, *(secondes(1000 * (5 * k + n), VITE) for n in range(5)))
        derniers = reecrits[len(reecrits) - reecrits[::-1].index(None):]
        self.assertEqual(len(derniers), 2, derniers)
        self.assertLess(sum(n for _, n in derniers), 5000, derniers)
        self.assertEqual(len(sessions.trouver("dernier")["moments"]), 150)

    def test_le_plafond_vaut_pour_tout_et_garde_les_references(self):
        idents = [f"2026010{k}-090000-aaaa" for k in range(1, 7)]
        for k, ident in enumerate(idents):
            ou = (sessions.dossier(), profils.dossier(), releves.dossier() + "/releves")[k % 3]
            with open(f"{ou}/{ident}.json", "w", encoding="utf-8") as f:
                f.write(" " * 1000)
        commun.ecrire_json(releves.dossier() + "/references.json", {"app/repos/x": idents[2]})
        with mock.patch.object(menage, "PLAFOND", 4500):
            self.assertEqual(menage.tenir(idents[0]), [("profils", idents[1]), ("sessions", idents[3])])
        vue = self.ici("etat")[1]["place"]
        self.assertEqual((vue["sessions"], vue["profils"], vue["releves"], vue["effacables"]), (1, 1, 1, 3))
        self.assertRegex(vue["dit"], "^0\u00a0Mo sur 60 au plus$")
        self.assertEqual(self.ici("vider", {"tout": True}, token="autre-admis-0123456789")[0], 403)
        code, dit = self.ici("vider", {"tout": True})
        self.assertEqual((code, dit["effaces"], dit["place"]["effacables"], os.listdir(releves.dossier() + "/releves")), (200, 3, 0, [f"{idents[2]}.json"]))

    def test_vider_laisse_la_session_qui_s_enregistre(self):
        self.demander_session()
        _, jeton = self.prendre()
        self.envoyer(jeton, moment(profil=copy.deepcopy(PROFIL)))
        self.assertEqual(self.ici("vider", {"tout": True})[1]["effaces"], 0)
        self.assertIn("1 sessions", self.commande("place")[1])

    def test_un_numero_ouvre_n_importe_quel_resultat(self):
        self.demander_session()
        _, jeton = self.prendre()
        self.envoyer(jeton, moment(), raison="arret")
        ident = sessions.trouver("dernier")["id"]
        for dit in (ident, ident[:-2], "dernier"):
            code, sorti = self.commande("voir", dit)
            self.assertEqual((code, sorti.startswith("Session : ")), (0, True), sorti)
        self.assertEqual(json.loads(self.commande("voir", ident, "--json")[1])["session"]["id"], ident)
        self.assertEqual(self.commande("voir", "20200101-000000-0000")[0], 1)

    def test_avant_d_enregistrer_ce_qui_pourra_s_expliquer(self):
        iphone, chrome = "Mozilla/5.0 (iPhone; CPU iPhone OS 26_0) Version/26.0 Safari/604.1", "Mozilla/5.0 (X11; Linux) Chrome/140.0 Safari/537.36"
        self.assertIn("la cause aura un nom", sessions.prevoir(iphone, "app"))
        self.demander_session()
        _, jeton = self.prendre()
        self.envoyer(jeton, secondes(0, VITE), raison="arret")
        self.assertIn("ne nomme encore rien", sessions.prevoir(iphone, "app"))
        self.assertEqual(["mémoire" in sessions.prevoir(x, "app") for x in (iphone, chrome, None)], [False, True, False])
        self.assertIn("app", self.ici("etat")[1]["prevoir"])


del AvecSession  # ses tests à lui sont dans test_sessions
