"""Le titre et la description d'une tâche ou d'une PR, tirés de leurs propres mots."""

import re

from atboard.conversations import jointes, transcription
from atboard.socle import cache, commun

TITRE, DESCRIPTION = 90, 240  # longueurs d'une carte
MOT_POUR_MOT = re.compile(r"Demande du propriétaire[^:«]*:\s*(?=«)")


def allege(texte):
    """Markdown → texte d'une ligne."""
    texte = re.sub(r"```.*?(?:```|$)", " ", texte, flags=re.S)
    texte = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", texte)
    texte = re.sub(r"^\s*(?:#{1,6}|>|[-*+]|\|?[\s:|-]+\|$)\s*", "", texte, flags=re.M)
    texte = re.sub(r"(\*\*|__|`)", "", texte)
    texte = re.sub(r"(?<![\w*])\*(?=\S)([^*\n]+?)(?<=\S)\*(?![\w*])", r"\1", texte)
    return re.sub(r"\s+", " ", texte.replace("|", " ")).strip()


_PREMIERS = cache.Recents()  # {fichier: premier message du propriétaire} : il ne change plus


def premier(chemin):
    """Le premier message du propriétaire dans la conversation de ce worktree, ou None."""
    trouve = transcription.journal(chemin)
    if not trouve:
        return None
    fichier = trouve[1]
    message = _PREMIERS.get(fichier)
    if not message:
        try:
            with open(fichier, "rb") as f:
                message = next((jointes.sans_jointes(x[3])[0] for x in transcription.lire_faits(f.read(transcription.BLOC)) if x[0] == "moi"), None)
        except OSError:
            return None
        if not message:
            return None
        _PREMIERS[fichier] = message
    return message


def titrer(texte):
    """(titre, suite) d'une consigne : sa première phrase, coupée à une articulation si elle est longue. Un premier paragraphe
    sans point est une phrase."""
    entier = MOT_POUR_MOT.sub("", texte or "")
    texte, debut = allege(entier), allege(re.split(r"\n\s*\n", entier.strip(), maxsplit=1)[0])
    phrase = debut if debut and texte.startswith(debut) else texte
    fin = re.search(r"(?<=[.!?…])\s", phrase)
    phrase = phrase[: fin.start()] if fin else phrase
    if len(phrase) > TITRE:
        coupes = [(m.start(), m.group()) for m in re.finditer(r" : |, | ; | — | \(", phrase[:TITRE]) if m.start() >= 24]
        annonce = [k for k, signe in coupes if signe == " : " and k >= 40]  # « l'ensemble : le détail »
        phrase = phrase[: annonce[-1] if annonce else coupes[-1][0]] if coupes else commun.court(phrase, TITRE)
    return phrase.rstrip(" .,;:") or None, texte[len(phrase.rstrip("…")):].lstrip(" .,;:—")


def presenter(registre, chemin=None):
    """(titre, description) d'une tâche : ce que l'agent ou le lancement a déclaré (`atboard decrire`, `--titre`), sinon
    les mots de la consigne, sinon ceux du premier message (session ouverte depuis l'app Claude)."""
    titre, description = registre.get("titre"), registre.get("description")
    if not (titre and description):
        tire, suite = titrer(registre.get("consigne") or (premier(chemin) if chemin else None))
        description = description or (None if titre else commun.court(suite, DESCRIPTION) or None)
        titre = titre or tire
    return titre, description


def extrait_pr(corps):
    """Ce que change une PR : sa partie « Quoi », si le modèle de PR du projet en a une, sinon son début."""
    corps = re.sub(r"<!--.*?-->", "", (corps or "").replace("\r", ""), flags=re.S)
    quoi = re.search(r"^##\s*Quoi\s*\n(.*?)(?=^##\s|\Z)", corps, flags=re.S | re.M)
    texte = re.sub(r"^#+ .*$", "", quoi.group(1) if quoi else corps, flags=re.M)
    return commun.court(allege(texte), DESCRIPTION) or None
