"""Ce que le module du projet ajoute : le nom de ses composants, et des liens qu'aucun import ne montre (docs/modules.md, point « impact »).

Sa réponse se vérifie comme le reste : ce qui n'a pas la bonne forme, ou nomme ce qui n'est pas dans ce commit, est laissé de côté."""

from atboard.impact.resoudre import joindre
from atboard.socle import commun, modules

NOMS_MAX, LIENS_MAX, LONGUEUR, DELAI = 2000, 5000, 80, 20


def _lieu(dit, fichiers, presents):
    """Un fichier de ce commit, ou un dossier (« app/ ») ; None : ni l'un ni l'autre."""
    chemin = joindre(dit.strip() or "/") if isinstance(dit, str) and "\0" not in dit else None
    if not chemin:
        return None
    return chemin if chemin in fichiers else f"{chemin}/" if chemin in presents else None


def _mot(x, sinon=""):
    return " ".join(x.split())[:LONGUEUR] if isinstance(x, str) else sinon


def demander(commit, fichiers, presents):
    """({chemin ou « dossier/ »: composant}, {(de, vers): raison})."""
    noms, liens, refuses = {}, {}, 0
    for dit in modules.rassembler("impact", commit, tuple(fichiers), delai=DELAI) if modules.branches("impact") else ():
        dit = dit if isinstance(dit, dict) else {}
        siens, siens_liens = dit.get("composants"), dit.get("liens")
        for nom, lieux in siens.items() if isinstance(siens, dict) else ():
            for lieu in lieux if isinstance(lieux, (list, tuple)) else (lieux,):
                ou = _lieu(lieu, fichiers, presents)
                if ou and _mot(nom) and len(noms) < NOMS_MAX:
                    noms[ou] = _mot(nom)
                else:
                    refuses += 1
        for lien in siens_liens if isinstance(siens_liens, (list, tuple)) else ():
            de, vers = (_lieu(lien.get(cle), fichiers, presents) for cle in ("de", "vers")) if isinstance(lien, dict) else (None, None)
            if de and vers and de != vers and len(liens) < LIENS_MAX:
                liens[de, vers] = _mot(lien.get("raison"))
            else:
                refuses += 1
    if refuses:
        commun.dire(f"module (impact) : {refuses} noms ou liens laissés de côté (absents de ce commit, ou mal écrits)")
    return noms, liens
