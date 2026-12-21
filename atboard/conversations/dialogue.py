"""Un dialogue de Claude Code ouvert à l'écran : lequel, et s'il n'est qu'un conseil qu'on peut refermer.

Il prend toutes les touches, même quand la zone de saisie reste dessinée dessous (vu : « /model » avalé par un conseil, et
une touche Entrée y aurait choisi « Yes »). On le reconnaît à son pied (« enter to confirm · esc to cancel ») et à sa liste."""

import collections
import re

from atboard.socle import commun

# Les conseils qu'on referme par Échap : titre exact et choix exacts, rien d'approchant. Jamais une demande d'autorisation ni
# une question de l'agent ; et jamais un de leurs choix : « Yes » ou « Don't show again » n'appartiennent qu'au propriétaire.
CONSEILS = {"Teach auto mode about your environment?": ("Yes", "Not now", "Don't show again")}

PIED = re.compile(r"\besc\b[^·]*?\bto (?:cancel|close|dismiss|exit|go back|skip)\b", re.I)
VALIDER = re.compile(r"\benter\b[^·]*?\bto \w+", re.I)
OPTION = re.compile(r"^[\s│]*(❯?)\s*(\d+)\.\s+(.*?)[\s│]*$")
SEPARATION = re.compile(r"^\s*[─▔━╭╰═╌]{3}|^\s*⏺")  # au-dessus commence autre chose : la conversation, un cadre

Dialogue = collections.namedtuple("Dialogue", "titre options ici")  # `ici` : le rang du curseur, None s'il n'y a pas de liste


def lire(lignes, marge):
    """Le dialogue dont le pied est dans les `marge` dernières lignes écrites, ou None."""
    ecrites = [k for k, ligne in enumerate(lignes) if ligne.strip()]
    pied = next((k for k in reversed(ecrites[-marge:]) if PIED.search(lignes[k])), None)
    if pied is None:
        return None
    debut = next((k for k in range(pied - 1, max(-1, pied - 40), -1) if SEPARATION.match(lignes[k])), max(-1, pied - 40)) + 1
    liste = [(k, m) for k in range(debut, pied) if (m := OPTION.match(lignes[k]))]
    premiere = max((n for n, (_, m) in enumerate(liste) if m[2] == "1"), default=0)
    liste = liste[premiere:]
    ici = next((n for n, (_, m) in enumerate(liste) if m[1]), None)
    if ici is None and not VALIDER.search(lignes[pied]):  # « esc to … » seul : un travail en cours, pas un dialogue
        return None
    dessus = [t for ligne in lignes[debut : liste[0][0] if liste else pied] if (t := ligne.strip(" │\t"))]
    titre = next((t for t in reversed(dessus) if t.endswith("?")), dessus[0] if dessus else "")
    return Dialogue(titre, tuple(m[3].replace("’", "'") for _, m in liste), ici)


def est_conseil(ouvert):
    return CONSEILS.get(ouvert.titre) == ouvert.options


def dire(ouvert):
    """Lequel est ouvert, et où y répondre."""
    nom = f"« {commun.court(ouvert.titre, 90)} »" if ouvert.titre else "une question de Claude Code"
    return f"{nom} est ouvert dans la session de l'agent : réponds-y sur sa fiche ou dans l'app Claude"
