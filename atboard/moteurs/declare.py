"""Un connecteur déclaré dans les réglages (`[connecteurs.<nom>]`) : un programme d'agent que l'outil ne connaît pas d'avance.

Un message, un lancement, comme pour Codex, Vibe et Antigravity, avec les arguments que le propriétaire a écrits : `commencer` pour le
premier, `reprendre` pour les suivants. Ce que le programme écrit est sa réponse, telle quelle : ni ses actions ni ses jetons ne se
devinent. Un module du projet peut les lire (`modules.lecture`, docs/modules.md) : il reçoit chaque ligne, et dit ce qu'elle porte.
Ce que l'agent a le droit de faire se dit dans ces arguments ; l'outil n'y ajoute rien."""

import os
import re
import time

from atboard.moteurs import faits
from atboard.socle import commun, connecteurs, modules

ECRAN = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")  # les couleurs et les titres d'un terminal
SUITE = "suite"  # le fil d'un programme qui ne nomme pas ses conversations : il reprend la dernière de ce dossier
ATTENTE = 3  # s ; une réponse qui dure se montre par paragraphes, une réponse rapide reste d'un seul tenant


def propre(ligne):
    texte = ligne.decode(errors="replace") if isinstance(ligne, bytes) else ligne
    return ECRAN.sub("", texte).rstrip("\r\n").rpartition("\r")[2].rstrip()  # d'une ligne réécrite sur place, ce qui en reste


class Traducteur:
    """Ce que tour.py demande à tout traducteur (`commande`, `Lecture`), pour ce connecteur-là."""

    def __init__(self, voulu):
        self.lignes, self.lecteur = connecteurs.CONNECTEURS[voulu].lignes, modules.lecteur(voulu)

    def commande(self, programme, demande):
        ligne = self.lignes.reprendre if demande.fil and self.lignes.reprendre else self.lignes.commencer
        return [programme, *connecteurs.arguments(ligne, message=demande.texte, modele=demande.modele, effort=demande.effort, fil=demande.fil,
                                                  tache=os.path.basename(demande.dossier), dossier=demande.dossier)]  # fmt: skip

    def Lecture(self, sortie=None):  # noqa: N802  le nom que porte la classe des autres traducteurs
        return Lecture(self.lignes.fil, self.lecteur)


class Lecture:
    def __init__(self, motif=None, lecteur=None):
        self.motif, self.fil, self.bloc, self.depuis, self.code = motif, "", [], time.monotonic(), False
        self.lecteur, self.action, self.rang = lecteur, None, 0  # la fonction du module ; l'action en cours, la combientième

    def lire(self, ligne):
        texte = propre(ligne)
        yield from self._fil(texte)
        dits = self._lus(texte) if texte and self.lecteur else None
        if dits is not None:
            yield from self._dire() if dits else ()  # ce qu'il disait avant reste avant
            yield from (fait for dit in dits for fait in self._traduire(dit))
            return
        if texte.lstrip().startswith("```"):
            self.code = not self.code
        self.bloc.append(texte)
        if not texte and not self.code and time.monotonic() - self.depuis > ATTENTE:
            yield from self._dire()

    def _lus(self, texte):
        """Ce que le module dit de cette ligne : une liste, vide si elle ne se montre pas ; None : c'est du texte ordinaire."""
        try:
            dits = self.lecteur(texte)
        except Exception as exc:  # noqa: BLE001  le module d'un projet n'arrête pas un tour : sa ligne se lit comme sans lui
            commun.dire(f"module (lecture) : {type(exc).__name__} : {exc}")
            return None
        return dits if isinstance(dits, list) else None

    def _traduire(self, dit):
        dit = dit if isinstance(dit, dict) else {}
        if confie := faits.sous_agent(dit.get("sous_agent")):
            yield confie
            if confie.etat != faits.TRAVAILLE:
                yield faits.Rendu(confie.ident, "", confie.etat == faits.RATE)
        if vues := faits.etapes(dit.get("etapes")):
            yield vues
        if isinstance(dit.get("action"), str):  # une seule à la fois : la suivante, ou « », finit celle d'avant
            yield from self._finir_action()
            if dit["action"].strip():
                self.rang += 1
                self.action = f"action-{time.time_ns()}-{self.rang}"
                yield faits.Outil(self.action, "Action", {"description": dit["action"].strip()})
        if isinstance(dit.get("texte"), str) and dit["texte"].strip():
            yield from self._dire()
            yield faits.Texte(dit["texte"].strip())

    def _finir_action(self):
        ident, self.action = self.action, None
        return [faits.Rendu(ident, "", False)] if ident else []

    def _fil(self, texte):
        trouve = self.motif.search(texte) if self.motif else None
        if trouve and trouve[1] and trouve[1] != self.fil:
            self.fil = trouve[1]
            yield faits.Fil(self.fil)

    def _dire(self):
        texte, self.bloc, self.depuis = "\n".join(self.bloc).strip("\n"), [], time.monotonic()
        if texte.strip():
            yield faits.Texte(texte)

    def finir(self, code, erreur):
        """Ce qu'il n'avait pas fini de dire, et de quoi reprendre : l'identifiant s'écrit parfois sur la sortie d'erreur."""
        out = [*self._dire(), *self._finir_action(), *(fait for ligne in erreur.splitlines() for fait in self._fil(propre(ligne)))]
        return out if self.motif or code else [*out, faits.Fil(SUITE)]
