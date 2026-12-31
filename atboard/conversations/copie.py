"""La copie durable de ce qui s'est dit dans une tâche, tous agents confondus : `<reglages.CONTEXTES>/<tâche>/echanges.jsonl`.

Les journaux d'où elle vient sont à chaque programme : un par conversation, rangés par compte, et Claude Code efface les siens au bout de
quelques semaines. La copie ne garde que les paroles : les messages du propriétaire, ceux de l'agent, les réponses aux questions, la mission
et la conclusion de chaque sous-agent ; jamais le fil de celui-ci, une action ni ce qu'un outil a rendu. Un fait par ligne, tel que le journal
le dit (transcription.py) : elle se relit donc par fil.py, comme lui.

Elle s'allonge quand on en a besoin (la page, un changement d'agent), quand le worktree s'en va, et chaque nuit au ménage. Lisible de son
seul propriétaire (0700, 0600) : une conversation peut porter ce que personne d'autre ne doit lire."""

import json
import os

from atboard.conversations import fil, sous_agents, transcription
from atboard.socle import cache, commun, reglages

PAROLES = ("moi", "agent", "reponse", "note", "compaction", "delegue", "sous_agent")
MESSAGE = 20_000  # caractères d'un message ; au-delà, son début et sa fin
TACHE, RESTE = 2 << 20, 3 << 19  # octets d'une tâche ; ce qu'on en garde quand elle les dépasse : sa première demande et le plus récent
RETIRES = "retires"  # l'identifiant de la note qui dit ce qui manque


def dossier(nom):
    """Ce qui reste d'une tâche ; None : rien ne se garde ici (les tests), ou ce n'est pas un nom de tâche."""
    return f"{reglages.CONTEXTES}/{nom}" if reglages.CONTEXTES and nom and nom == os.path.basename(nom) and not nom.startswith(".") else None


def ouvrir(nom):
    """Le même, créé pour son seul propriétaire."""
    ici = dossier(nom)
    for chemin in (reglages.CONTEXTES, ici):
        os.makedirs(chemin, mode=0o700, exist_ok=True)
    return ici


def _neufs(fichier, lu):
    """(les paroles écrites dans ce journal après l'octet `lu`, où cette lecture s'arrête)."""
    paroles = []
    with open(fichier, "rb") as f:
        f.seek(lu)
        while lignes := f.readlines(transcription.BLOC):
            entieres = lignes if lignes[-1].endswith(b"\n") else lignes[:-1]  # la dernière s'écrit encore : la prochaine fois
            paroles += [x for x in transcription.lire_faits(b"".join(entieres)) if x[0] in PAROLES]
            lu += sum(map(len, entieres))
            if len(entieres) < len(lignes):
                break
    return paroles, lu


def _coupe(fait):
    genre, t, ident, *reste = fait
    court = lambda x: f"{x[: MESSAGE // 2]}\n[…]\n{x[-MESSAGE // 2 :]}" if isinstance(x, str) and len(x) > MESSAGE else x  # noqa: E731
    if genre == "sous_agent":  # ses actions sont de son fil
        return [genre, t, ident, reste[0], {k: court(v) for k, v in reste[1].items() if k != "actions"}]
    return [genre, t, ident, *map(court, reste)]


def _lire(ici):
    """[(compte, fait)], dans l'ordre où ils ont été copiés ; une ligne illisible est passée."""
    lus = []
    try:
        with open(f"{ici}/echanges.jsonl", encoding="utf-8", errors="replace") as f:
            for ligne in f:
                try:
                    x = json.loads(ligne)
                    if x["fait"][0] in PAROLES and isinstance(x["fait"][1], (int, float)):
                        lus.append((x.get("compte"), x["fait"]))
                except (ValueError, KeyError, TypeError, IndexError):
                    continue
    except OSError:
        pass
    return lus


def _ligne(compte, fait):
    return json.dumps({"compte": compte, "fait": fait}, ensure_ascii=False, separators=(",", ":")) + "\n"


def _raccourcir(ici):
    """Trop longue, elle garde la première demande et le plus récent, et dit ce qui manque."""
    tout = sorted((x for x in _lire(ici) if x[1][2] != RETIRES), key=lambda x: x[1][1])
    if not tout:
        return commun.ecrire(f"{ici}/echanges.jsonl", "", 0o600)
    premier = next((k for k, x in enumerate(tout) if x[1][0] == "moi"), 0)
    place, garde = RESTE - len(_ligne(*tout[premier]).encode()), []
    for x in reversed(tout[premier + 1 :]):
        place -= len(_ligne(*x).encode())
        if place < 0:
            break
        garde.insert(0, x)
    if garde:
        garde.insert(0, (tout[premier][0], ["note", garde[0][1][1], RETIRES, "Des échanges plus anciens ne sont plus gardés"]))
    commun.ecrire(f"{ici}/echanges.jsonl", "".join(_ligne(*x) for x in [tout[premier], *garde]), 0o600)


def garder(chemin, sauf=None):
    """Ajoute à la copie ce que les journaux de ce worktree ont de neuf ; `sauf` : celui-là, qu'on lit directement."""
    nom = os.path.basename(chemin.rstrip("/"))
    if not dossier(nom):
        return
    journaux = {f"{compte}/{os.path.basename(f)}": (compte, f, taille) for _, taille, compte, f in transcription.journaux(chemin) if f != sauf}
    if all(commun.lire_json(f"{dossier(nom)}/lus.json").get(k) == taille for k, (_, _, taille) in journaux.items()):
        return
    ici = ouvrir(nom)
    with commun.verrou(ici):
        lus, connus, lignes = commun.lire_json(f"{ici}/lus.json"), {fait[2] for _, fait in _lire(ici)}, []
        for cle, (compte, fichier, taille) in journaux.items():
            depuis = lus.get(cle) or 0
            paroles, lus[cle] = _neufs(fichier, depuis if depuis <= taille else 0)  # plus court qu'avant : réécrit, on relit tout
            for fait in [*paroles, *sous_agents.conclusions(fichier)]:
                # Une conversation reprise peut recopier la précédente dans son journal : les mêmes identifiants. Ceux d'un même message
                # en plusieurs blocs diffèrent.
                if fait[2] not in connus:
                    connus.add(fait[2])
                    lignes.append(_ligne(compte, _coupe(fait)))
        with open(os.open(f"{ici}/echanges.jsonl", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a", encoding="utf-8") as f:
            f.writelines(lignes)
        if os.path.getsize(f"{ici}/echanges.jsonl") > TACHE:
            _raccourcir(ici)
        commun.ecrire_json(f"{ici}/lus.json", lus, mode=0o600)  # après : coupé ici, le prochain passage relit, sans rien doubler


_CONCLUSIONS = cache.Recents()  # {tâche: (date de sa copie, {identifiant de l'action: conclusion})}


def conclusions(nom):
    """Celles des sous-agents de cette tâche : Claude Code efface leurs fichiers bien avant la conversation qui les a lancés."""
    try:
        date = os.stat(f"{dossier(nom)}/echanges.jsonl").st_mtime_ns if dossier(nom) else None
    except OSError:
        date = None
    if date and _CONCLUSIONS.get(nom, (None,))[0] != date:
        _CONCLUSIONS[nom] = (date, {fait[3]: fait[4]["resultat"] for _, fait in _lire(dossier(nom)) if fait[0] == "sous_agent" and fait[4].get("resultat")})
    return _CONCLUSIONS[nom][1] if date else {}


def messages(nom):
    """Toute la copie, du plus ancien au plus récent, sous la forme de fil.messages ; `compte` : qui portait la conversation."""
    lus = _lire(dossier(nom)) if dossier(nom) else []
    comptes, faits = {fait[2]: compte for compte, fait in lus}, [fait for _, fait in lus]
    vus = sous_agents.poser(fil.messages(faits)[0], sous_agents.tels_quels(sous_agents.dits(faits)))
    return [{**{k: v for k, v in m.items() if k != "faites"}, "actions": 0, "compte": comptes.get(m["id"])} for m in vus]


def precedents(chemin, courant, montres, combien):
    """(au plus `combien` messages d'avant ceux-là, en reste-t-il ?) : ce qu'ont dit les agents d'avant celui du journal `courant`."""
    try:
        garder(chemin, courant)
    except OSError as exc:  # l'état ne s'écrit pas : la conversation en cours se montre quand même
        commun.dire(f"copie des échanges : {type(exc).__name__}")
    ici, debut = {m["id"] for m in montres}, montres[0]["t"] if montres else float("inf")
    avant = [m for m in messages(os.path.basename(chemin.rstrip("/"))) if m["id"] not in ici and m["t"] <= debut]
    return avant[-combien:], len(avant) > combien


def page(nom, avant=None, limite=80):
    """(les `limite` messages qui précèdent celui-là, ou les derniers, en reste-t-il ?) ; ([], False) s'il n'y est pas."""
    tous, fin = messages(nom), None
    if avant:
        fin = next((k for k, m in enumerate(tous) if m["id"] == avant), None)
        if fin is None:  # le bloc d'un message plus long, ou un message que la copie a perdu : par son heure
            t = next((fait[1] for _, fait in _lire(dossier(nom)) if fait[2] == avant), 0) if tous else 0
            fin = sum(m["t"] <= t for m in tous)
    fin = len(tous) if fin is None else fin
    return tous[max(0, fin - limite) : fin], fin > limite
