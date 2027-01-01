"""Le profil qu'envoie un navigateur, refait clé par clé comme un relevé (lab/recevoir.py). Il n'en reste que des nombres entiers dans leurs
bornes, et des noms nettoyés (lab/noms.py). La page profilée n'est pas de confiance : elle ne peut mentir que sur ses propres chiffres."""

import re

from atboard.lab import metriques, noms, recevoir
from atboard.lab.arbre import Arbre
from atboard.lab.profils import CARTE, MEMOIRE, OCTETS, PROCESSEUR, PROJET, TEMPS, Piste

OCTETS_ENVOI = 1 << 20  # ce que laisse passer nginx à l'adresse de l'app (installation/nginx.conf ; un test compare)
NOEUDS_MAX, NOMS_MAX, PISTES_MAX = 5000, 2000, 24  # par passage
MICROSECONDES, APPELS = 3_600_000_000, 1_000_000_000
PILES_PAS = 10_000  # µs : celui que demande profileur.js

INTERVALLES = "ce que l'app nomme : atboardLab et performance.measure"
FIL = INTERVALLES + " ; occupé et au repos estimés par un battement toutes les 8 ms (docs/lab.md)"
NOMME, SANS_NOM = "Ce que l'app nomme", "l'app n'a rien nommé : `atboardLab.debut` et `fin`, ou `performance.measure` (docs/modules.md)"
CE_QUI_MANQUE = (  # (piste, ressource, titre, pourquoi elle manque d'ordinaire)
    ("fil", PROCESSEUR, "Fil principal", "l'app n'a rien nommé pendant le passage : `atboardLab.debut` et `fin`, ou `performance.measure` (docs/modules.md)"),
    ("piles", PROCESSEUR, "Fil principal, fonction par fonction", "le navigateur n'a rien rendu"),
    ("worker:", PROCESSEUR, "Workers", "aucun worker ne s'est annoncé : il charge `/__vue/lab/ouvrier.js`, ou envoie ses intervalles (docs/modules.md)"),
    ("gpu", CARTE, "Carte graphique", "aucun navigateur ne dit son usage à une page : l'app peut la chronométrer et envoyer ses intervalles (docs/modules.md)"),
    ("memoire", MEMOIRE, "Mémoire, vue du navigateur", "seuls Chrome et Edge la donnent"),
    ("memoire-app", MEMOIRE, "Mémoire, déclarée par l'app", "l'app n'en déclare aucun poste : `atboardLab.memoire` (docs/modules.md)"),
    ("projet:", PROJET, "Ce que le projet déclare", "l'app n'a envoyé aucune piste à elle : le réseau, le disque, une attente (docs/modules.md)"),
)  # fmt: skip
ABSENCES = {("piles", "navigateur"): "ce navigateur ne sait pas échantillonner les piles : Chrome et Edge seulement",
            ("piles", "en_tete"): "l'app ne l'autorise pas : il lui faut répondre avec l'en-tête `Document-Policy: js-profiling` (docs/lab.md)"}  # fmt: skip


MUETS = (noms.SONDE, noms.OCCUPE, noms.REPOS, noms.PETITS, noms.NON_ATTRIBUE)


def _entier(x, haut):
    return x if type(x) is int and 0 <= x <= haut else None


def _decrire(ident):
    """Les champs d'une `Piste` d'après son nom, ou None : ce n'est pas un nom de piste."""
    sorte, _, reste = ident.partition(":")
    nom = noms.nettoyer(reste, 30)
    if ident == "fil":
        return {"id": "fil", "titre": "Fil principal", "ressource": PROCESSEUR, "source": FIL}
    if ident == "piles":
        return {"id": "piles", "titre": "Fil principal, fonction par fonction", "ressource": PROCESSEUR, "source": "JS Self-Profiling : une pile toutes les 10 ms environ", "pas": PILES_PAS}
    if ident == "memoire":
        return {"id": ident, "titre": "Mémoire, vue du navigateur", "ressource": MEMOIRE, "source": "performance.memory, ou measureUserAgentSpecificMemory", "unite": OCTETS}
    if ident == "memoire-app":
        return {"id": ident, "titre": "Mémoire, déclarée par l'app", "ressource": MEMOIRE, "source": "déclarée par l'app, pas mesurée", "unite": OCTETS, "declare": True}
    if sorte == "worker" and nom:
        return {"id": f"worker:{nom}", "titre": f"Worker {nom}", "ressource": PROCESSEUR, "source": INTERVALLES}
    if sorte == "gpu" and (nom or ident == "gpu"):
        return {"id": f"gpu:{nom}" if nom else "gpu", "titre": f"Carte graphique, {nom}" if nom else "Carte graphique", "ressource": CARTE, "source": "chronométrée et déclarée par l'app", "declare": True}
    if not reste and re.fullmatch(r"[a-z][a-z0-9_-]{0,29}", ident):
        return {"id": f"projet:{ident}", "titre": ident.replace("_", " ").capitalize(), "ressource": PROJET, "source": "déclarée par l'app", "declare": True}
    return None


def _arbre(plat, table):
    """L'arbre d'une piste : [parent, nom, propre, appels, …], un parent avant ses enfants. ValueError si ce n'en est pas un."""
    if not isinstance(plat, list) or len(plat) % 4 or len(plat) > 4 * NOEUDS_MAX:
        raise ValueError("arbre illisible")
    a, vers = Arbre(), [0]
    for k in range(0, len(plat), 4):
        parent, nom, propre, appels = plat[k:k + 4]
        if _entier(parent, len(vers) - 1) is None or _entier(nom, len(table) - 1) is None:
            raise ValueError("arbre illisible")
        ici = a.enfant(vers[parent], table[nom])
        vers.append(ici)
        a.propre[ici] += _entier(propre, 1 << 44) or 0
        a.appels[ici] += _entier(appels, APPELS) or 0
    return a


def _noms(dits):
    if not isinstance(dits, list) or len(dits) > NOMS_MAX:
        raise ValueError("noms illisibles")
    faits = []
    for x in dits:
        nom, famille, ou, ligne = x if isinstance(x, list) and len(x) == 4 else ("", "", "", 0)
        faits.append(noms.fonction(nom, ou, ligne, famille))
    return faits


def parle(pistes):
    """L'app, ou les piles du navigateur, nomment-elles quelque chose dans ces pistes d'un profil [(identifiant, les noms de ses nœuds)] ? Ce que prend la
    sonde, le temps sans nom et la mémoire totale n'expliquent rien."""
    return any(n not in MUETS for ident, dits in pistes if ident != "memoire" for n in dits)


def occupation(piste, duree):
    """{occupe, libre, inconnu, nomme, sonde}, en ms, du fil principal d'après son arbre (`Piste`) ; None s'il ne le dit pas : une sonde d'avant."""
    a = piste.passages[0][0]
    sommes = {}
    for n, v in zip(a.noms[1:], a.propre[1:], strict=True):
        sommes[n.nom if n.nom in MUETS else ""] = sommes.get(n.nom if n.nom in MUETS else "", 0) + v
    if noms.OCCUPE not in sommes and noms.REPOS not in sommes:
        return None
    sonde, libre = sommes.get(noms.SONDE, 0), sommes.get(noms.REPOS, 0)
    nomme = sommes.get("", 0) + sommes.get(noms.PETITS, 0)
    pris = nomme + sonde + sommes.get(noms.OCCUPE, 0)
    return {cle: round(v / 1000) for cle, v in (("occupe", pris), ("libre", libre), ("inconnu", max(0, duree - pris - libre)), ("nomme", nomme), ("sonde", sonde))}


def refaire(envoi, protocole):
    """Ce que `profils.construire` attend de cet envoi, ou ValueError : il ne vaut pas un profil."""
    passages = envoi.get("passages") if isinstance(envoi, dict) else None
    if not isinstance(passages, list) or len(passages) != protocole["passages"] or not all(isinstance(p, dict) for p in passages):
        raise ValueError("il manque des passages")
    lus, decrites, ecartees = [], {}, 0
    for p in passages:
        duree, images = _entier(p.get("duree"), MICROSECONDES), _entier(p.get("images"), 10_000_000)
        if not duree:
            raise ValueError("un passage sans durée")
        table, siennes = _noms(p.get("noms")), {}
        for x in (p.get("pistes") if isinstance(p.get("pistes"), list) else [])[:PISTES_MAX]:
            ident = x.get("id") if isinstance(x, dict) else None
            quoi = _decrire(ident) if isinstance(ident, str) else None
            if not quoi or quoi["id"] in siennes:
                ecartees += 1
                continue
            decrites.setdefault(quoi["id"], quoi)
            siennes[quoi["id"]] = _arbre(x.get("arbre"), table)
        lus.append((siennes, duree, images))
    pistes, avertissements = [], []
    for ident, quoi in decrites.items():
        temps, trop, faits = quoi.get("unite", TEMPS) == TEMPS, 0, []
        for siennes, duree, images in lus:
            a = siennes.get(ident) or Arbre()
            trop += a.fermer(duree) if temps else 0
            faits.append((a, duree if temps else 0, images if temps else None))
        if trop > sum(d for _, d, _ in faits) // 1000:
            avertissements.append(f"{quoi['titre']} : les durées reçues dépassent le temps écoulé, elles se recouvrent ; les parts sont prises sur leur somme")
        if any(len(a.parents) > 1 for a, _, _ in faits):
            pistes.append(Piste(passages=faits, **quoi))
    if not pistes:
        raise ValueError("rien à montrer : l'app n'a rien nommé, et ce navigateur ne donne pas les piles (docs/modules.md, « Nommer ce qui prend du temps »)")
    rang = [x[0] for x in CE_QUI_MANQUE]
    pistes.sort(key=lambda x: (next(k for k, debut in enumerate(rang) if x.id == debut or debut.endswith(":") and x.id.startswith(debut) or x.id.startswith(debut + ":")), x.id))
    codes = passages[-1].get("absents") if isinstance(passages[-1].get("absents"), dict) else {}
    vues = [x.id for x in pistes]
    absents = [(r, titre, ABSENCES.get((ident, str(codes.get(ident))), raison)) for ident, r, titre, raison in CE_QUI_MANQUE if not any(v == ident or v.startswith(ident.rstrip(":") + ":") for v in vues)]
    if "fil" in vues and not parle([("fil", [n.nom for a, _, _ in next(x for x in pistes if x.id == "fil").passages for n in a.noms[1:]])]):
        absents.insert(0, (PROCESSEUR, NOMME, SANS_NOM))
    if codes.get("battement") == "bride":
        avertissements.append("cet appareil freine ses minuteurs (économie d'énergie) : ce que le fil principal avait de libre n'est pas connu")
    somme = lambda cle: sum(_entier(p.get(cle), 10 ** 9) or 0 for p in passages)  # noqa: E731
    if n := somme("chevauches"):
        avertissements.append(f"{n} intervalle{'s' if n > 1 else ''} se chevauche{'nt' if n > 1 else ''} sans s'emboîter : sans doute une attente, qui n'occupe pas le fil (docs/modules.md, la piste « attente »)")
    if n := somme("perdues"):
        avertissements.append(f"{n} intervalle{'s' if n > 1 else ''} de trop ou illisible{'s' if n > 1 else ''} : leur temps est dans « non attribué »")
    if n := somme("muets"):
        avertissements.append("un worker n'a pas rendu ce qu'il avait noté : il était occupé à la fin du passage")
    if ecartees:
        avertissements.append(f"{ecartees} piste{'s' if ecartees > 1 else ''} écartée{'s' if ecartees > 1 else ''} : nom refusé, ou donné deux fois")
    if "piles" in vues:
        avertissements.append("échantillonner les piles ralentit aussi l'app ; le navigateur ne dit pas de combien")
    couts = [c for p in passages if (c := metriques.nombre(p.get("cout"), 100)) is not None]
    return {"conditions": recevoir.conditions(envoi.get("conditions")), "pistes": pistes, "absents": absents, "avertissements": avertissements,
            "cout": {"valeur": round(metriques.mediane(couts), 3), "unite": "% du fil principal, pour noter les noms"} if couts else None}  # fmt: skip
