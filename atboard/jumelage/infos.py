"""Ce qu'une machine dit d'elle, refait clé par clé : des textes courts sans rien de caché, des nombres dans leurs bornes, des mots pris dans une
liste. Elle n'est pas de confiance : elle ne peut mentir que sur elle-même, et ce qu'elle écrit ne fait que se montrer."""

import unicodedata

SYSTEMES = ("macos", "windows", "linux")
NAVIGATEURS = ("Chrome", "Chromium", "Edge", "Firefox", "Safari", "Brave")
TEXTE = 80
EN_COURS_AU_PLUS = 5


def texte(dit):
    """Une ligne, sans caractère de contrôle ni d'écriture inversée ; « » si ce n'en est pas une."""
    if not isinstance(dit, str):
        return ""
    net = "".join(" " if c.isspace() else c for c in dit[:1000] if c.isspace() or unicodedata.category(c)[0] != "C")
    return " ".join(net.split())[:TEXTE]


def _entier(dit, haut):
    return dit if type(dit) is int and 0 < dit <= haut else None


def _liste(dit):
    return dit if isinstance(dit, list) else []


def refaire(dit):
    dit = dit if isinstance(dit, dict) else {}
    famille = dit.get("famille")
    return {"nom": texte(dit.get("nom")) or "Machine sans nom", "famille": famille if famille in SYSTEMES else "autre",
            **{cle: texte(dit.get(cle)) for cle in ("systeme", "processeur", "carte")},
            "coeurs": _entier(dit.get("coeurs"), 4096), "memoire": _entier(dit.get("memoire"), 1 << 50),
            "navigateurs": [n for n in NAVIGATEURS if n in _liste(dit.get("navigateurs"))]}  # fmt: skip


def en_cours(dit):
    return [t for x in _liste(dit)[:EN_COURS_AU_PLUS] if (t := texte(x))]
