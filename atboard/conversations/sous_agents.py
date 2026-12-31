"""Les sous-agents d'une conversation : qui travaille, à quoi, ce qu'il en est sorti. La même description quel que soit le programme
(moteurs/faits.py, `SousAgent`) ; ce qu'il ne dit pas manque, et rien ne se devine.

- Claude Code range, à côté du journal d'une conversation, une fiche et un journal par sous-agent. La fiche porte `finished` quand il a
  rendu son rapport, `stoppedByUser` quand on l'a arrêté (relevé en direct sur Claude Code 2.1.353). Sans l'un ni l'autre, il travaille, sauf si
  sa session s'est fermée entre-temps : rien ne le note alors, d'où `depuis`, le départ de la session en cours. Son rapport se lit dans son
  journal à lui : l'annonce de sa fin n'en porte qu'un mot. Il efface ces fichiers bien avant la conversation (deux jours, relevé le
  31/12/2026) : restent alors cette annonce, et la conclusion que la copie durable a gardée (copie.py).
- Les autres : ce que leur connecteur a écrit dans le journal de l'outil ; et, tant qu'il travaille, le journal que Codex tient de chacun."""

import contextlib
import json
import os
import re

from atboard.conversations import contenu, transcription
from atboard.moteurs import codex, faits as moteur
from atboard.socle import cache, commun, comptes, connecteurs

IDENT = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
QUEUE = 1 << 20  # de quoi trouver ses dernières actions
ACTIONS = 3
CONCLUSION = 700  # caractères de ce qui se relit en entier d'un geste ; le reste (la copie) n'est pas coupé
JOURNAUX = {connecteurs.CHATGPT: codex}  # les programmes qui tiennent un journal par sous-agent : `sous_agent`, `echanges`
_DEBUTS = cache.Recents(1000)  # {journal: heure de sa consigne}
_LUS = cache.Recents(1000)  # {journal: (date, ce que dit sa fin)}


# ── Ceux de Claude Code ───────────────────────────────────────────────────────────────────────


def _fiches(journal):
    """[(identifiant, fiche, journal, dernier mouvement)], du plus récent au plus ancien."""
    dossier, out = f"{journal.removesuffix('.jsonl')}/subagents", []
    with contextlib.suppress(OSError):
        for e in os.scandir(dossier):
            if e.name.startswith("agent-") and e.name.endswith(".meta.json"):
                ident = e.name[6:-10]
                fichier = f"{dossier}/agent-{ident}.jsonl"
                with contextlib.suppress(OSError):  # sa fiche peut naître avant son journal
                    out.append((ident, commun.lire_json(e.path), fichier, os.path.getmtime(fichier)))
    return sorted(out, key=lambda x: -x[3])


def _etat(fiche, bouge, depuis):
    if fiche.get("finished"):
        return "fini"
    return "arrete" if fiche.get("stoppedByUser") or depuis is None or bouge < depuis else "travaille"


def en_cours(journal, depuis):
    """Les identifiants de ceux qui travaillent. `depuis` : le départ de la session, None si elle est fermée."""
    return [ident for ident, fiche, _, bouge in _fiches(journal) if _etat(fiche, bouge, depuis) == "travaille"]


def _montrer(ident, fiche, fichier, bouge, etat):
    fin, debut = _fin(fichier, bouge), _debut(fichier)
    return {"id": ident, "nom": commun.court(str(fiche.get("description") or ""), 300), "type": str(fiche.get("agentType") or ""), "etat": etat, "t": debut,
            "actions": fin["actions"], "jetons": fin["jetons"], "ouvre": True,
            **({"resultat": fin["dernier"], "duree": max(0, int(fin["t"] - debut)) if debut else 0} if etat == "fini" else {})}  # fmt: skip


def _debut(fichier):
    """L'heure de sa consigne : avant elle, son journal recopie des messages de la conversation, à leur heure à eux."""
    if fichier not in _DEBUTS:
        with contextlib.suppress(OSError), open(fichier, "rb") as f:
            for ligne in f.readlines(transcription.BLOC):
                with contextlib.suppress(ValueError, AttributeError):
                    if b'"user"' in ligne and (e := json.loads(ligne)).get("type") == "user":
                        _DEBUTS[fichier] = commun.epoch(e.get("timestamp")) or 0
                        break
    return _DEBUTS.get(fichier) or 0


def _fin(fichier, bouge):
    """Ce que dit la fin de son journal : ses dernières actions, son dernier message, l'heure de l'un ou l'autre, ses jetons."""
    garde = _LUS.get(fichier)
    if garde and garde[0] == bouge:
        return garde[1]
    try:
        faits, _ = transcription.remonter(fichier, os.path.getsize(fichier), lambda x: sum(f[0] == "outil" for f in x) >= ACTIONS and any(f[0] == "agent" for f in x), QUEUE, True)
    except OSError:
        return {"actions": [], "dernier": "", "t": 0, "jetons": 0}
    dits = [f for f in faits if f[0] in ("outil", "agent")]
    lu = {"actions": [f[3] for f in dits if f[0] == "outil"][-ACTIONS:], "dernier": next((f[3] for f in reversed(dits) if f[0] == "agent"), ""),
          "t": max((f[1] for f in dits), default=0), "jetons": next((f[3] for f in reversed(faits) if f[0] == "modele" and f[3]), 0)}  # fmt: skip
    _LUS[fichier] = (bouge, lu)
    return lu


def trouver(journal, ident, depuis):
    """Ce sous-agent de CETTE conversation, et son journal ; None s'il n'en est pas."""
    if not IDENT.match(ident or ""):
        return None
    return next(({**_montrer(i, fiche, fichier, bouge, _etat(fiche, bouge, depuis)), "journal": fichier} for i, fiche, fichier, bouge in _fiches(journal) if i == ident), None)


def conclusions(journal):
    """Ce que la copie durable garde de ceux qui ont fini : [("sous_agent", heure, identifiant du fait, celui de l'action, ce qu'on en sait)]."""
    out = []
    for ident, fiche, fichier, bouge in _fiches(journal):
        if fiche.get("finished") and fiche.get("toolUseId") and not fiche.get("parentAgentId"):
            vu, t = _montrer(ident, fiche, fichier, bouge, "fini"), _fin(fichier, bouge)["t"]
            out.append(("sous_agent", t, f"{ident}:{int(t)}", fiche["toolUseId"], {k: vu[k] for k in ("etat", "resultat", "duree", "jetons") if vu[k]}))
    return out


# ── Ceux que dit le fil ───────────────────────────────────────────────────────────────────────


def dits(faits):
    """{identifiant de l'action qui l'a lancé: ce que ces faits en disent}, dans l'ordre des lancements. `vu` : quand on l'a su."""
    out = {}
    for f in faits:
        if f[0] == "delegue":
            out.setdefault(f[2], {"id": f[2], "nom": commun.court(f[3], 300), "type": f[4], "etat": "", "t": int(f[1]), "vu": f[1]})
        elif f[0] == "sous_agent" and f[3] in out:
            dit, neuf = f[4], out[f[3]]
            if dit.get("etat") == "travaille":  # relancé : sa conclusion d'avant n'est plus la sienne
                neuf.pop("resultat", None), neuf.pop("duree", None)
            neuf.update({k: dit[k] for k in ("type", "etat", "actions", "resultat", "duree", "jetons") if dit.get(k)}, vu=f[1])
            if dit.get("ident"):  # écrit par le connecteur d'un autre programme : tout est ici
                neuf["dit"] = True
            if dit.get("mission"):
                neuf["nom"] = commun.court(" ".join(dit["mission"].split()), 300)
        elif f[0] == "rendu":  # pas parti : refusé, ou une erreur
            for ident in f[2]:
                if ident in out and not out[ident]["etat"]:
                    out[ident]["etat"] = "rate"
    return out


def _au_travail(x, depuis):
    return x["etat"] == "travaille" and depuis is not None and x["vu"] >= depuis


def nombre(vus, depuis):
    """Combien travaillent, de ceux que dit le fil ; ceux de Claude Code se comptent par `en_cours`."""
    return sum(_au_travail(x, depuis) for x in vus.values())


def tels_quels(vus):
    """Ceux d'une conversation finie, tels que ses faits les laissent, conclusions entières."""
    return {cle: {k: v for k, v in {**x, "etat": "arrete" if x["etat"] == "travaille" else x["etat"]}.items() if k not in ("vu", "dit")} for cle, x in vus.items()}


def _suivi(compte, x):
    """Celui d'un autre programme, au travail : son journal, s'il en a un, en dit plus que le fil, et plus tôt."""
    lecteur = JOURNAUX.get(comptes.connecteur(compte))
    vu = lecteur.sous_agent(compte, x["id"]) if lecteur else None
    if not vu:
        return x
    actions = [contenu.libelle(fait.nom, fait.entree) for _, fait in lecteur.echanges(compte, x["id"]) if isinstance(fait, moteur.Outil)][-ACTIONS:]
    return {**x, "nom": x["nom"] or vu.mission, "etat": vu.etat, "actions": actions, "resultat": vu.resultat, "duree": vu.duree, "jetons": vu.jetons}


def montrer(compte, journal, faits, depuis, entiers=False):
    """({identifiant de l'action: ce que la page en montre}, ceux qui travaillent, du plus ancien au plus récent). `entiers` : sans couper."""
    lances = dits(faits)
    vus, par_agent = tels_quels(lances), {f[4]: f[1][0] for f in faits if f[0] == "rendu" and f[4]}
    for cle, x in lances.items():
        if x.get("dit"):
            vus[cle] = {**(_suivi(compte, {**vus[cle], "etat": "travaille"}) if _au_travail(x, depuis) else vus[cle]), "ouvre": True}
    siens = {}
    for ident, fiche, fichier, bouge in _fiches(journal):
        cle, etat = fiche.get("toolUseId") or par_agent.get(ident), _etat(fiche, bouge, depuis)
        if cle in vus or etat == "travaille":
            siens[ident] = _montrer(ident, fiche, fichier, bouge, etat)
            if cle in vus:
                vus[cle] = {**siens[ident], "nom": siens[ident]["nom"] or vus[cle]["nom"]}
    vifs = [x for x in [*siens.values(), *(x for cle, x in vus.items() if lances[cle].get("dit"))] if x["etat"] == "travaille"]
    if not entiers:
        for x in (*vus.values(), *vifs):
            if x.get("ouvre") and x.get("resultat"):
                x["resultat"] = commun.court(x["resultat"], CONCLUSION)
    return vus, sorted(vifs, key=lambda x: x["t"])


def poser(messages, vus):
    """Les messages, avec les sous-agents eux-mêmes à la place de leurs identifiants."""
    return [{**m, "lot": [vus[cle] for cle in m["lot"] if cle in vus]} if m.get("lot") else m for m in messages]


def relire(compte, ident, x):
    """Les faits de la conversation d'un sous-agent d'un autre programme : ce que son journal garde, sinon sa mission et sa conclusion."""
    lecteur = JOURNAUX.get(comptes.connecteur(compte))
    echanges = lecteur.echanges(compte, ident) if lecteur else []
    debut = min([x["t"], *(t for t, _ in echanges[:1])])  # son lancement a pu se noter après ses premiers mots
    out = [("moi", debut, f"{ident}-0", x["nom"])] if x["nom"] else []
    for rang, (t, fait) in enumerate(echanges, 1):
        if isinstance(fait, moteur.Texte):
            out.append(("agent", t, f"{ident}-{rang}", fait.texte, None))
        elif isinstance(fait, moteur.Outil):
            out.append(("outil", t, fait.ident, contenu.libelle(fait.nom, fait.entree)))
        elif isinstance(fait, moteur.Rendu):
            out.append(("rendu", [fait.ident], [fait.ident] if fait.rate else [], None, None))
    if x.get("resultat") and not any(isinstance(fait, moteur.Texte) for _, fait in echanges):
        out.append(("agent", x["t"] + x.get("duree", 0), f"{ident}-fin", x["resultat"], None))
    return out
