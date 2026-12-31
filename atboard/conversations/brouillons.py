"""Les brouillons d'une nouvelle tâche, gardés ici pour se retrouver d'un appareil à l'autre.

Une fiche par brouillon (`reglages.BROUILLONS`/fiches/<id>.json) : texte, titre, compte, réglage, noms des fichiers
rangés à côté (jointes.py, place `~`). Ils ne sont qu'au propriétaire : leur contenu ne va ni aux données de la page, ni à un journal.

`version` est l'heure de l'enregistrement, en millisecondes : aucune ne sert deux fois, même après une suppression. Un appareil dit celle dont il part ; une autre ici : deux textes, et aucun n'efface
l'autre (la page garde le sien sous un nouvel identifiant). Lancer ou supprimer un brouillon vise de même la version vue : la
« marque » `<id>:<version>`. `cle` : celle de l'envoi dont la réponse s'est perdue (taches/depart.py) ; toute retouche l'efface, un
brouillon qui la porte est donc exactement ce qui est parti."""

import contextlib
import os
import re
import time

from atboard.conversations import jointes
from atboard.socle import commun, comptes, reglages, systeme

ID_RE = re.compile(r"^[0-9a-f]{16}$")
MARQUE_RE = re.compile(r"^([0-9a-f]{16}):(\d{1,15})$")
POINT = 60, 400  # points d'une fiche, caractères de chacun : ceux de contexte/fiche.py
NOMBRE, CARACTERES = 50, 20000  # au-delà de ce qui s'envoie (12 000) : un brouillon trop long se garde, pour être coupé


def _fiche(ident):
    return f"{jointes.fiches()}/{ident}.json"


def _reglages(dits):
    """{compte: {modele, effort}}, réduit à ce qui se connaît."""
    out = {}
    for compte, x in dits.items() if isinstance(dits, dict) else ():
        # Hors de Claude, « » est un choix : le modèle ou la réflexion que son programme prend de lui-même.
        vides = () if comptes.est_claude(compte) else ("",)
        if compte in comptes.tous() and isinstance(x, dict) and x.get("modele") in (*comptes.modeles(compte), *vides) and x.get("effort") in (*reglages.EFFORTS, *vides):
            out[compte] = {"modele": x["modele"], "effort": x["effort"]}
    return out


def _contenu(data):
    """(ce qui se garde de ce brouillon, None), ou (None, pourquoi il est refusé)."""
    texte, titre, noms = data.get("texte"), data.get("titre") or "", data.get("fichiers") or []
    if not isinstance(texte, str) or not isinstance(titre, str) or not isinstance(noms, list) or data.get("compte") not in comptes.tous():
        return None, "brouillon illisible"
    if len(texte) > CARACTERES:
        return None, "brouillon trop long"
    noms = [n for n in dict.fromkeys(n for n in noms if isinstance(n, str)) if jointes.JOINTE_RE.match(n)]
    return {"texte": texte, "titre": titre[:90], "compte": data["compte"], "reglages": _reglages(data.get("reglages")), "fichiers": noms[: 2 * jointes.JOINTES_MESSAGE],
            "cle": str(data.get("cle") or "")[:40], **_en_plus(data)}, None  # fmt: skip


def _en_plus(data):
    """Ce que peu de brouillons portent : le chantier de la tâche, une discussion plutôt qu'une tâche, les points de sa fiche. Rien de tout cela :
    aucune clé, comme dans ceux d'avant. Ce qu'ils valent se vérifie à l'envoi (versions/echanges.py)."""
    points = [{"genre": str(p.get("genre"))[:20], "texte": str(p.get("texte"))[:POINT[1]]} for p in data.get("points") or [] if isinstance(p, dict)] if isinstance(data.get("points"), list) else []
    chantier = data.get("chantier")
    return {k: x for k, x in (("chantier", chantier[:60] if isinstance(chantier, str) else ""), ("discuter", data.get("discuter") is True), ("points", points[:POINT[0]])) if x}


def _montrer(ident, fiche):
    """Avec le nom et la taille de ses fichiers ; ceux qui ne sont plus là n'y sont pas."""
    fichiers = []
    for nom in fiche.get("fichiers") or []:
        with contextlib.suppress(OSError):
            fichiers.append({"nom": nom, "origine": jointes.origine_de(jointes.BROUILLON, nom), "taille": os.path.getsize(f"{reglages.BROUILLONS}/{nom}")})
    return {**fiche, "id": ident, "fichiers": fichiers}


def _lire(ident):
    """Celui d'un compte parti reste à son propriétaire : il passe au compte par défaut."""
    fiche = commun.lire_json(_fiche(ident))
    return {**fiche, "compte": systeme.compte_connu(fiche.get("compte"))} if isinstance(fiche.get("texte"), str) else None


def _idents():
    with contextlib.suppress(OSError):
        return [f[:-5] for f in os.listdir(jointes.fiches()) if f.endswith(".json") and ID_RE.match(f[:-5])]
    return []


def lister():
    """Tous, le dernier touché d'abord."""
    lus = [(i, _lire(i)) for i in _idents()]
    return sorted((_montrer(i, f) for i, f in lus if f), key=lambda b: -b["maj"])


def enregistrer(data):
    """({id, version, maj}, None) ; (le brouillon d'ici, « modifié ailleurs ») si l'appareil part d'une autre version ; (None, pourquoi)."""
    ident, version = str(data.get("id") or ""), data.get("version")
    if not ID_RE.match(ident) or not isinstance(version, int):
        return None, "brouillon illisible"
    contenu, err = _contenu(data)
    if err:
        return None, err
    os.makedirs(reglages.BROUILLONS, mode=0o700, exist_ok=True)
    os.makedirs(jointes.fiches(), mode=0o700, exist_ok=True)
    with commun.verrou(jointes.fiches()):
        ici = _lire(ident)
        if ici and ici["version"] != version:
            if any(ici.get(k) != contenu.get(k) for k in (*contenu, "chantier", "discuter", "points") if k != "cle"):
                return _montrer(ident, ici), "modifié ailleurs"
            if ici.get("cle") == contenu["cle"]:
                return {"id": ident, "version": ici["version"], "maj": ici["maj"]}, None  # le même, dont la réponse s'était perdue
        if not ici and len(_idents()) >= NOMBRE:
            return None, f"{NOMBRE} brouillons déjà gardés"
        now = time.time()
        neuf = {"version": max(int(now * 1000), version + 1, ici["version"] + 1 if ici else 0), "maj": round(now, 3)}
        commun.ecrire_json(_fiche(ident), {**contenu, **neuf})
        time.sleep(0.002)  # sous le verrou : la version suivante sera forcément une autre heure
    return {"id": ident, **neuf}, None


def marque(brouillon):
    return f"{brouillon['id']}:{brouillon['version']}"


def retirer(vu):
    """Supprimé, ou parti avec sa tâche, dans l'état de cette marque ; retouché depuis sur un autre appareil, il reste, et se rend.
    Ses fichiers restent (« Annuler »), jusqu'à ce que le ménage les trouve sans brouillon."""
    lu = MARQUE_RE.match(vu or "")
    if not lu or not os.path.isdir(jointes.fiches()):
        return None
    ident = lu.group(1)
    with commun.verrou(jointes.fiches()):
        ici = _lire(ident)
        if ici and ici["version"] != int(lu.group(2)):
            return _montrer(ident, ici)
        with contextlib.suppress(OSError):
            os.unlink(_fiche(ident))
    return None


def envoyes(cle):
    """Cet envoi est parti : les brouillons qui en portent la clé n'ont plus lieu d'être, quelle que soit leur version."""
    for b in lister() if cle else ():
        if b.get("cle") == cle:
            retirer(marque(b))


def reconnaitre(vu, texte, noms):
    """La marque de ce brouillon tel qu'il est ici, s'il dit la même chose que ce qui part : la réponse d'un enregistrement s'était
    perdue, l'appareil n'en connaît pas la version. Sinon, celle qu'il a vue."""
    lu = MARQUE_RE.match(vu or "")
    ici = _lire(lu.group(1)) if lu else None
    meme = ici and "".join(ici["texte"].split()) == "".join(texte.split()) and set(ici.get("fichiers") or []) == set(noms)
    return f"{lu.group(1)}:{ici['version']}" if meme else vu if lu else ""
