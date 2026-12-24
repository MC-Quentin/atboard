"""Les sous-agents d'une conversation : lesquels travaillent, à quoi, et ce qui s'y est dit.

Claude Code range, à côté du journal d'une conversation, une fiche et un journal par sous-agent. La fiche porte `finished` quand il a
rendu son rapport, `stoppedByUser` quand on l'a arrêté (relevé en direct sur Claude Code 2.1.353). Sans l'un ni l'autre, il travaille, sauf si
sa session s'est fermée entre-temps : rien ne le note alors, d'où `depuis`, le départ de la session en cours."""

import contextlib
import json
import os
import re

from atboard.conversations import transcription
from atboard.socle import cache, commun

IDENT = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
GARDES = 40  # au-delà, les plus anciens ne se listent plus
QUEUE = 1 << 20  # de quoi trouver sa dernière action
_DEBUTS = cache.Recents(1000)  # {journal: heure de sa consigne}


def _fiches(journal):
    """[(identifiant, fiche, journal, dernier mouvement)], du plus récent au plus ancien."""
    dossier, out = f"{journal.removesuffix('.jsonl')}/subagents", []
    with contextlib.suppress(OSError):
        for e in os.scandir(dossier):
            if e.name.startswith("agent-") and e.name.endswith(".meta.json"):
                ident = e.name[6:-10]
                fichier = f"{dossier}/agent-{ident}.jsonl"
                with contextlib.suppress(OSError):  # sa fiche peut naître avant son journal
                    out.append((ident, commun.lire_json(e.path), fichier, os.path.getmtime(fichier)))
    return sorted(out, key=lambda x: -x[3])


def _etat(fiche, bouge, depuis):
    if fiche.get("finished"):
        return "fini"
    return "arrete" if fiche.get("stoppedByUser") or depuis is None or bouge < depuis else "travaille"


def en_cours(journal, depuis):
    """Les identifiants de ceux qui travaillent. `depuis` : le départ de la session, None si elle est fermée."""
    return [ident for ident, fiche, _, bouge in _fiches(journal) if _etat(fiche, bouge, depuis) == "travaille"]


def lister(journal, depuis):
    """Ceux qui travaillent, du plus ancien au plus récent, puis les autres, le dernier d'abord."""
    vus = [_montrer(ident, fiche, fichier, _etat(fiche, bouge, depuis)) for ident, fiche, fichier, bouge in _fiches(journal)[:GARDES]]
    return sorted((v for v in vus if v["etat"] == "travaille"), key=lambda v: v["t"]) + [v for v in vus if v["etat"] != "travaille"]


def _montrer(ident, fiche, fichier, etat):
    return {"id": ident, "nom": commun.court(str(fiche.get("description") or "Sous-agent"), 120), "type": str(fiche.get("agentType") or ""), "etat": etat,
            "t": _debut(fichier), "action": _action(fichier) if etat == "travaille" else None}  # fmt: skip


def _debut(fichier):
    """L'heure de sa consigne : avant elle, son journal recopie des messages de la conversation, à leur heure à eux."""
    if fichier not in _DEBUTS:
        with contextlib.suppress(OSError), open(fichier, "rb") as f:
            for ligne in f.readlines(transcription.BLOC):
                with contextlib.suppress(ValueError, AttributeError):
                    if b'"user"' in ligne and (e := json.loads(ligne)).get("type") == "user":
                        _DEBUTS[fichier] = commun.epoch(e.get("timestamp")) or 0
                        break
    return _DEBUTS.get(fichier) or 0


def _action(fichier):
    try:
        faits, _ = transcription.remonter(fichier, os.path.getsize(fichier), lambda x: any(f[0] == "outil" for f in x), QUEUE, True)
    except OSError:
        return None
    return next((f[3] for f in reversed(faits) if f[0] == "outil"), None)


def trouver(journal, ident, depuis):
    """Ce sous-agent de CETTE conversation, et son journal ; None s'il n'en est pas."""
    if not IDENT.match(ident or ""):
        return None
    return next(({**_montrer(i, fiche, fichier, _etat(fiche, bouge, depuis)), "journal": fichier} for i, fiche, fichier, bouge in _fiches(journal) if i == ident), None)
