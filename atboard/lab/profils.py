"""Les profils : où part ce que consomme le logiciel. Un fichier chacun, à part des relevés (docs/lab.md, « Où part le temps, au terminal »).

Un profil ralentit ce qu'il regarde : ses chiffres disent des parts, pas une vitesse. Il n'entre donc jamais dans les relevés, et une version
de l'outil qui ne le connaît pas ne le voit pas. `v` est le numéro de son format."""

import contextlib
import os
import typing

from atboard.lab import arbre, cibles, releves
from atboard.lab.noms import REPOS, Nom
from atboard.socle import commun

VERSION = 1
GARDES = 40  # les derniers gardés : un profil pèse cent fois un relevé
NOEUDS, NOMS = 20_000, 6_000  # par piste ; par profil
PROCESSEUR, CARTE, MEMOIRE, PROJET = RESSOURCES = ("processeur", "carte_graphique", "memoire", "projet")
TITRES = {PROCESSEUR: "Processeur", CARTE: "Carte graphique", MEMOIRE: "Mémoire", PROJET: "Ce que le projet déclare"}
TEMPS, OCTETS, ECHANTILLONS = "µs", "octets", "échantillons"  # le dernier : des piles comptées, dont l'outil n'a pas dit la durée
RESUME = ".resume"  # à côté de chaque profil, ce qu'en dit une liste
IMPORT = "import"  # la cible et le scénario d'un profil enregistré ailleurs sans qu'on dise de quoi


class Piste(typing.NamedTuple):
    """UN fil d'exécution, UNE carte graphique, UNE mémoire : rien ne s'additionne d'une piste à l'autre."""

    id: str
    titre: str
    ressource: str
    source: str  # d'où viennent ces chiffres, en clair
    passages: list  # [(Arbre, durée, images ou None)] : la durée est le temps écoulé, en µs ; pour la mémoire, zéro
    unite: str = TEMPS
    declare: bool = False  # ce que dit l'app, que rien ici n'a mesuré
    pas: int = 0  # µs entre deux échantillons ; 0 : des durées, pas des échantillons
    cumule: bool = False  # plusieurs fils réunis : leur somme n'est pas du temps écoulé


FILS = 12  # au plus, une piste chacun ; les autres se réunissent


def des_fils(fils):
    """Les pistes de ces fils, le plus occupé en tête : [Piste]. Au-delà de `FILS`, les autres n'en font qu'une, qui ne se lit pas comme du temps écoulé."""
    occupe = lambda p: sum(sum(a.propre[1:]) - sum(v for v, n in zip(a.propre[1:], a.noms[1:], strict=True) if n.nom == REPOS) for a, _, _ in p.passages)  # noqa: E731
    fils = sorted((p for p in fils if any(len(a.parents) > 1 for a, _, _ in p.passages)), key=lambda p: (-occupe(p), p.id))
    if len(fils) <= FILS:
        return fils
    autres, reunis = fils[FILS - 1:], []
    for k in range(len(autres[0].passages)):
        tous = arbre.Arbre()
        for p in autres:
            a, vers = p.passages[k][0], [0]
            for x in range(1, len(a.parents)):
                vers.append(tous.enfant(vers[a.parents[x]], a.noms[x]))
                if a.noms[x].nom != REPOS:
                    tous.propre[vers[x]] += a.propre[x]
                    tous.appels[vers[x]] += a.appels[x]
        reunis.append((tous, autres[0].passages[k][1], None))
    return [*fils[:FILS - 1], autres[0]._replace(id="fils:autres", titre=f"Les {len(autres)} autres fils, réunis", passages=reunis, cumule=True)]


def dossier():
    ici = releves.dossier() + "/profils"
    os.makedirs(ici, exist_ok=True)
    return ici


def _chemin(ident):
    return f"{dossier()}/{ident}.json"


def _table(arbres):
    """{nom: son numéro} des `NOMS` noms qui pèsent le plus, tous arbres confondus. Les autres se confondent : leur temps reste compté."""
    poids = {}
    for dit in arbres:
        sommes = arbre.totaux(dit["parents"], [sum(x) for x in zip(*dit["propre"], strict=True)])
        for n, v in zip(dit["noms"][1:], sommes[1:], strict=True):
            poids[n] = max(poids.get(n, 0), v / (sommes[0] or 1))
    if len(poids) > NOMS:
        gardes = set(sorted(poids, key=lambda n: (-poids[n], n))[:NOMS - 1]) | {arbre.PETIT}
        poids = [n for n in poids if n in gardes] + [arbre.PETIT]
    return {n: k for k, n in enumerate(dict.fromkeys(poids))}


def _piste(p, dit, reunis, table):
    """Une piste telle qu'elle s'écrit. Les noms sont des numéros dans la table du profil."""
    numeros = [-1] + [table[n] if n in table else table[arbre.PETIT] for n in dit["noms"][1:]]
    images = [i for _, _, i in p.passages]
    return {
        "id": p.id, "titre": p.titre, "ressource": p.ressource, "source": p.source, "unite": p.unite, "declare": p.declare, "pas": p.pas, "cumule": p.cumule,
        "durees": [int(d) for _, d, _ in p.passages], "images": images if all(images) else None, "reunis": reunis,
        "parents": dit["parents"], "noms": numeros, "propre": dit["propre"], "appels": dit["appels"] if any(dit["appels"]) else None,
    }  # fmt: skip


def construire(cible, scenario, protocole, *, pistes, absents, conditions, quand, empreinte="", genre="", version=None, note="", avertissements=(), cout=None, origine="mesure"):
    """Le profil, prêt à ranger. `cible`, `scenario` : leurs noms. `absents` : [(ressource, titre, raison)] de ce que rien n'a donné."""
    limite = max(1000, NOEUDS if len(pistes) < 3 else 2 * NOEUDS // len(pistes))
    bornes = [arbre.borner(arbre.reunir([a for a, _, _ in p.passages]), limite) for p in pistes]
    table = _table([dit for dit, _ in bornes])
    faites = [_piste(p, *borne, table) for p, borne in zip(pistes, bornes, strict=True)]
    if reunis := sum(p["reunis"] for p in faites):
        avertissements = [*avertissements, f"{reunis} postes trop petits pour être gardés un par un sont réunis : leur temps reste compté"]
    return {
        "v": VERSION, "id": releves.neuf(quand), "t": int(quand), "origine": origine,
        "cible": cible, "genre": genre, "scenario": scenario, "empreinte": empreinte, "etiquette": releves.etiquette(note),
        "version": {"commit": None, "modifie": False, "vue": "", **(version or {})},
        "protocole": protocole, "conditions": conditions, "avertissements": list(avertissements), "cout": cout,
        "noms": [list(n) for n in table], "pistes": faites, "absents": [{"ressource": r, "titre": t, "raison": raison} for r, t, raison in absents],
    }  # fmt: skip


def ranger(profil):
    commun.ecrire_json(_chemin(profil["id"]), profil, indent=None, mode=0o600)
    commun.ecrire_json(_chemin(profil["id"] + RESUME), resume(profil), mode=0o600)
    for ancien in _identifiants()[GARDES:]:
        effacer(ancien)
    return profil


def effacer(ident):
    if releves.ID_RE.match(ident):
        for nom in (ident, ident + RESUME):
            with contextlib.suppress(FileNotFoundError):
                os.unlink(_chemin(nom))


def _identifiants():
    """Le plus récent en tête. Un identifiant finit au hasard : dans la même seconde, l'heure du fichier départage."""
    vus = [e for e in os.scandir(dossier()) if e.name.endswith(".json") and releves.ID_RE.match(e.name[:-5])]
    return [e.name[:-5] for e in sorted(vus, key=lambda e: (e.name[:15], e.stat().st_mtime_ns), reverse=True)]


def combien():
    return len(_identifiants())


def lire(ident):
    """Ce profil, ou None : inconnu, illisible, ou d'un format que ce code ne connaît pas."""
    dit = commun.lire_json(_chemin(ident)) if releves.ID_RE.match(ident or "") else {}
    return dit if dit.get("v") == VERSION else None


def resume(profil):
    """Un profil dans une liste : ce qu'il est, sans ses arbres."""
    return {**{k: profil[k] for k in ("v", "id", "t", "origine", "cible", "genre", "scenario", "etiquette", "version", "protocole")}, "nom": profil["conditions"].get("nom"), "cle": releves.cle(profil),
            "pistes": [p["titre"] for p in profil["pistes"]]}  # fmt: skip


def liste(cible="", scenario="", combien=GARDES):
    """Les profils, le plus récent en tête, sans leurs arbres : la page redemande cette liste, elle ne relit pas chaque arbre."""
    vus = (p for ident in _identifiants() if (p := commun.lire_json(_chemin(ident + RESUME))).get("v") == VERSION)
    return [p for p in vus if (not cible or p["cible"] == cible) and (not scenario or p["scenario"] == scenario)][:combien]


def trouver(dit, contre=None):
    """Le profil que nomme ce mot : son identifiant (ou son début), « dernier », ou « precedent » : celui d'avant `contre`, même cible, même
    scénario, même appareil. RuntimeError sinon."""
    idents = _identifiants()
    if dit == "dernier":
        idents = idents[:1]
    elif dit == "precedent":
        idents = [next((p["id"] for p in liste() if contre and p["id"] in idents[idents.index(contre["id"]) + 1:] and p["cle"] == releves.cle(contre)), "")]
    else:
        idents = [x for x in idents if dit and x.startswith(dit)]
    if len(idents) != 1 or not (p := lire(idents[0])):
        raise RuntimeError("aucun profil pour l'instant" if dit == "dernier" else "pas de profil d'avant : même cible, même scénario, même appareil" if dit == "precedent"
                           else f"profil {'ambigu' if len(idents) > 1 else 'inconnu'} : {str(dit)[:40]!r}")  # fmt: skip
    return p


def nom_de(profil, numero):
    return Nom(*profil["noms"][numero])


def en_clair(profil):
    """Une ligne : ce qui a été regardé, comment, quand."""
    if profil["origine"] == "mesure":
        return releves.en_clair(profil)
    connue = cibles.toutes().get(profil["cible"])
    return " · ".join(x for x in (connue.titre if connue else "Profil importé", profil["conditions"].get("nom") or "", profil["etiquette"]) if x)
