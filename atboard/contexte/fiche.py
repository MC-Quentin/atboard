"""Les points de la fiche d'une tâche (`<reglages.CONTEXTES>/<tâche>/fiche.json`) : une phrase chacun, rangée par genre.

Un point est DÉCLARÉ par qui l'écrit : l'agent (son compte), ou le propriétaire. Il n'est VÉRIFIÉ que si quelqu'un d'autre que l'agent
l'a constaté : un test que l'outil a lancé lui-même (`atboard noter --test`), avec son commit et son issue, ou le propriétaire, depuis la
page. Le reste de ce qui est vérifié, l'outil le constate au moment de le dire (constats.py). C'est un repère honnête, pas une barrière :
un agent qui travaille en root peut toujours écrire dans un fichier.

Une question marquée `demande` est posée au propriétaire (`atboard demander`) : la page et Discord la montrent jusqu'à sa réponse
(pr/decider.py, qui la lit ici) ; les autres sont pour qui prendrait la suite.

    {"points": [{id, genre, texte, t, par, maj?, demande?, regle?: {t, par}, verifie?: {par, t, commit?, code?, modifie?}}], "vu": t, "fin"?: …}

Un chantier (atboard/chantiers/) a la même, sous le nom « chantier:<id> » : rangée dans `.chantiers`, elle ne se prend pas pour celle d'une
tâche dont le worktree est parti (archives.py)."""

import os
import re
import time

from atboard.conversations import copie
from atboard.conversations.transcription import BLOCS
from atboard.socle import commun, reglages

GENRES = {  # dans l'ordre où la fiche les montre : (la lettre de leurs références, leur titre)
    "objectif": ("O", "Objectif"),
    "decision": ("D", "Décisions"),
    "contrainte": ("C", "Contraintes"),
    "probleme": ("P", "Problèmes rencontrés"),
    "verifie": ("V", "Contrôles faits"),
    "reste": ("R", "Reste à vérifier"),
    "question": ("Q", "Questions en attente"),
    "ref": ("F", "Références"),
}
LUI = "proprietaire"  # « par » : ni un compte ni un agent
TEXTE, OUVERTS, REGLES = 400, 60, 40  # caractères d'un point ; points ouverts d'une fiche ; points réglés gardés
PLACE = 6000  # caractères de la fiche dans une passation ; le reste se lit par `atboard noter`
CHANTIER, CHANTIERS = "chantier:", ".chantiers"


def dossier(nom):
    """Où est la fiche de cette tâche, ou de ce chantier ; None : rien ne se garde ici, ou le nom n'en est pas un."""
    if not nom or not nom.startswith(CHANTIER):
        return copie.dossier(nom)
    ident = nom.removeprefix(CHANTIER)
    return f"{reglages.CONTEXTES}/{CHANTIERS}/{ident}" if reglages.CONTEXTES and reglages.NAME_RE.match(ident) else None


def _ouvrir(nom):
    """Le même, créé pour son seul propriétaire."""
    if not nom.startswith(CHANTIER):
        return copie.ouvrir(nom)
    for chemin in (reglages.CONTEXTES, f"{reglages.CONTEXTES}/{CHANTIERS}", dossier(nom)):
        os.makedirs(chemin, mode=0o700, exist_ok=True)
    return dossier(nom)


def _chemin(nom):
    return f"{dossier(nom)}/fiche.json"


def lire(nom):
    """{"points": […], …} ; sans fiche : aucun point."""
    fiche = commun.lire_json(_chemin(nom)) if dossier(nom) else {}
    points = [p for p in fiche.get("points") or [] if isinstance(p, dict) and p.get("genre") in GENRES and p.get("id") and p.get("texte")]
    return {**fiche, "points": points}


def changer(nom, geste):
    """Relit, change (`geste(fiche)`), réécrit d'un seul tenant ; rend ce que rend le geste."""
    if not dossier(nom):
        raise ValueError("tâche inconnue")
    with commun.verrou(_ouvrir(nom), ".fiche"):
        fiche = lire(nom)
        rendu = geste(fiche)
        regles = [p for p in fiche["points"] if p.get("regle")]
        partis = {p["id"] for p in sorted(regles, key=lambda p: p["regle"]["t"])[:-REGLES]}
        fiche["points"] = [p for p in fiche["points"] if p["id"] not in partis]
        commun.ecrire_json(_chemin(nom), fiche, mode=0o600)
        return rendu


def ouverts(fiche, genre=None):
    return [p for p in fiche["points"] if not p.get("regle") and genre in (None, p["genre"])]


def propre(dit):
    """Le texte d'un point, tel qu'il se garde ; ValueError s'il est trop court ou trop long."""
    texte = " ".join(str(dit or "").split())
    if not 3 <= len(texte) <= TEXTE:
        raise ValueError(f"une phrase de 3 à {TEXTE} caractères")
    return texte


def _point(fiche, ident):
    point = next((p for p in ouverts(fiche) if p["id"] == str(ident).upper()), None)
    if not point:
        raise ValueError(f"« {str(ident)[:12]} » n'est pas un point ouvert de la fiche")
    return point


def ajouter(nom, genre, texte, par, **plus):
    """Le point noté. L'objectif est unique : un nouveau remplace l'ancien, sauf celui du propriétaire, qu'un agent ne change pas."""
    texte = propre(texte)
    if genre not in GENRES:
        raise ValueError(f"genre inconnu ; un de : {', '.join(GENRES)}")

    def geste(fiche):
        deja = next((p for p in ouverts(fiche, genre) if p["texte"] == texte), None)
        if deja and not plus:
            return deja
        if len(ouverts(fiche)) >= OUVERTS:
            raise ValueError(f"{OUVERTS} points ouverts au plus : règle ceux qui ne servent plus")
        if genre == "objectif":
            for p in ouverts(fiche, genre):
                if p["par"] == LUI != par:
                    raise ValueError("l'objectif est celui qu'a écrit le propriétaire : lui seul le change")
                p["regle"] = {"t": time.time(), "par": par}
        lettre = GENRES[genre][0]
        fiche.setdefault("rangs", {})[lettre] = rang = (fiche.get("rangs") or {}).get(lettre, 0) + 1  # une référence ne sert jamais deux fois
        point = {"id": f"{lettre}{rang}", "genre": genre, "texte": texte, "t": time.time(), "par": par, **plus}
        fiche["points"].append(point)
        return point

    return changer(nom, geste)


def regler(nom, ident, par):
    """Ce point n'a plus cours : il quitte la passation, et reste lisible dans la page. Un agent ne retire pas ce que le propriétaire a écrit."""
    def geste(fiche):
        point = _point(fiche, ident)
        if point["par"] == LUI != par and point["genre"] not in ("reste", "question"):
            raise ValueError(f"{point['id']} est du propriétaire : lui seul le retire")
        point["regle"] = {"t": time.time(), "par": par}
        return point

    return changer(nom, geste)


def _clore_les_demandes(fiche, avant, par):
    for p in ouverts(fiche, "question"):
        if p.get("demande") and p["t"] < avant:
            p["regle"] = {"t": time.time(), "par": par}


def demander(nom, texte, par):
    """La question que l'agent pose au propriétaire, une à la fois : la nouvelle remplace la précédente."""
    texte = propre(texte)
    changer(nom, lambda fiche: _clore_les_demandes(fiche, float("inf"), par))
    return ajouter(nom, "question", texte, par, demande=True)


def repondues(nom, parole):
    """Le propriétaire a parlé à cette heure-là : ce qui lui était demandé avant a sa réponse, dans la conversation."""
    if any(p.get("demande") and p["t"] < parole for p in ouverts(lire(nom), "question")):
        changer(nom, lambda fiche: _clore_les_demandes(fiche, parole, "reponse"))


def corriger(nom, ident, texte):
    """Le propriétaire récrit un point : il est à lui, et ce qui l'avait vérifié ne vaut plus."""
    texte = propre(texte)

    def geste(fiche):
        point = _point(fiche, ident)
        point.update(texte=texte, par=LUI, maj=time.time())
        point.pop("verifie", None)
        return point

    return changer(nom, geste)


def verifier(nom, ident):
    """Le propriétaire l'a vérifié lui-même : ce qui restait à vérifier l'est."""
    def geste(fiche):
        point = _point(fiche, ident)
        if point["genre"] == "reste":
            fiche.setdefault("rangs", {})["V"] = rang = (fiche.get("rangs") or {}).get("V", 0) + 1
            point.update(genre="verifie", id=f"V{rang}")
        point.update(verifie={"par": LUI, "t": time.time()}, maj=time.time())
        return point

    return changer(nom, geste)


def prouver(nom, commande, code, commit, modifie, par):
    """Un test que l'outil vient de lancer : son issue, telle qu'il l'a vue. Le même, relancé, remplace le précédent."""
    texte = commun.court(" ".join(commande.split()), 200)

    def geste(fiche):
        fiche["points"] = [p for p in fiche["points"] if not (p["genre"] == "verifie" and p["texte"] == texte and (p.get("verifie") or {}).get("par") == "test")]

    changer(nom, geste)
    return ajouter(nom, "verifie", texte, par, verifie={"par": "test", "t": time.time(), "commit": commit, "code": code, "modifie": bool(modifie)})


def changes_par_lui(nom):
    """[phrase] : ce que le propriétaire a changé dans la page depuis le dernier passage d'un agent, dit une fois."""
    if not lire(nom)["points"]:
        return []

    def geste(fiche):
        vu, fiche["vu"] = fiche.get("vu") or 0, time.time()
        dits = [f"{p['id']} retiré : {p['texte']}" for p in fiche["points"] if (p.get("regle") or {}).get("par") == LUI and p["regle"]["t"] > vu]
        return dits + [f"{p['id']} : {p['texte']}{' (vérifié par lui)' if p.get('verifie') else ''}" for p in ouverts(fiche)
                       if p.get("maj", 0) > vu or p["par"] == LUI and p["t"] > vu]  # fmt: skip

    return changer(nom, geste)


# ── La dire en texte ───────────────────────────────────────────────────────────────────────────


def net(texte):
    """Sans la fin d'un bloc de la passation : ce qui la suit passerait pour les mots du propriétaire (transcription.ATBOARD_AVANT)."""
    return re.sub(rf"</(?={'|'.join(BLOCS)})", "‹/", texte)


def preuve(point, tete=""):
    """Comment ce point a été vérifié ; vide : il est seulement déclaré. `tete` : le commit actuel."""
    vu = point.get("verifie")
    if not vu:
        return ""
    if vu["par"] == LUI:
        return "vérifié par le propriétaire"
    issue = "test réussi" if vu.get("code") == 0 else f"test en échec, code {vu.get('code')}"
    ou = f" au commit {(vu.get('commit') or '?')[:8]}" + (" avec des modifications non commitées" if vu.get("modifie") else "")
    return issue + ou + (", le code a changé depuis" if tete and vu.get("commit") and vu["commit"] != tete else "")


def en_texte(nom, constats=(), tete="", place=PLACE, suite="noter"):
    """La fiche telle qu'un agent la lit ; « » si personne n'y a rien mis et que rien n'est constaté. `suite` : la commande qui la montre en
    entier, quand elle ne tient pas dans `place`."""
    fiche = lire(nom)
    ligne = lambda p: f"- {p['id']} {p['texte']}" + (" (du propriétaire)" if p["par"] == LUI else "")  # noqa: E731
    faites = ouverts(fiche, "verifie")
    blocs = [(genre, titre, [ligne(p) for p in ouverts(fiche, genre)]) for genre, (_, titre) in GENRES.items() if genre != "verifie"]
    blocs[4:4] = [("vu", "Vérifié", [f"- {c['dit']}" for c in constats] + [f"{ligne(p)} — {preuve(p, tete)}" for p in faites if p.get("verifie")]),
                  ("dit", "Déclaré par un agent, que personne n'a vérifié", [ligne(p) for p in faites if not p.get("verifie")])]  # fmt: skip
    # Trop longue : ce qui sert le moins à la suite cède d'abord, le plus ancien en tête ; les décisions et les contraintes en dernier.
    retires, taille = 0, lambda: sum(len(x) + 1 for _, _, lignes in blocs for x in lignes)
    for genre in ("ref", "probleme", "dit", "vu", "question", "reste", "decision", "contrainte"):
        lignes = next(x[2] for x in blocs if x[0] == genre)
        while taille() > place and lignes:
            lignes.pop(0)
            retires += 1
    dits = [f"{titre} :\n" + "\n".join(lignes) for _, titre, lignes in blocs if lignes]
    if retires:
        dits.append(f"({retires} de plus : {commun.commande()} {suite})")
    return net("\n".join(dits))
