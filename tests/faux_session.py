"""Un journal et un tmux inventés : aucune session n'est ouverte, aucune touche n'est envoyée."""

import datetime as dt
import json
import os
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from atboard.conversations import etat, presentation
from atboard.socle import reglages

CHEMIN = reglages.WT_PREFIXES[0] + "ma-tache"
TRAIT = "─" * 200
HUMAIN = {"kind": "human"}


class Faux(unittest.TestCase):
    """Un journal écrit entrée par entrée, `il_y_a` secondes avant maintenant."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp, self.lignes, self.n = tmp.name, [], 0
        profils = {c: f"{tmp.name}/{c}" for c in reglages.PROFILS}  # ceux des réglages des tests : principal, second
        for module, cible, valeur in ((reglages, "PROFILS", profils), (reglages, "SOCK", f"{tmp.name}/t.sock"), (etat, "_RESUMES", {}), (presentation, "_PREMIERS", {})):
            patch = mock.patch.object(module, cible, valeur)
            patch.start()
            self.addCleanup(patch.stop)

    def entree(self, genre, il_y_a=60, **champs):
        self.n += 1
        quand = dt.datetime.fromtimestamp(time.time() - il_y_a, dt.timezone.utc).isoformat().replace("+00:00", "Z")
        self.lignes.append(json.dumps({"type": genre, "uuid": f"u{self.n}", "timestamp": quand, "isSidechain": False, **champs}))

    def moi(self, texte, il_y_a=60, **champs):
        self.entree("user", il_y_a, **{"message": {"role": "user", "content": texte}, "origin": HUMAIN, **champs})

    def agent(self, *blocs, il_y_a=60, fin="end_turn", mid=None, h1=100, m5=0, lu=1000, **champs):
        mid = mid or f"m{self.n}"
        usage = {"cache_read_input_tokens": lu, "cache_creation_input_tokens": h1 + m5,
                 "cache_creation": {"ephemeral_1h_input_tokens": h1, "ephemeral_5m_input_tokens": m5}}  # fmt: skip
        for b in blocs:
            bloc = {"type": "text", "text": b} if isinstance(b, str) else b
            self.entree("assistant", il_y_a, message={"id": mid, "stop_reason": fin, "usage": usage, "content": [bloc]}, **champs)

    def outil(self, nom="Bash", ident="t1", il_y_a=60, **entree):
        self.agent({"type": "tool_use", "id": ident, "name": nom, "input": entree}, il_y_a=il_y_a, fin="tool_use")

    def rendu(self, ident="t1", il_y_a=60, contenu="SECRET", rate=False, **champs):
        self.entree("user", il_y_a, message={"content": [{"type": "tool_result", "tool_use_id": ident, "content": contenu, "is_error": rate}]}, **champs)

    def ecrit(self, compte=None, nom="s", age=60, chemin=CHEMIN):
        dossier = f"{reglages.PROFILS[compte or reglages.COMPTE_DEFAUT]}/projects/{chemin.replace('/', '-')}"
        os.makedirs(dossier, exist_ok=True)
        fichier = f"{dossier}/{nom}.jsonl"
        with open(fichier, "w", encoding="utf-8") as f:
            f.write("\n".join(self.lignes) + "\n")
        os.utime(fichier, (time.time() - age,) * 2)
        return fichier

    def resume(self, vivante=True):
        self.ecrit()
        etat._RESUMES.clear()
        return etat.resume(CHEMIN, vivante)

    def textes(self, **kw):
        self.ecrit()
        return [(m["qui"], m["texte"], m["actions"]) for m in etat.lire(CHEMIN, True, **kw)["messages"]]


def ecran(*zone, cadre=True, dessus="", dessous=("  ⏵⏵ auto mode on", "  ⏺ main")):
    return "\n".join(["⏺ Réponse", "", *([dessus, ""] if dessus else []), *([TRAIT] if cadre else []), *zone, *([TRAIT] if cadre else []), *dessous])


# Claude Code 2.1.353, au-dessus de la saisie d'une session au repos : il a pris « /model ».
CONSEIL = """  Teach auto mode about your environment?
  Claude Code reads this project, your recent Claude sessions, and optionally your shell history and other repositories.
  Claude analyzes this data and customizes auto mode to make better decisions.

  ❯ 1. Yes
    2. Not now
    3. Don't show again

  enter to confirm · esc to cancel"""
AUTORISATION = """  Bash command

    rm -rf build
    Retirer le dossier construit

  Do you want to proceed?
  ❯ 1. Yes
    2. Yes, and don't ask again for rm commands
    3. No

  Esc to cancel · Tab to amend"""
INCONNU = """  Try the new renderer?

  ❯ 1. Yes
    2. No

  enter to confirm · esc to cancel"""


class Ouvert:
    """Un dialogue ouvert : il prend chaque touche. `choisis` : ce qu'Entrée y aurait validé."""

    def __init__(self, texte):
        self.texte, self.ici, self.ouvert, self.choisis = texte, 0, True, []

    def rendu(self):
        lignes = [l.replace("❯", " ", 1) for l in self.texte.split("\n")]
        options = [k for k, l in enumerate(lignes) if l.strip()[:2] in ("1.", "2.", "3.")]
        k = options[self.ici]
        n = len(lignes[k]) - len(lignes[k].lstrip())
        lignes[k] = lignes[k][: n - 2] + "❯" + lignes[k][n - 1 :]
        return "\n".join(lignes)

    def touche(self, nom):
        if nom == "Down":
            self.ici += 1
        elif nom == "Escape":
            self.ouvert = False
        elif nom == "Enter":
            self.choisis.append(self.ici)
            self.ouvert = False


class FauxTmux:
    """Une saisie de Claude Code en mémoire ; `touches` : tout ce qui lui est envoyé."""

    def __init__(self, zone="", dialogue=False, dialogue_apres=False, bouche=False, existe=True, ouverts=(), apres_collage=(), dessus=""):
        self.ouverts, self.apres_collage, self.dessus, self.choisis = list(ouverts), list(apres_collage), dessus, []
        self.zone, self.dialogue, self.dialogue_apres, self.bouche, self.existe = zone, dialogue, dialogue_apres, bouche, existe
        self.tampon, self.recus, self.touches = "", [], []

    def __call__(self, *args, entree=None):
        sortie, code = "", 0 if self.existe else 1
        devant = next((x for x in self.ouverts if x.ouvert), None)
        if args[0] == "capture-pane" and (devant or self.dessus):
            sortie = ecran(*f"❯ {self.zone}".split("\n"), dessus=devant.rendu() if devant else self.dessus)
        elif devant and args[0] in ("paste-buffer", "send-keys"):
            self.touches.append(args[-1] if args[0] == "send-keys" else "collage")
            devant.touche(args[-1])
            self.choisis += devant.choisis
        elif args[0] == "capture-pane":
            dialogue = self.dialogue or (self.dialogue_apres and self.zone)
            sortie = ecran(" ❯ 1. Yes", cadre=False) if dialogue else ecran(*f"❯ {self.zone}".split("\n"))
        elif args[0] == "load-buffer":
            self.tampon = entree
        elif args[0] == "paste-buffer":
            self.touches.append("collage")
            self.zone += self.tampon
            self.ouverts += self.apres_collage
        elif args[0] == "send-keys":
            self.touches.append(args[-1])
            if args[-1] == "Enter" and not self.bouche:
                self.recus.append(self.zone)
                self.zone = ""
        elif args[0] == "kill-session":
            self.existe = False
        return subprocess.CompletedProcess(args, code, sortie, "")
