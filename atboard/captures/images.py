"""Le registre des images d'une tâche : ce qui se garde, ce que sa carte en montre.

L'outil ne prend aucune image lui-même : un module du projet le fait, qui déclare la capacité « captures » (socle/modules.py)
et les range ici. Ce fichier est leur protocole. Par tâche, un dossier (`reglages.CAPTURES/<tâche>`) : des images WebP
nommées par leur contenu (`ranger`), chacune avec sa miniature, et `index.json` (`lire_index`, `ecrire_index`) :

    {"series": <combien de séries ont été prises>, "vues": [<vue>, …]}
    une vue    {"nom", "appareil", "theme", "serie", "rang", "vue": {"cible", …}, "avant": <état> ou None, "etats": [<état>, …]}
               `nom` la désigne, unique dans son genre ; `vue.cible` : ce qu'elle montre (une page, une adresse) ; `avant` : la
               même chose avant le travail de la tâche ; `etats` : une image par série, la dernière à la fin ; `rang` : sa place
    un état    {"image", "mini", "l", "h", "t", "serie", "note", "commit"} : ses deux fichiers, sa taille, son heure, sa série

Trois genres (`genre_de`), chacun avec sa part de place, qu'aucun autre n'entame (`borner`) :
    « page »      une capture qu'un agent prend d'une page du projet
    « demande »   une vue qu'un agent demande, et que l'app du projet prend pour lui (`prise`, avec `vue.demande`)
    « photo »     une image que le propriétaire prend lui-même depuis l'app du projet (`prise`, sans `vue.demande`)
Le module peut garder d'autres champs dans une vue : rien ici ne les lit, rien ne les retire.
"""

import hashlib
import json
import os
import re
import shutil
import unicodedata

from atboard.socle import commun, depot, reglages

# Bornes : une série, une tâche, une image.
VUES_SERIE, VUES_TACHE, ETATS = 4, 8, 12
OCTETS_IMAGE, OCTETS_TACHE = 400_000, 20 << 20
VUES_APP, OCTETS_APP = 4, 10 << 20  # ce que prend l'app du projet a ses parts : les images du propriétaire, les vues demandées
FICHIER_RE = re.compile(r"^[0-9a-f]{16}(-mini)?\.webp$")


class Refus(Exception):
    """Ce que l'agent doit lire : une phrase, pas une trace."""


def cle_de(nom):
    plain = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:60] or "vue"


def dossier(tache):
    if not reglages.NAME_RE.match(tache or ""):
        raise Refus(f"nom de tâche inattendu : {tache!r}")
    return f"{reglages.CAPTURES}/{tache}"


def lire_index(tache):
    try:
        with open(f"{dossier(tache)}/index.json", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError, Refus):
        data = {}
    return data if isinstance(data, dict) and isinstance(data.get("vues"), list) else {"series": 0, "vues": []}


def images_de(vue):
    return [x for x in [vue.get("avant"), *vue["etats"]] if x]


def fichiers_cites(index):
    return {f for v in index["vues"] for x in images_de(v) for f in (x["image"], x["mini"])}


def tenir(vues, tailles, nombre, octets):
    """Les dernières vues et leurs derniers états, puis les plus anciens états en moins tant qu'elles pèsent trop."""
    vues = sorted(vues, key=lambda v: -v["serie"])[:nombre]
    for vue in vues:
        vue["etats"] = vue["etats"][-ETATS:]
    while sum(tailles.get(f, 0) for f in fichiers_cites({"vues": vues})) > octets:
        longues = [v for v in vues if len(v["etats"]) > 1]
        if not longues:
            break
        min(longues, key=lambda v: v["etats"][0]["serie"])["etats"].pop(0)
    return vues


def genre_de(vue):
    """« page » (un agent capture une page), « demande » (il demande une vue à l'app du projet) ou « photo » (le propriétaire,
    depuis l'app) : trois parts, et chacune se retire par ce qui l'a prise."""
    return "page" if not vue.get("prise") else "demande" if vue["vue"].get("demande") else "photo"


AILLEURS = {"page": "une capture de page : elle se retire par la commande qui l'a prise", "demande": "une vue demandée à l'app : elle se retire par la commande qui l'a demandée",
            "photo": "une image du propriétaire : elle ne se retire pas d'ici"}  # fmt: skip


def retirer(tache, nom, genre):
    """Enlève LA vue de ce nom et de ce genre. Une vue d'un autre genre peut porter le même nom : elle reste."""
    nommees = [v for v in lire_index(tache)["vues"] if cle_de(v["nom"]) == cle_de(nom)]
    if not nommees:
        raise Refus(f"aucune vue « {nom} » parmi les images de cette tâche.")
    if genre not in map(genre_de, nommees):
        raise Refus(f"« {nom} » est {AILLEURS[genre_de(nommees[0])]}.")
    with commun.verrou(dossier(tache)):
        index = lire_index(tache)
        index["vues"] = [v for v in index["vues"] if genre_de(v) != genre or cle_de(v["nom"]) != cle_de(nom)]
        ecrire_index(tache, index)


def borner(index, tailles):
    """Les captures de pages, les images du propriétaire et les vues demandées : aucune n'entame la part d'une autre."""
    parts = {"page": [], "photo": [], "demande": []}
    for v in index["vues"]:
        parts[genre_de(v)].append(v)
    gardees = [v for genre, vues in parts.items() for v in tenir(vues, tailles, *((VUES_TACHE, OCTETS_TACHE) if genre == "page" else (VUES_APP, OCTETS_APP)))]
    index["vues"] = sorted(gardees, key=lambda v: v["rang"])
    return index


def ecrire_index(tache, index, candidats=None):
    """L'index, puis le ménage : un fichier qu'il ne cite pas n'a plus de raison d'être (sauf la dernière planche).
    `candidats` : les seuls que ce ménage peut retirer. Une image de l'app peut arriver pendant une série : sous `commun.verrou`."""
    ici = dossier(tache)
    tailles = {e.name: e.stat().st_size for e in os.scandir(ici) if e.is_file()}
    borner(index, tailles)
    commun.ecrire_json(f"{ici}/index.json", index)
    cites = fichiers_cites(index)
    for nom in tailles:
        if FICHIER_RE.match(nom) and nom not in cites and (candidats is None or nom in candidats):
            os.unlink(f"{ici}/{nom}")


def effacer(tache):
    """Les images partent avec le worktree."""
    if reglages.NAME_RE.match(tache or ""):
        shutil.rmtree(f"{reglages.CAPTURES}/{tache}", ignore_errors=True)


def menage(dossiers):
    """Les tâches qui n'ont plus de worktree (retiré sans passer par `atboard`) : [effacées]."""
    perdues = depot.sans_worktree(reglages.CAPTURES, dossiers)
    for tache in perdues:
        effacer(tache)
    return perdues


def presenter(tache):
    """Ce que la page montre d'une tâche, ou None : les vues dans leur ordre, chacune avec son avant et ses états."""
    vues = []
    for v in lire_index(tache)["vues"]:
        garde = lambda x: {k: x[k] for k in ("image", "mini", "l", "h", "t", "serie", "note") if x.get(k) is not None}  # noqa: E731
        avant, fin = v.get("avant"), (v["etats"] or [None])[-1]
        if v.get("prise") and avant and fin and (avant["l"], avant["h"]) != (fin["l"], fin["h"]):
            avant = None  # deux tailles de fenêtre, deux perspectives : rien à superposer
        vues.append({"nom": v["nom"], "appareil": v["appareil"], "theme": v["theme"], "serie": v["serie"],
                     "avant": garde(avant) if avant else None, "etats": [garde(x) for x in v["etats"]],
                     **({"carte": True} if v.get("prise") else {}), **({"moi": True} if v.get("prise") and not v["vue"].get("demande") else {})})  # fmt: skip
    return vues or None


def changements(tache):
    """[(vue, cible)] de ce que les captures de cette tâche montrent de changé : un dernier état différent de son avant, ou une
    page qui n'en a pas (elle est neuve). Une vue prise par l'app sans avant ne compare rien."""
    out = []
    for v in lire_index(tache)["vues"]:
        avant, fin = v.get("avant"), (v["etats"] or [None])[-1]
        if fin and (avant["image"] != fin["image"] if avant else not v.get("prise")):
            out.append((v["nom"], v["vue"]["cible"]))
    return out


def lire_image(tache, fichier):
    """Les octets d'une image de cette tâche, ou None. Deux noms stricts : rien d'autre ne se lit par là."""
    if not reglages.NAME_RE.match(tache or "") or not FICHIER_RE.match(fichier or ""):
        return None
    try:
        with open(f"{reglages.CAPTURES}/{tache}/{fichier}", "rb") as f:
            return f.read()
    except OSError:
        return None


def ranger(ici, photo, **plus):
    """Écrit l'image et sa miniature, nommées par leur contenu, et rend leur entrée d'index."""
    nom = hashlib.sha256(photo["octets"]).hexdigest()[:16]
    for fichier, octets in ((f"{nom}.webp", photo["octets"]), (f"{nom}-mini.webp", photo["mini"])):
        with open(f"{ici}/{fichier}", "wb") as f:
            f.write(octets)
        os.chmod(f"{ici}/{fichier}", 0o644)
    return {"image": f"{nom}.webp", "mini": f"{nom}-mini.webp", "l": photo["l"], "h": photo["h"], **{k: v for k, v in plus.items() if v is not None}}
