"""Ce qui se lance par « /nom » dans une session : les skills qu'elle a annoncés, et les commandes du CLI qui servent à distance."""

import json
import re

from atboard.conversations import presentation, transcription
from atboard.socle import cache, commun, comptes

# Les skills de LA session : Claude Code les annonce à l'agent au début du journal (« skill_listing »), avec leur
# description. Ceux que servent des connecteurs (MCP) sont laissés : leur description vient d'ailleurs. Devant, les
# commandes du CLI qui s'écrivent d'un trait et servent à distance ; celles qui ouvrent un écran ne se pilotent pas d'ici.
COMMANDES_CLI = (("compact", "Résumer la conversation"),)
# Ceux de Claude Code, dits en français et rangés devant ; un skill que le projet ajoute garde sa propre description.
EN_FRANCAIS = {"code-review": "Relire le diff, chercher les bugs", "simplify": "Simplifier le code modifié",
               "security-review": "Revue de sécurité de la branche"}  # fmt: skip
COMMANDE_RE = re.compile(r"^/([A-Za-z0-9][A-Za-z0-9_:.-]{0,80})(?:[ \t]+(.*))?$", re.S)
TETE_JOURNAL = 8 << 20  # l'annonce est dans les premières entrées
_SKILLS = cache.Recents()  # {journal: (taille lue, [(nom, description)])}


def _skills(fichier, taille):
    connu = _SKILLS.get(fichier)
    if connu and (connu[1] or connu[0] >= min(taille, TETE_JOURNAL)):
        return connu[1]
    trouves = []
    try:
        with open(fichier, "rb") as f:
            while f.tell() < TETE_JOURNAL and (ligne := f.readline()):  # jamais ces 8 Mo d'un coup
                if b'"skill_listing"' not in ligne:
                    continue
                try:
                    annonce = json.loads(ligne).get("attachment") or {}
                except (ValueError, AttributeError):
                    continue
                if annonce.get("type") != "skill_listing" or not annonce.get("isInitial"):
                    continue
                noms = {n for n in annonce.get("names") or [] if isinstance(n, str)}
                for item in str(annonce.get("contentWithoutServedSkills") or annonce.get("content") or "").split("\n"):
                    nom, _, description = item[2:].partition(": ")
                    if item.startswith("- ") and nom in noms and COMMANDE_RE.fullmatch("/" + nom) and " " not in nom and not nom.startswith("claude_ai_"):
                        trouves.append((nom, commun.court(presentation.allege(description), 140)))
                if trouves:
                    break
    except OSError:
        return []
    _SKILLS[fichier] = (min(taille, TETE_JOURNAL), trouves)
    return trouves


def commandes(chemin):
    """[{nom, description}] : ce que « /nom » lance dans la session de cette tâche, le plus courant d'abord."""
    trouve = transcription.journal(chemin)
    if trouve and not comptes.est_claude(trouve[0]):  # les autres programmes n'en ont pas qui se lancent d'ici
        return []
    skills = _skills(trouve[1], trouve[3]) if trouve else []
    devant = [s for s in skills if s[0] in EN_FRANCAIS]
    suite = [*COMMANDES_CLI, *devant, *(s for s in skills if s[0] not in EN_FRANCAIS)]
    return [{"nom": nom, "description": EN_FRANCAIS.get(nom, description)} for nom, description in suite]


def commande_de(chemin, texte):
    """« /nom la suite » si ce message lance une commande ou un skill de cette session, sinon None : un message."""
    trouve = COMMANDE_RE.match((texte or "").strip())
    if not trouve or trouve.group(1) not in {c["nom"] for c in commandes(chemin)}:
        return None
    # Une tabulation tapée dans la saisie y complèterait un nom : une espace à sa place.
    suite = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", (trouve.group(2) or "").replace("\r", "").replace("\t", " ")).strip()
    return f"/{trouve.group(1)} {suite}".rstrip()
