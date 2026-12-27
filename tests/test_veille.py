"""Fermer une session pour de bon, et mettre en veille celles qui n'attendent plus que leur propriétaire.

    python3 -m unittest tests.test_veille

Un vrai tmux, sur une socket à lui, quand la machine en a un ; aucun Claude Code."""

import contextlib
import io
import os
import shutil
import signal
import subprocess
import sys
import time
import unittest
from unittest import mock

from atboard import conversations
from atboard.conversations import fermeture, restes, session
from atboard.pr import suivi
from atboard.socle import commun, depot, reglages, systeme
from atboard.taches import registre, veille
from tests.faux_session import CHEMIN, Faux, FauxTmux

DORT = [sys.executable, "-c", "import time; time.sleep(60)"]
SOURD = [sys.executable, "-c", "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('pret', flush=True); time.sleep(60)"]


def vit(pid):
    return commun.lire(f"/proc/{pid}/stat").rpartition(")")[2].strip()[:1] not in ("", "Z")


class Restes(Faux):
    """Des programmes qui portent la marque d'une session, sans tmux."""

    def setUp(self):
        super().setUp()
        self.nes = []
        self.addCleanup(lambda: [(p.kill(), p.wait(), p.stdout and p.stdout.close()) for p in self.nes])
        patch = mock.patch.object(restes, "ARRETS", ((0.3, signal.SIGTERM), (0.5, signal.SIGKILL), (2, None)))
        patch.start()
        self.addCleanup(patch.stop)

    def ne(self, serveur="7", pane="%3", cwd="/", commande=DORT, socket=None):
        p = subprocess.Popen(commande, cwd=cwd, env={"TMUX": f"{socket or reglages.SOCK},{serveur},0", "TMUX_PANE": pane},
                             stdout=subprocess.PIPE if commande is SOURD else subprocess.DEVNULL)  # fmt: skip
        self.nes.append(p)
        if commande is SOURD:
            p.stdout.readline()
        return p

    def arretes(self):
        return [p.poll() is not None for p in self.nes]

    def test_ce_qui_survit_a_la_session_s_arrete_et_rien_d_autre(self):
        self.ne()
        self.ne(commande=SOURD)
        for autre in ({"pane": "%4"}, {"pane": "%33"}, {"serveur": "77"}, {"socket": f"{reglages.SOCK}.autre"}):
            self.ne(**autre)

        def tmux(*args, entree=None):
            return subprocess.CompletedProcess(args, 0, "7 %3 999999999\n" if args[0] == "display-message" else "", "")

        with mock.patch.object(session, "tmux", side_effect=tmux) as faux:
            self.assertEqual({p for p, _ in restes.laisses("t")}, {self.nes[0].pid, self.nes[1].pid})
            restes.fermer("t")
        faux.assert_any_call("kill-session", "-t", "=t")
        self.assertEqual(self.arretes(), [True, True, False, False, False, False])  # le sourd aussi, d'un signal plus fort

    def test_un_worktree_qui_se_retire(self):
        wt = f"{self.tmp}/wt"
        os.makedirs(f"{wt}/app")
        os.makedirs(f"{wt}-autre")
        for cwd in (wt, f"{wt}/app", f"{wt}-autre", "/"):
            self.ne(cwd=cwd)
        restes.balayer(os.path.realpath(wt))
        self.assertEqual(self.arretes(), [True, True, False, False])

    def test_jamais_celui_qui_le_demande(self):
        """`atboard clore` lancé par l'agent, dans la session qu'il ferme."""
        code = ("import sys; from atboard.conversations import restes; from atboard.socle import reglages; reglages.SOCK = sys.argv[1]\n"
                "print(restes._nes(reglages.SOCK + ',7', '%3'))")  # fmt: skip
        fait = subprocess.run(["sh", "-c", '"$@"; true', "sh", sys.executable, "-c", code, reglages.SOCK], capture_output=True, text=True,
                              env={**os.environ, "TMUX": f"{reglages.SOCK},7,0", "TMUX_PANE": "%3"}, cwd=reglages.OUTIL)  # fmt: skip
        self.assertEqual(fait.stdout, "[]\n", fait.stderr)

    def test_les_fichiers_des_taches_parties(self):
        ici, wt = os.path.dirname(reglages.SOCK), f"{self.tmp}/wt"
        os.makedirs(f"{wt}/ici")
        for nom, age in (("ici.saisie", 9000), ("partie.saisie", 9000), ("partie.lancement", 9000), ("partie.place", 9000), ("neuve.saisie", 10), ("t.sock", 9000)):
            with open(f"{ici}/{nom}", "w", encoding="utf-8"):
                os.utime(f"{ici}/{nom}", (time.time() - age,) * 2)
        with mock.patch.object(session, "tmux", return_value=subprocess.CompletedProcess([], 0, "0 vit\n1 morte\n", "")) as faux:
            restes.menage([f"{self.tmp}/absent"])  # aucun worktree visible : on n'en sait rien
            faux.assert_not_called()
            restes.menage([wt])
        self.assertEqual(sorted(f for f in os.listdir(ici) if "." in f), ["ici.saisie", "neuve.saisie", "t.sock"])
        self.assertEqual([a.args for a in faux.call_args_list if a.args[0] == "kill-session"], [("kill-session", "-t", "=morte")])


@unittest.skipUnless(shutil.which("tmux"), "tmux n'est pas sur cette machine")
class VraiTmux(Faux):
    def setUp(self):
        super().setUp()
        self.addCleanup(lambda: session.tmux("kill-server"))

    def test_fermer_rend_tout(self):
        """Ce que relève un vrai tmux : le serveur détaché par une session part avec elle ; sa voisine n'en sait rien."""
        for nom in ("t", "voisine"):
            # Le shell qui l'a lancé se termine : il n'a plus de parent dans la session, comme ce qu'un agent détache.
            detache = f"(setsid nohup {sys.executable} -c 'import time; time.sleep(60)' >/dev/null 2>&1 & echo $! > {self.tmp}/{nom}.pid); exec sleep 60"
            self.assertEqual(session.tmux("new-session", "-d", "-s", nom, "sh", "-c", detache).returncode, 0)
        lire = lambda nom: int(commun.lire(f"{self.tmp}/{nom}.pid").strip() or 0)  # noqa: E731
        session.attendre(lambda: lire("t") and lire("voisine"), 5)
        pids = {nom: lire(nom) for nom in ("t", "voisine")}
        session.attendre(lambda: restes.laisses("t"), 5)
        self.assertEqual([p for p, _ in restes.laisses("t")], [pids["t"]])
        with mock.patch.object(restes, "ARRETS", ((0.5, signal.SIGTERM), (2, signal.SIGKILL), (2, None))):
            restes.fermer("t")
        self.assertEqual((session.joignable("t"), session.joignable("voisine")), (False, True))
        self.assertEqual((vit(pids["t"]), vit(pids["voisine"])), (False, True))
        os.kill(pids["voisine"], signal.SIGKILL)


class Endormir(Faux):
    """La session d'une tâche qui attend : fermée si rien ne s'y perd."""

    def setUp(self):
        super().setUp()
        self.agent("Fini.", il_y_a=50_000)
        self.ecrit(age=50_000)

    def essai(self, tmux=None, avant=40_000, **autour):
        self.faux = tmux or FauxTmux()
        with mock.patch.object(session, "tmux", self.faux), mock.patch.object(systeme, "session_ouverte", return_value=autour.get("fiche", {})), \
                mock.patch.object(restes, "laisses", return_value=autour.get("laisses", [])), mock.patch.object(time, "sleep"), \
                mock.patch.object(session, "attendre", lambda essai, delai, pas=0.1: essai()):  # fmt: skip
            return fermeture.endormir("ma-tache", time.time() - avant)

    def test_muette_depuis_des_heures(self):
        self.assertTrue(self.essai())
        self.assertFalse(self.faux.existe)
        self.assertFalse(self.essai(FauxTmux(existe=False)))

    def test_ce_qui_la_garde_ouverte(self):
        self.assertFalse(self.essai(avant=60_000))  # pas encore assez longtemps
        self.assertFalse(self.essai(fiche={"statusUpdatedAt": (time.time() - 60) * 1000}))  # Claude Code vient d'y bouger
        self.assertFalse(self.essai(FauxTmux(zone="à finir")))  # un brouillon dans sa saisie
        self.assertFalse(self.essai(FauxTmux(dialogue=True)))
        self.assertFalse(self.essai(laisses=[(1, "2")]))  # un serveur qu'elle a laissé tourner
        self.assertTrue(self.faux.existe)
        self.outil()  # au travail
        self.ecrit(age=50_000)
        self.assertFalse(self.essai())


class Commande(Faux):
    def jouer(self, *argv, heures=12, ouverte=60_000, dernier=50_000, vivante=True, etat="attend"):
        fermees = []
        with mock.patch.object(reglages, "VEILLE", heures), mock.patch.object(suivi, "sessions_tmux", lambda: {"ma-tache": time.time() - ouverte, "sans-worktree": 1}), \
                mock.patch.object(depot, "worktrees", return_value=[{"nom": "ma-tache", "chemin": CHEMIN, "branche": "tache/ma-tache"}]), \
                mock.patch.object(systeme, "session_alive", return_value=vivante), mock.patch.object(reglages, "REGISTRE", f"{self.tmp}/registre"), \
                mock.patch.object(conversations, "resume", return_value={"etat": etat, "dernier": time.time() - dernier}), \
                mock.patch.object(conversations, "endormir", lambda nom, avant: fermees.append(nom) or True), contextlib.redirect_stdout(io.StringIO()) as sortie:  # fmt: skip
            self.assertEqual(veille.cmd_veille(list(argv)), 0)
            self.fiche = registre.reg_read("ma-tache")
        return fermees, sortie.getvalue()

    def test_celles_qui_attendent_depuis_assez_longtemps(self):
        fermees, dit = self.jouer("--oui")
        self.assertEqual((fermees, dit), (["ma-tache"], "En veille : ma-tache ; un message la rouvre.\n"))
        self.assertTrue(self.fiche["veille"])
        self.assertEqual(self.jouer(), ([], "À mettre en veille (à blanc ; --oui pour le faire) : ma-tache\n"))
        self.assertEqual(self.jouer(dernier=60), ([], "Aucune session muette depuis 12 h.\n"))
        for quoi in ({"heures": 0}, {"heures": 24}, {"ouverte": 60}, {"dernier": 60}, {"vivante": False}, {"etat": "travaille"}):
            self.assertEqual(self.jouer("--oui", **quoi)[0], [], quoi)


if __name__ == "__main__":
    unittest.main()
