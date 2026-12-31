"""Le registre des livraisons : ce qu'Atboard sait de lui-même de chaque mise en production, hors du dépôt du projet (`reglages.LIVRAISONS`).

Une livraison est une opération, pas une tâche : un commit exact, un ou plusieurs composants, suivis un par un. Pour chacun : la version, le
commit réellement livré, l'heure, le résultat, le retour en arrière ; pour l'ensemble : qui a donné l'accord et ce qui a été contrôlé.

    preparation → accord (elle attend celui du propriétaire) → en_cours → reussie | echouee | retour (revenue en arrière)
    abandonnee : remplacée par une autre avant d'être partie ; partielle : une partie des composants seulement est livrée (`etat_de`)

`noter` est le seul geste : la page à la préparation et à l'accord, un agent par `atboard livraison noter` (commande.py), un module du projet par
la commande ou par cette fonction (docs/modules.md). Rien n'est « en cours » sans un accord. Ce qui se note sans preuve ne s'affirme pas : une
bascule qui échoue en route laisse un contenu incertain, jusqu'à ce qu'on dise ce qui tourne (`lignes`, croiser.py).

Un retour en arrière que le propriétaire demande depuis la page (retour.py) est une opération de plus, « genre » : « retour ». Son commit est celui qui
revient, son accord est à elle, et elle suit les mêmes états, à partir de « en cours »."""

import contextlib
import json
import os
import time

from atboard.livraison import annonces, contenu, journal
from atboard.livraison.etats import (  # ceux qui lisent une opération les prennent ici, avec le reste du registre
    ABANDONNEE, ACCORD, ATTENDENT, DECLARE, ECHOUEE, EN_COURS, ETATS, PAGE, PARTIELLE, PREPARATION, PRODUCTION, RETOUR, REUSSIE, attendent_l_accord, est_un_retour, etat_de, tache_de,
)  # fmt: skip
from atboard.socle import commun, depot, reglages

PREPAREE = "livraison.json"  # la dernière mise à jour préparée, telle que la page la montre (versions/livrer.py)
PROPRIETAIRE = "propriétaire"
GARDEES, FAITS, CONTROLES = 300, 60, 40  # les plus vieilles passent dans un second fichier, une par ligne : rien ne s'efface
SILENCE = 3600  # s : une bascule qui ne dit plus rien depuis ne se tient plus pour en route ; son programme a pu mourir avec la machine


# ── Le fichier ─────────────────────────────────────────────────────────────────────────────────


def lire():
    """Les opérations, la plus ancienne d'abord ; depuis la page, à appeler avant d'écrire quoi que ce soit. RuntimeError si le fichier est là et ne se lit pas : l'écrire par-dessus effacerait tout."""
    if not reglages.LIVRAISONS:
        return []
    try:
        with open(reglages.LIVRAISONS, encoding="utf-8") as f:
            ops = json.load(f)["livraisons"]
        if not all(isinstance(op["composants"], dict) and op["id"] for op in ops):
            raise ValueError("une livraison n'a pas la forme attendue")
        return ops
    except FileNotFoundError:
        return _d_avant()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(f"le registre des livraisons ne se lit pas ({reglages.LIVRAISONS}) : {type(exc).__name__}") from exc


def _d_avant():
    """Pas encore de registre : la dernière mise à jour préparée par une version d'avant s'y retrouve, sa tâche comprise."""
    fiche = commun.lire_json(f"{reglages.STATE}/{PREPAREE}")
    try:
        return [{**_neuve(fiche, fiche["t"]), "suite": fiche.get("suite") or {}}] if fiche else []
    except (KeyError, TypeError):
        return []


def toutes():
    """Les opérations, la dernière touchée d'abord ; vide, et le journal le dit, si le registre ne se lit pas."""
    try:
        return sorted(lire()[::-1], key=lambda op: -op["maj"])
    except RuntimeError as exc:
        commun.dire(str(exc))
        return []


@contextlib.contextmanager
def _changer():
    if not reglages.LIVRAISONS:
        raise RuntimeError("pas de registre des livraisons ici")
    dossier = os.path.dirname(reglages.LIVRAISONS)
    os.makedirs(dossier, exist_ok=True)
    with commun.verrou(dossier, ".livraisons"):
        ops = lire()
        yield ops
        if len(ops) > GARDEES:
            with open(reglages.LIVRAISONS.removesuffix(".json") + "-anciennes.jsonl", "a", encoding="utf-8") as f:
                f.writelines(json.dumps(op, ensure_ascii=False) + "\n" for op in ops[:-GARDEES])
        for op in ops:  # ce qui attend l'accord sans qu'une tâche d'agent pose la question : pr/decider.py le lit ici
            op["attend"] = (op.get("attend") or op["maj"]) if attendent_l_accord(op) and not tache_de(op) else None
        commun.ecrire_json(reglages.LIVRAISONS, {"livraisons": ops[-GARDEES:]})


# ── Lire une opération ─────────────────────────────────────────────────────────────────────────


def ident(commit, vu, retour=False):
    """Un retour en arrière a le sien : il ne se confond jamais avec la livraison de ce même commit, même à la même seconde."""
    return f"{commit[:12]}-{vu}{'-r' if retour else ''}"


def lignes(ops=None, identites=False):
    """Ce que le registre affirme de la production, comme un module dit ses `livraisons` : [{composant, version, livre, sha, date, registre}], la
    plus ancienne d'abord. `doute` : la dernière chose sue est un échec en route ; ce qui tourne n'est pas sûr. `identites` : avec
    celle de chacune, que la page ne montre qu'au propriétaire."""
    out = []
    for op in lire() if ops is None else ops:
        for nom, c in op["composants"].items():
            if c.get("depuis"):
                out.append({"composant": nom, "version": c.get("version") or "", "livre": c.get("livre"), "sha": c.get("sha") or "", "date": c["depuis"],
                            **({"retour": True} if est_un_retour(op) else {}), **({"identite": c.get("identite") or ""} if identites else {})})  # fmt: skip
            if c["etat"] == RETOUR:
                r = c["retour"]
                out.append({"composant": nom, "version": r.get("version") or "", "livre": r.get("vers"), "sha": r.get("sha") or "", "date": c["t"], "retour": True, **({"identite": r.get("identite") or ""} if identites else {})})
            elif c["etat"] == ECHOUEE and not c.get("intacte"):
                quoi = "le dernier retour en arrière" if est_un_retour(op) else "la dernière livraison"
                out.append({"composant": nom, "version": "", "livre": None, "sha": "", "date": c["t"], "doute": f"{quoi} a échoué en route : ce qui tourne n'est pas sûr"})
    return sorted(({**x, "registre": True} for x in out), key=lambda x: x["date"])


def sans_nouvelles(op):
    """Rien d'elle depuis une heure : ni une note, ni une ligne de son journal."""
    return time.time() - max(op["maj"], journal.ecrit_le(op["id"])) > SILENCE


def en_route(noms, retours=False):
    """La mise en production, ou le retour en arrière, qui tient en ce moment l'un de ces composants, ou None. `retours` : eux seuls."""
    return next((op for op in reversed(lire()) if (not retours or est_un_retour(op)) and any(op["composants"].get(n, {}).get("etat") == EN_COURS for n in noms) and not sans_nouvelles(op)), None)


def atteint(op, livre):
    """Ce commit, en production, dit-il que l'opération est arrivée ? Un retour en arrière remet un commit exact, et le module qui le mène regarde encore
    s'il répond : tant qu'il parle, lui seul le dit."""
    return livre == op["commit"] and sans_nouvelles(op) if est_un_retour(op) else depot.est_ancetre(op["commit"], livre)


# ── Noter ──────────────────────────────────────────────────────────────────────────────────────


def _mots(texte, n):
    return commun.court(" ".join(str(texte or "").split()), n)


def _entier(commit):
    """Ce commit en 40 caractères ; ValueError s'il n'est ni ici, ni sur GitHub : la page ne saurait pas le comparer."""
    if not isinstance(commit, str) or not reglages.SHA_RE.match(commit):
        raise ValueError(f"« {_mots(commit, 50)} » n'est pas un commit")
    if not depot.has_commit(commit):
        depot.brut("fetch", "-q", "origin", *([commit] if len(commit) == 40 else []), timeout=60, check=False)
    entier = depot.brut("rev-parse", "--verify", "-q", f"{commit}^{{commit}}", check=False).strip()
    if not entier:
        raise ValueError(f"le commit {commit} n'est ni ici, ni sur GitHub : pousse-le d'abord")
    return entier


def _trait(commit):
    """Le commit de main où l'historique dessine cette livraison : lui-même, ou le dernier qu'il en a pris."""
    return depot.brut("merge-base", commit, reglages.ORIGINE, check=False).strip()[:12] if commit else ""


def _controle(x):
    nom, ok, detail = (x.get("nom"), x.get("ok"), x.get("detail")) if isinstance(x, dict) else (*x, "")[:3]
    if not _mots(nom, 80) or not isinstance(ok, bool):
        raise ValueError("un contrôle a un nom, et oui ou non")
    return {"nom": _mots(nom, 80), "ok": ok, "detail": _mots(detail, 200)}


def _neuve(fiche, t):
    return {"id": ident(fiche["commit"], fiche["vu"]), "commit": fiche["commit"], "branche": fiche.get("branche"), "tout": fiche["tout"], "main": fiche["main"],
            "part": [{"numero": e["numero"], "titre": _mots(e["titre"], 120)} for e in fiche["part"][:60]], "production": fiche["production"],
            "composants": {nom: {"etat": PREPARATION, "t": t} for nom in composants_de(fiche)}, "controles": [], "suite": {}, "accord": None,
            "cree": t, "maj": t, "faits": [{"t": t, "etat": PREPARATION}]}  # fmt: skip


def ouvrir(fiche, accord=False):
    """L'opération d'une mise à jour que la page vient de préparer (versions/livrer.py) ; la même, reprise, n'en fait pas une seconde. Celles qui
    n'étaient pas parties sont remplacées. `accord` : le geste du propriétaire était déjà l'accord (`bascule=True`)."""
    maintenant = int(time.time())
    op = {**_neuve(fiche, maintenant), "accord": {"par": PROPRIETAIRE, "temoin": PAGE, "t": maintenant} if accord else None}
    with _changer() as ops:
        ops[:] = [x for x in ops if x["id"] != op["id"]]
        for x in ops:
            for c in x["composants"].values():
                if c["etat"] in (PREPARATION, ACCORD):
                    c.update(etat=ABANDONNEE, t=maintenant)
        ops.append(op)
    return op


def ouvrir_retour(nom, vers, production, vu):
    """Le retour en arrière que le propriétaire vient d'accorder : ce composant, seul, doit retrouver `vers` ({livre, version, date, identite}). Déjà « en
    cours », puisque ce geste est l'accord. Une bascule restée sans nouvelles s'arrête là : le retour prend la suite."""
    maintenant = int(time.time())
    op = {"id": ident(vers["livre"], vu, retour=True), "genre": RETOUR, "commit": vers["livre"], "vers": vers, "branche": None, "tout": None, "main": None, "part": [], "production": production, "suite": {"module": True},
          "composants": {nom: {"etat": EN_COURS, "t": maintenant, "version": vers["version"]}}, "controles": [], "accord": {"par": PROPRIETAIRE, "temoin": PAGE, "t": maintenant},
          "cree": maintenant, "maj": maintenant, "faits": [{"t": maintenant, "etat": EN_COURS, "composants": [nom], "temoin": PAGE, "accord": PROPRIETAIRE}]}  # fmt: skip
    with _changer() as ops:
        if any(x["id"] == op["id"] for x in ops):
            raise ValueError("ce retour en arrière est déjà parti")
        for x in ops:
            if (c := x["composants"].get(nom)) and c["etat"] == EN_COURS:
                c.update(etat=ECHOUEE, t=maintenant - 1, intacte=False, depuis=None, message="sans nouvelles, un retour en arrière a pris la suite")
                x.update(maj=maintenant, faits=[*x["faits"], {"t": maintenant, "etat": ECHOUEE, "composants": [nom], "temoin": PAGE}][-FAITS:])
        ops.append(op)
    return op


def composants_de(fiche):
    """Ceux qu'une mise à jour préparée doit atteindre ; une fiche d'une version d'avant n'en choisissait pas : tous."""
    return fiche.get("composants") or [x["composant"] for x in fiche["production"]]


def _changer_une(ident_, **faits):
    with _changer() as ops:
        for op in ops:
            if op["id"] == ident_:
                op.update(faits)


def confier(ident_, suite):
    """À qui la suite est passée : {tache}, {module, dit} ou {erreur}."""
    _changer_une(ident_, suite=suite)


def _trouver(ops, commit, composants):
    """L'opération dont on parle : la dernière de ce commit, qui vise l'un de ces composants. La reprendre après un échec n'en fait pas une autre."""
    return next((op for op in reversed(ops) if commit in (op["commit"], *(c.get("livre") for c in op["composants"].values())) and (not composants or set(composants) & set(op["composants"]))), None)


def _hors_page(ops, commit, composants, nouveau, maintenant):
    """Une livraison faite sans passer par la page : elle se note aussi. Un nom de composant jamais vu est peut-être une faute de frappe."""
    if not composants:
        raise ValueError("cette livraison ne vient pas de la page : dis de quel composant il s'agit (--composant)")
    connus = {n for op in ops for n in (*op["composants"], *(x["composant"] for x in op.get("production") or ()))}
    if connus and not nouveau and (inconnus := [n for n in composants if n not in connus]):
        raise ValueError(f"composant inconnu : {', '.join(inconnus)} (connus : {', '.join(sorted(connus))}) ; --nouveau s'il l'est vraiment")
    op = {"id": ident(commit, maintenant), "commit": commit, "branche": None, "tout": None, "main": None, "part": [], "production": [], "hors_page": True, "suite": {},
          "composants": {n: {"etat": PREPARATION, "t": maintenant} for n in composants}, "controles": [], "accord": None, "cree": maintenant, "maj": maintenant, "faits": []}  # fmt: skip
    ops.append(op)
    return op


def _vises(op, etat, composants):
    """Les composants dont on parle. Dire ce qui tourne se fait nommément dès qu'il y en a plusieurs : une moitié livrée n'est pas le tout."""
    if inconnus := [n for n in composants if n not in op["composants"]]:
        raise ValueError(f"« {', '.join(inconnus)} » n'est pas de cette livraison ({', '.join(op['composants'])})")
    if composants:
        return composants
    if etat in (REUSSIE, RETOUR):
        possibles = [n for n, c in op["composants"].items() if etat == RETOUR or c["etat"] != REUSSIE]
        if len(op["composants"]) > 1:
            raise ValueError(f"cette livraison a plusieurs composants : dis lesquels ({', '.join('--composant ' + n for n in op['composants'])})")
        return possibles or list(op["composants"])
    en_route = [n for n, c in op["composants"].items() if c["etat"] == EN_COURS] if etat == ECHOUEE else []
    return en_route or [n for n, c in op["composants"].items() if c["etat"] != REUSSIE] or list(op["composants"])


def _avant(ops, op, nom):
    """{version, livre} de ce qui tournait avant cette opération, si on le sait : ce que la page a vu en la préparant, sinon le registre."""
    vu = next((x for x in op.get("production") or () if x["composant"] == nom), None)
    return vu or next((x for x in reversed(lignes([x for x in ops if x is not op])) if x["composant"] == nom and x["livre"]), {})


def noter(commit, etat, composants=(), version="", livre="", vers="", controles=(), accord="", message="", intacte=False, quand=None, nouveau=False, temoin=DECLARE, ident_="", identite=""):
    """Dit où en est la livraison de ce commit, et rend l'opération. ValueError si ce n'est pas sûr, ou pas permis : rien n'est alors écrit.

    composants    les siens, ou une partie : obligatoires pour « reussie » et « retour » s'il y en a plusieurs
    livre         le commit réellement en production, si ce n'est pas celui qui était préparé
    vers          « retour » : le commit qui tourne de nouveau ; à défaut, celui d'avant cette livraison
    version       celle qui tourne maintenant
    controles     [(nom, vrai ou faux, détail)] ; le même nom, redit, remplace le précédent
    accord        qui l'a donné : obligatoire pour « en_cours », sauf s'il est déjà noté
    intacte       « echouee » : la production n'a pas bougé ; sûr de soi-même si la bascule n'avait pas commencé
    quand         son heure, en secondes, si ce n'est pas maintenant
    ident_        l'opération, si on la connaît ; sinon la dernière de ce commit
    identite      « reussie » ou « retour » : ce qui tourne pour de bon, tel que le projet le reconnaît (l'empreinte d'une image, par exemple)"""
    etat, composants = str(etat).replace("-", "_"), list(dict.fromkeys(_mots(n, 60) for n in composants))
    if etat not in ETATS or not all(composants):
        raise ValueError(f"état inconnu : {', '.join(ETATS)}" if etat not in ETATS else "un composant a un nom")
    if (identite := _mots(identite, 200)) and etat not in (REUSSIE, RETOUR):
        raise ValueError("l'identité de ce qui tourne se note avec « reussie » ou « retour »")
    maintenant = int(time.time())
    t = maintenant if quand is None else int(quand)
    if t > maintenant + 60:
        raise ValueError("cette heure n'est pas encore passée")
    commit, controles = _entier(commit), [_controle(x) for x in controles]
    livre, vers = _entier(livre) if livre else commit, _entier(vers) if vers else ""
    with _changer() as ops:
        op = next((x for x in ops if x["id"] == ident_), None) or _trouver(ops, commit, composants) or _hors_page(ops, commit, composants, nouveau, maintenant)
        noms, message = _vises(op, etat, composants), _mots(message, 500)
        siens = [op["composants"][n] for n in noms]
        neufs = [n for n, c in zip(noms, siens) if c["etat"] != etat or etat != REUSSIE]  # redire une réussite, avec un contrôle de plus, n'en fait pas deux
        if est_un_retour(op) and etat in (PREPARATION, ACCORD):
            raise ValueError("un retour en arrière a déjà son accord : il est « en-cours », puis « reussie » ou « echouee »")
        if etat in ATTENDENT and any(c["etat"] == ABANDONNEE for c in siens):
            raise ValueError("cette mise à jour a été remplacée depuis : elle est à préparer de nouveau depuis la page")
        if etat == ABANDONNEE and any(c["etat"] not in (*ATTENDENT, ABANDONNEE) for c in siens):
            raise ValueError("cette livraison est déjà finie")
        if etat == ACCORD:  # elle l'attend : celui d'avant ne vaut pas pour ce qui reste
            op["accord"] = None
        elif accord:
            op["accord"] = {"par": _mots(accord, 80), "temoin": temoin, "t": t}
        if etat == EN_COURS and (not op["accord"] or not accord and any(c["etat"] in (REUSSIE, ECHOUEE, RETOUR) for c in siens)):
            raise ValueError("aucun accord n'est noté pour cette bascule : demande-le au propriétaire, puis dis qui l'a donné (--accord)")
        for nom, c in zip(noms, siens):
            commencee = c["etat"] not in (PREPARATION, ACCORD, ABANDONNEE)
            c.update(etat=etat, t=t, message=message)
            if etat == REUSSIE:
                identite_ = identite or (c.get("identite") if c.get("livre") == livre else "") or ""  # redire une réussite ne l'efface pas
                c.update(version=_mots(version, 60) or c.get("version") or "", livre=livre, sha=_trait(livre), depuis=t, retour=None, identite=identite_)
            elif etat == ECHOUEE:
                c["intacte"] = bool(intacte) or not commencee
                c["depuis"] = c.get("depuis") if c["intacte"] and not est_un_retour(op) else None  # déjà livrée une fois, elle tourne encore
            elif etat == RETOUR:
                avant = _avant(ops, op, nom)
                retrouve = vers or avant.get("livre")
                c["retour"] = {"vers": retrouve, "sha": _trait(retrouve), "version": _mots(version, 60) or ("" if vers and vers != avant.get("livre") else avant.get("version") or ""), "identite": identite}
        for x in controles:
            x.update({"t": t, "composants": noms})
            op["controles"] = [*(y for y in op["controles"] if (y["nom"], y["composants"]) != (x["nom"], noms)), x][-CONTROLES:]
        op["maj"] = maintenant
        op["faits"] = [*op["faits"], {"t": t, "etat": etat, "composants": noms, "temoin": temoin, **({"message": message} if message else {}),
                                      **({"accord": op["accord"]["par"]} if op["accord"] and etat == EN_COURS else {})}][-FAITS:]  # fmt: skip
    if etat == ACCORD:  # ce que dira la demande d'accord : lu ici, GitHub compris, hors du verrou
        op["reserves"] = annonces.reserves(op, etat)
        _changer_une(op["id"], reserves=op["reserves"])
    annonces.dire(op, etat, neufs, message, maintenant - t)
    return op


def constater(livraisons):
    """Une livraison qu'on attend et que le projet dit faite l'est : sa production porte maintenant ce commit. `livraisons` : ce que dit le
    projet, sans le registre."""
    attendues = [op for op in toutes() if etat_de(op) in (*ATTENDENT, PARTIELLE)]
    dernieres = contenu.dernieres(livraisons) if attendues else {}
    for op in attendues:
        avant = {x["composant"]: x.get("livre") for x in op.get("production") or ()}
        for nom, c in op["composants"].items():
            if c["etat"] not in ATTENDENT or nom not in dernieres or nom not in avant:
                continue
            livre = contenu.reel(dernieres[nom])
            if livre and livre != avant[nom] and atteint(op, livre):
                noter(op["commit"], REUSSIE, [nom], version=dernieres[nom].get("version"), livre=livre, quand=min(dernieres[nom]["date"], time.time()), temoin=PRODUCTION, ident_=op["id"])


def garder(ident_, reste):
    """Pourquoi la tâche de cette livraison n'est pas rangée : {pourquoi, geste} ; None : rien ne la retient."""
    _changer_une(ident_, reste=reste)


def ranger(ident_):
    """La tâche de cette livraison est partie : il n'y a plus rien à en ranger."""
    _changer_une(ident_, rangee=int(time.time()), reste=None)
