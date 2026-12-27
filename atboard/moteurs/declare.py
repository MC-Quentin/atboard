"""Un connecteur déclaré dans les réglages (`[connecteurs.<nom>]`) : un programme d'agent que l'outil ne connaît pas d'avance.

Un message, un lancement, comme pour Codex, Vibe et Antigravity, avec les arguments que le propriétaire a écrits : `commencer` pour le
premier, `reprendre` pour les suivants. Ce que le programme écrit est sa réponse, telle quelle : ni ses actions ni ses jetons ne se
devinent. Ce qu'il a le droit de faire se dit dans ces arguments ; l'outil n'y ajoute rien."""

import os
import re
import time

from atboard.moteurs import faits
from atboard.socle import connecteurs

ECRAN = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")  # les couleurs et les titres d'un terminal
SUITE = "suite"  # le fil d'un programme qui ne nomme pas ses conversations : il reprend la dernière de ce dossier
ATTENTE = 3  # s ; une réponse qui dure se montre par paragraphes, une réponse rapide reste d'un seul tenant


def propre(ligne):
    texte = ligne.decode(errors="replace") if isinstance(ligne, bytes) else ligne
    return ECRAN.sub("", texte).rstrip("\r\n").rpartition("\r")[2].rstrip()  # d'une ligne réécrite sur place, ce qui en reste


class Traducteur:
    """Ce que tour.py demande à tout traducteur (`commande`, `Lecture`), pour ce connecteur-là."""

    def __init__(self, voulu):
        self.lignes = connecteurs.CONNECTEURS[voulu].lignes

    def commande(self, programme, demande):
        ligne = self.lignes.reprendre if demande.fil and self.lignes.reprendre else self.lignes.commencer
        return [programme, *connecteurs.arguments(ligne, message=demande.texte, modele=demande.modele, effort=demande.effort, fil=demande.fil,
                                                  tache=os.path.basename(demande.dossier), dossier=demande.dossier)]  # fmt: skip

    def Lecture(self, sortie=None):  # noqa: N802  le nom que porte la classe des autres traducteurs
        return Lecture(self.lignes.fil)


class Lecture:
    def __init__(self, motif=None):
        self.motif, self.fil, self.bloc, self.depuis, self.code = motif, "", [], time.monotonic(), False

    def lire(self, ligne):
        texte = propre(ligne)
        yield from self._fil(texte)
        if texte.lstrip().startswith("```"):
            self.code = not self.code
        self.bloc.append(texte)
        if not texte and not self.code and time.monotonic() - self.depuis > ATTENTE:
            yield from self._dire()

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
        out = [*self._dire(), *(fait for ligne in erreur.splitlines() for fait in self._fil(propre(ligne)))]
        return out if self.motif or code else [*out, faits.Fil(SUITE)]
