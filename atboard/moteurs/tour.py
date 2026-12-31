"""La session d'un agent autre que Claude : `atboard session-agent <tâche> <compte> [--neuve]`, lancée dans le tmux caché.

Elle attend un message dans sa boîte (boite.py), lance le programme du compte pour ce tour, range ce qu'il dit (ecriture.py), et
recommence. Un message arrivé pendant un tour attend sa fin, avec le modèle choisi quand il est parti ; la file est sur le disque, et
une session coupée la laisse à la suivante. Un arrêt interrompt le programme comme Ctrl+C, puis de plus en plus
fort. Le programme tourne sous le compte de son propriétaire, dans le worktree, et ne reçoit de l'outil que son dossier."""

import argparse
import collections
import contextlib
import os
import select
import signal
import subprocess
import sys
import tempfile
import time
from typing import NamedTuple

from atboard.moteurs import antigravity, boite, codex, declare, ecriture, faits, lecture, vibe
from atboard.socle import commun, comptes, connecteurs, depot, reglages, systeme

PAS = 0.3  # s entre deux regards à la boîte
ARRETS = ((0, signal.SIGINT), (8, signal.SIGTERM), (12, signal.SIGKILL))  # (s après la demande, le signal)
REGLAGES = ("modele", "effort")
LIGNE_MAX = 32 << 20  # une ligne plus longue est abandonnée : le résultat d'une commande folle ne prend pas la mémoire
TRADUCTEURS = {connecteurs.CHATGPT: codex, connecteurs.MISTRAL: vibe, connecteurs.GEMINI: antigravity}  # et ceux des réglages (declare.py)


def regles():
    """Dit à l'ouverture d'une tâche : Claude Code lit les siennes de lui-même, les autres programmes ne lisent pas toutes celles du dépôt."""
    return f"Lis d'abord {commun.enumerer(reglages.REGLES)}, s'il y en a : ce sont les règles du projet. " if reglages.REGLES else ""


class Demande(NamedTuple):
    """Un tour : ce qu'on dit au programme."""

    dossier: str
    texte: str
    modele: str = ""
    effort: str = ""
    fil: str | None = None  # la conversation à reprendre, chez ce programme
    autonomie: str = connecteurs.PRUDENTE
    sortie: str = ""  # un dossier à lui, le temps du tour


class Session:
    def __init__(self, nom, compte, chemin, neuve=False):
        self.nom, self.compte = nom, compte
        self.traducteur = TRADUCTEURS.get(comptes.connecteur(compte)) or declare.Traducteur(comptes.connecteur(compte))
        session, suite = (None, {}) if neuve else ecriture.derniere(compte, chemin)
        self.conversation = ecriture.Conversation(compte, chemin, session, suite)
        # Ce que la session d'avant avait pris sans avoir eu le temps de le faire : d'abord cela.
        self.file, self.proc, self.arret, self.laisses = collections.deque(self.conversation.suite["file"]), None, None, {}
        self.redire_la_file()

    # ── Ce qu'on lui dit ──────────────────────────────────────────────────────────────────────

    def relever(self):
        boite.relever(self.nom, self.prendre)

    def prendre(self, mot):
        """Un mot de la boîte, écrit avant d'en partir : la session coupée la seconde d'après, la suivante le retrouve."""
        conversation, occupee = self.conversation, self.proc is not None or bool(self.file)
        choix = conversation.suite["choix"] or {k: conversation.suite[k] for k in REGLAGES}
        if mot.get("genre") == "message" and mot.get("texte"):
            if occupee:
                conversation.mettre_en_file(mot["texte"])
            message = {"texte": mot["texte"], **choix}
            conversation.retenir(file=[*self.file, message])
            self.file.append(message)
        elif mot.get("genre") == "reglage":  # pour les messages à venir : ni le tour en cours, ni ceux qui attendent déjà
            choix = {**choix, **{k: mot[k] for k in REGLAGES if mot.get(k)}}
            conversation.retenir(choix=choix)
            if not occupee:
                self.appliquer(choix)
        elif mot.get("genre") == "arret" and self.proc and self.arret is None:
            self.arret = [time.monotonic(), *ARRETS]

    def appliquer(self, choix):
        """Le modèle et la réflexion du tour. Un autre modèle demandé, on ne sait plus lequel répond."""
        neuf = {k: choix.get(k) or "" for k in REGLAGES}
        self.conversation.retenir(**neuf, **({"vu": ""} if neuf["modele"] != self.conversation.suite["modele"] else {}))

    def redire_la_file(self):
        if self.file:
            self.conversation.refaire_la_file([m["texte"] for m in self.file])

    def attendre(self):
        """Jusqu'au prochain message. Sans fin : c'est la fermeture de la conversation qui arrête la session."""
        while not self.file:
            self.relever()
            if not self.file:
                time.sleep(PAS)
        return self.file.popleft()

    # ── Un tour ───────────────────────────────────────────────────────────────────────────────

    def tour(self, message):
        conversation, debut, texte = self.conversation, time.monotonic(), message["texte"]
        self.appliquer(message)
        conversation.sortir_de_la_file()
        conversation.demande(texte)
        conversation.retenir(file=list(self.file))  # il est dans la conversation : il n'attend plus
        conversation.etat(True)
        self.arret, dite = None, False
        try:
            with tempfile.TemporaryDirectory(prefix=f"{reglages.PREFIXE}-tour-") as sortie, tempfile.TemporaryFile() as plaintes:
                lues = self.traducteur.Lecture(*{vibe: (sortie,), codex: (self.compte,)}.get(self.traducteur, ()))
                self.lancer(texte, sortie, plaintes)
                for ligne in self.lignes():
                    dite = self.ranger(lues.lire(ligne)) or dite
                code = self.proc.wait()
                plaintes.seek(0)
                plainte = plaintes.read().decode(errors="replace")[-20000:].strip()
                dite = self.ranger(lues.finir(code, plainte)) or dite
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            code, plainte = 1, str(exc)
        except BaseException:  # la session se ferme : ce qui tourne se ferme avec elle
            self.signaler(signal.SIGTERM)
            self.balayer()
            raise
        finally:
            self.proc = None
        if self.arret:
            self.balayer()
            conversation.interrompue()
        elif code and not dite:  # il s'est arrêté sans dire pourquoi : sa dernière plainte
            derniere = next((x.strip() for x in reversed(plainte.splitlines()) if x.strip()), "")
            conversation.erreur(f"{self.agent()} s'est arrêté (code {code})" + (f" : {derniere[:400]}" if derniere else ""))
        conversation.fin(time.monotonic() - debut)
        self.redire_la_file()
        conversation.etat(False)

    def agent(self):
        return connecteurs.CONNECTEURS[comptes.connecteur(self.compte)].agent

    def lancer(self, texte, sortie, plaintes):
        programme = systeme.programme(comptes.connecteur(self.compte))
        if not programme:
            raise OSError(f"{self.agent()} n'est pas installé sur cette machine")
        suite, dossier, autonomie = self.conversation.suite, self.conversation.chemin, reglages.COMPTES[self.compte].autonomie
        if depot.en_lecture(dossier):  # une discussion : quoi que ce compte ait le droit de faire ailleurs, et à chaque tour
            if refus := lecture.refus(self.compte):
                raise OSError(refus)
            # Codex range ses jetons sous le dossier où il est, et lit d'ici tout le dépôt ; les autres lisent là où on les ouvre.
            dossier, autonomie = dossier if self.traducteur is codex else reglages.MAIN, lecture.SEULE
        demande = Demande(dossier, texte, suite["modele"], suite["effort"], suite["fil"], autonomie, sortie)
        # Un groupe à lui : l'arrêt atteint aussi les commandes qu'il a lancées, et pas cette session.
        self.proc = subprocess.Popen(self.traducteur.commande(programme, demande), cwd=demande.dossier, env=systeme.env_agent(self.compte),
                                     stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=plaintes, start_new_session=True)  # fmt: skip

    def ranger(self, dits):
        """Range ces faits ; vrai si l'un d'eux est une erreur que le programme a expliquée."""
        dite = False
        for fait in dits:
            if isinstance(fait, faits.Texte | faits.Outil) and self.traducteur is codex and not (self.conversation.suite["vu"] or self.conversation.suite["modele"]):
                self.conversation.retenir(vu=codex.modele_du_fil(self.compte, self.conversation.suite["fil"]))
            if isinstance(fait, faits.Erreur) and self.arret:  # l'arrêt qu'on vient de demander, redit par le programme
                continue
            dite = dite or isinstance(fait, faits.Erreur)
            self.conversation.ranger(fait)
        return dite

    def lignes(self):
        """Ce que le programme écrit, ligne par ligne, en regardant la boîte entre deux."""
        reste, sortie = b"", self.proc.stdout
        while True:
            if select.select([sortie], [], [], PAS)[0]:
                morceau = os.read(sortie.fileno(), 1 << 20)
                if not morceau:
                    break
                *entieres, reste = (reste + morceau).split(b"\n")
                yield from entieres  # les vides aussi : elles séparent les paragraphes de qui répond en clair
                reste = reste if len(reste) < LIGNE_MAX else b""
            elif self.proc.poll() is not None:  # fini, mais une commande qu'il a laissée derrière lui tient encore sa sortie
                break
            self.relever()
            self.presser()
        if reste:
            yield reste
        sortie.close()

    def presser(self):
        """Un arrêt demandé : le signal dont l'heure est venue."""
        while self.arret and len(self.arret) > 1 and time.monotonic() - self.arret[0] >= self.arret[1][0]:
            self.signaler(self.arret.pop(1)[1])

    def signaler(self, signe):
        if self.proc and self.proc.poll() is None:
            self.laisses.update(systeme.descendance(self.proc.pid))
            with contextlib.suppress(OSError):
                os.killpg(self.proc.pid, signe)

    def balayer(self):
        """Ce que le programme arrêté avait lancé et n'a pas arrêté. Un numéro resservi n'a pas le même départ."""
        for pid, depart in self.laisses.items():
            if depart and systeme.depart(pid) == depart:
                with contextlib.suppress(OSError):
                    os.kill(pid, signal.SIGTERM)
        self.laisses = {}

    def boucle(self):
        self.conversation.etat(False)
        boite.tenir(self.nom, self.compte)
        try:
            while True:
                self.tour(self.attendre())
        finally:
            boite.quitter(self.nom)
            self.conversation.fermer()


def preparer(nom, message="", modele="", effort=""):
    """Ce que la session trouvera dans sa boîte en s'ouvrant ; ce qu'une session d'avant y aurait laissé n'est pas pour elle."""
    boite.relever(nom)
    if modele or effort:
        boite.deposer(nom, genre="reglage", modele=modele, effort=effort)
    if message:
        boite.deposer(nom, genre="message", texte=message)


def cmd_session_agent(argv):
    p = argparse.ArgumentParser(prog=commun.nommer("atboard session-agent"))
    p.add_argument("nom")
    p.add_argument("compte")
    p.add_argument("--neuve", action="store_true")
    a = p.parse_args(argv)
    if a.compte not in comptes.autres() or not reglages.NAME_RE.match(a.nom):
        commun.die(f"« {a.compte} » n'est pas un compte que cette commande fait travailler.")
    for signe in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(signe, lambda numero, _: sys.exit(128 + numero))
    print(f"« {a.nom} » · {comptes.nom(a.compte)} : la conversation se lit et s'écrit dans la page ({reglages.ADRESSE_PAGE}).", flush=True)
    Session(a.nom, a.compte, os.getcwd(), a.neuve).boucle()
    return 0
