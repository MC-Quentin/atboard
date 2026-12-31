"""Le premier message qu'a reçu l'agent en place, mot pour mot : la demande du propriétaire, et tout ce que l'outil a mis autour (ses règles,
les notes épinglées, la fiche, les échanges d'avant). La conversation le montre sans ces ajouts (transcription.humain) ; ici, rien n'est retiré."""

import json

from atboard.conversations import transcription
from atboard.socle import commun

LU = 8 << 20  # octets : le premier message est au début ; au-delà, il n'y est plus


def premier(chemin):
    """{compte, t, texte} de la conversation en cours de ce worktree ; None : pas encore commencée, ou son journal n'est plus là."""
    trouve = transcription.journal(chemin)
    if not trouve:
        return None
    try:
        with open(trouve[1], "rb") as f:
            lignes = f.readlines(LU)
    except OSError:
        return None
    for ligne in lignes:
        try:
            e = json.loads(ligne)
            if e.get("type") != "user" or e.get("isSidechain") or e.get("isMeta") or e.get("isCompactSummary"):
                continue
            texte = transcription.textes(e["message"].get("content")).strip()
        except (ValueError, KeyError, AttributeError, TypeError):
            continue
        if texte and transcription.humain(texte):  # ni un réglage tapé, ni le résultat d'un outil
            return {"compte": trouve[0], "t": commun.epoch(e.get("timestamp")), "texte": texte}
    return None
