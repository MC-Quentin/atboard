"""Un dialogue de Claude Code ouvert à l'écran : lequel, et s'il n'est qu'un conseil qu'on peut refermer.

Il prend toutes les touches, même quand la zone de saisie reste dessinée dessous (vu : « /model » avalé par un conseil, et
une touche Entrée y aurait choisi « Yes »). On le reconnaît à son pied (« enter to confirm · esc to cancel ») et à sa liste.

Un panneau ouvert À CÔTÉ de la conversation (un plan à commenter, `/btw`) n'en est pas un, même si son pied y ressemble : la saisie
reste libre. Essayé sur une vraie session (Claude Code 2.1.358) : tant que le curseur est dans la saisie, Entrée y envoie ce qui est
écrit et Échap coupe le tour, sans fermer le panneau. S'il a pris le clavier, la frappe y part en commentaire, et l'écran ne dit même
plus que l'agent travaille : Échap ne fait alors que rendre la saisie."""

import collections
import re
import unicodedata

from atboard.socle import commun

# Les conseils qu'on referme par Échap : titre exact et choix exacts, rien d'approchant. Jamais une demande d'autorisation ni
# une question de l'agent ; et jamais un de leurs choix : « Yes » ou « Don't show again » n'appartiennent qu'au propriétaire.
CONSEILS = {"Teach auto mode about your environment?": ("Yes", "Not now", "Don't show again")}

PIED = re.compile(r"\besc\b[^·]*?\bto (?:cancel|close|dismiss|exit|go back|skip)\b", re.I)
VALIDER = re.compile(r"\benter\b[^·]*?\bto \w+", re.I)
OPTION = re.compile(r"^[\s│]*(❯?)\s*(\d+)\.\s+(.*?)[\s│]*$")
SEPARATION = re.compile(r"^\s*[─▔━╭╰═╌]{3}|^\s*⏺")  # au-dessus commence autre chose : la conversation, un cadre

Dialogue = collections.namedtuple("Dialogue", "titre options ici")  # `ici` : le rang du curseur, None s'il n'y a pas de liste
# Le panneau qui a pris le clavier. `rend` : Échap le rend sans rien effacer ; sinon un commentaire y est commencé, ou on n'en sait rien.
Panneau = collections.namedtuple("Panneau", "rend titre options ici", defaults=("", (), None))
RENDRE = re.compile(r"\besc to go back\b", re.I)
A_COTE = 20  # colonnes : en deçà, un « │ » est le bord d'un cadre ou d'une citation, pas celui d'un panneau
ECART = 8  # colonnes : la largeur d'un emoji se compte parfois autrement ici et dans le terminal


def _bords(ligne):
    """[(colonne à l'écran, rang dans la ligne)] de ses « │ » ; un emoji, un idéogramme prennent deux colonnes."""
    out, colonne = [], 0
    for rang, c in enumerate(ligne):
        if c == "│" and colonne >= A_COTE:
            out.append((colonne, rang))
        colonne += 2 if unicodedata.east_asian_width(c) in "WF" else 0 if unicodedata.combining(c) or c in "\u200d\ufe0f" else 1
    return out


def bord(lignes):
    """Où couper chaque ligne de l'écran pour laisser de côté le panneau : un même « │ », sans un trou depuis la toute première
    ligne. [] s'il n'y en a pas ; les lignes d'en dessous, qui prennent toute la largeur, n'y sont pas."""
    mieux = []
    for ici, _ in _bords(lignes[0]) if lignes else ():
        rangs = []
        for ligne in lignes:
            pres = min(_bords(ligne), key=lambda b: abs(b[0] - ici), default=None)
            if not pres or abs(pres[0] - ici) > ECART:
                break
            rangs.append(pres[1])
        mieux = max(mieux, rangs, key=len)
    return mieux if len(mieux) > 2 else []


def panneau(cote):
    """Celui qui a pris le clavier, d'après ses lignes."""
    return Panneau(any(RENDRE.search(ligne) for ligne in cote))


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
    if isinstance(ouvert, Panneau):
        return "le panneau ouvert à côté de la conversation garde le clavier : un commentaire y est sans doute commencé. Finis-le, ou efface-le, dans le terminal de la session"
    nom = f"« {commun.court(ouvert.titre, 90)} »" if ouvert.titre else "une question de Claude Code"
    return f"{nom} est ouvert dans la session de l'agent : réponds-y sur sa fiche ou dans l'app Claude"
