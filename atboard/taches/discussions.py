"""Une discussion : parler avec un agent sans branche ni worktree, donc sans rien à livrer, à poser ou à relire.

Elle a un dossier vide à elle (`reglages.DISCUSSIONS`), et c'est tout ce qui la distingue d'une tâche pour le reste de l'outil : sa conversation s'y
range à part, son nom, sa fiche, ses fichiers joints, sa veille et sa copie durable sont ceux d'une tâche. Être dans ce dossier suffit à tenir
l'agent en lecture seule (moteurs/lecture.py), à l'ouverture comme à chaque reprise : aucune option ne l'en fait sortir.

Elle lit l'arbre principal du dépôt, qui suit la branche principale. Finie, elle s'archive : son dossier s'en va, ses échanges se relisent avec
les tâches finies (contexte/archives.py). Devenue mûre, elle se transforme en tâche dans la page, qui remplit la saisie et n'envoie rien."""

import contextlib
import os
import time

from atboard import conversations
from atboard.contexte import archives
from atboard.moteurs import lecture, tour
from atboard.socle import ajustes, commun, comptes, depot, reglages, systeme
from atboard.taches import depart, gardes, registre

MUETTE = 14 * 86400  # s ; au ménage de la nuit, une discussion où plus rien ne se dit s'archive


def promesses():
    """{compte: {tenue, dit}} : ce qui empêche l'agent de chaque compte d'écrire, tel que la page le dit avant d'ouvrir."""
    return {compte: lecture.de(compte) for compte in comptes.tous()}


refus = lecture.refus  # pourquoi ce compte n'en ouvre pas ; la page le demande avant de lancer


def ouvrir(nom):
    chemin = f"{reglages.DISCUSSIONS}/{nom}"
    os.makedirs(chemin, exist_ok=True)
    return chemin


def options(chemin):
    """Ce qui s'ajoute à `claude` dans ce dossier ; rien pour une tâche."""
    return lecture.claude() if depot.en_lecture(chemin) else []


def _lieu():
    tete = depot.git("log", "-1", "--format=%h « %s »", cwd=reglages.MAIN, check=False)
    return (f"Le projet se lit dans {reglages.MAIN} : c'est ce chemin qu'il faut donner à tes outils, ton dossier à toi est vide. Il est sur {reglages.BRANCHE}"
            + (f", au commit {commun.court(tete.replace(chr(10), ' '), 120)}" if tete else "") + ".")  # fmt: skip


REGLES = ("Tu es en lecture seule : ni branche, ni worktree, et rien de ce que tu tenterais d'écrire ne passerait. N'essaie pas de le contourner, et ne demande "
          "pas qu'on t'y autorise.")  # fmt: skip
SUITE = ("Vérifie dans le code ce que tu avances. Réponds ici, simplement. Quand une idée est mûre, dis-le, et écris la consigne complète de la tâche qui la "
         "ferait : le propriétaire la relit et la lance depuis la page, pas toi.")  # fmt: skip


def accueil(nom, compte):
    """Ce que l'outil ajoute au premier message. Son début, jusqu'au premier point, est ce que la conversation reconnaît pour ne montrer que les
    mots du propriétaire (conversations/transcription.py, ATBOARD_APRES)."""
    regles = "" if comptes.est_claude(compte) else tour.regles()
    return f"(Discussion « {nom} », ouverte par `{reglages.NOM} discuter`. {REGLES} {_lieu()} {SUITE} {regles}Les règles que le projet se donne passent avant celles-ci.)"


def contexte(nom, titre="", compte=""):
    """Ce que l'outil dit à un autre agent qui prend la suite ; un seul paragraphe, comme pour une tâche (ATBOARD_AVANT)."""
    regles = tour.regles() if compte and not comptes.est_claude(compte) else ""
    return f"Tu reprends la discussion « {nom} »{f', nommée « {titre} »' if titre else ''}. {REGLES} {_lieu()} {SUITE} {regles}Les règles que le projet se donne passent avant celles-ci."


def fermer_le_dossier(nom):
    """Son dossier est vide par construction : s'il ne l'est pas, quelqu'un y a mis quelque chose, et il reste."""
    with contextlib.suppress(OSError):
        os.rmdir(f"{reglages.DISCUSSIONS}/{nom}")
    return not os.path.lexists(f"{reglages.DISCUSSIONS}/{nom}")


def archiver(discussion):
    """Pourquoi elle reste ouverte, en une phrase ; None : elle est archivée, et se relit avec les tâches finies."""
    nom, chemin = discussion["nom"], discussion["chemin"]
    if conversations.fermer(nom) == "occupee":
        return f"l'agent de « {nom} » travaille encore."
    if systeme.session_alive(chemin):
        return f"« {nom} » a une session ouverte hors de {reglages.NOM} : ferme-la d'abord."
    if os.listdir(chemin):
        return f"« {nom} » reste : il y a quelque chose dans son dossier, qui devrait être vide ({chemin})."
    conversations.restes.balayer(chemin)
    archives.clore(nom, chemin, None)  # avant que rien ne parte : ses derniers échanges et sa fiche
    if not fermer_le_dossier(nom):
        return f"« {nom} » reste : son dossier n'a pas pu être retiré ({chemin})."
    registre.reg_effacer(nom)
    gardes.ranger(nom)
    depart.effacer(nom)
    return None


def menage(procs, vraiment):
    """([archivées], [gardées]) : celles où plus rien ne se dit depuis longtemps ; aucune si l'installation ne range jamais (`[taches] menage = 0`)."""
    parties, gardees = [], []
    for d in depot.discussions():
        dernier = (conversations.resume(d["chemin"], False) or {}).get("dernier") or os.stat(d["chemin"]).st_mtime
        muette = time.time() - dernier
        if not ajustes.valeur("taches.menage") or muette < MUETTE or systeme.session_alive(d["chemin"], procs):
            gardees.append(f"{d['nom']} (discussion)")
        elif vraiment and (pourquoi := archiver(d)):
            gardees.append(f"{d['nom']} (discussion : {pourquoi})")
        else:
            parties.append(f"{d['nom']} — discussion muette depuis {int(muette // 86400)} jours, archivée")
    return parties, gardees
