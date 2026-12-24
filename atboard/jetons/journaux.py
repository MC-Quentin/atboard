"""Ce que disent les journaux : ceux des conversations (un dossier par compte), ceux que Codex tient lui-même, celui des automatismes
(le point quotidien, les relectures).

Une conversation de Codex a deux journaux : le sien, et celui que l'outil écrit pour la page (atboard/moteurs/). Ses jetons ne se
lisent que dans le sien, qui compte aussi ce qui s'est fait hors de l'outil. Vibe et Antigravity n'ont que celui de l'outil.

Leur format est interne à ces outils : une ligne inconnue ou illisible est passée, jamais une erreur."""

import json
import os
import re
from typing import NamedTuple

from atboard.jetons import prix
from atboard.socle import commun, comptes, connecteurs, reglages


class Appel(NamedTuple):
    """Un appel au modèle. `ident` : celui de la réponse ; elle a une ligne par bloc, et compte une fois."""

    ident: str | None
    quand: float
    tarif: str
    nombres: list


class Journal(NamedTuple):
    chemin: str
    compte: str
    dossier: str
    conversation: str
    taille: int
    mtime: float


RELECTURE = "relecture"  # le « modèle » d'une relecture dont l'outil n'a pas dit lequel il prenait


def _quand(horodate):
    d = commun.instant(horodate)
    return d.timestamp() if d else 0.0


def appel_claude(ligne):
    """L'appel au modèle que dit une ligne d'un journal de Claude Code, ou None."""
    if b'"usage"' not in ligne or b'"assistant"' not in ligne:
        return None
    try:
        e = json.loads(ligne)
        m = e["message"]
        if e["type"] != "assistant" or not m["id"] or m.get("model") == "<synthetic>":  # écrit par l'outil, pas par un modèle
            return None
        n = prix.nombres(m["usage"])
        return Appel(m["id"], _quand(e.get("timestamp")), prix.tarif(m.get("model"), n, m["usage"].get("speed")), n)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return None


def appel_codex(ligne, suivi):
    """L'appel que dit une ligne d'un journal de Codex, ou None. Il n'écrit que des compteurs cumulés : `suivi` ({modele, total})
    garde où en était cette session."""
    if b'"turn_context"' not in ligne and b'"token_count"' not in ligne:
        return None
    try:
        e = json.loads(ligne)
        dit = e["payload"]
        if e["type"] == "turn_context":
            suivi["modele"] = dit.get("model") or suivi.get("modele")
        if dit.get("type") != "token_count" or not dit.get("info"):
            return None
        lire = lambda u: [int(u.get(k) or 0) for k in ("input_tokens", "cached_input_tokens", "output_tokens")]  # noqa: E731
        total, avant = lire(dit["info"]["total_token_usage"]), suivi.get("total")
        suivi["total"] = total
        # Au départ, ou remis à zéro : ce total n'est pas forcément à elle (une session reprise), le dernier appel l'est.
        neuf = avant is None or any(a > b for a, b in zip(avant, total))
        entree, cache, sortie = lire(dit["info"].get("last_token_usage") or {}) if neuf else [b - a for a, b in zip(avant, total)]
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return None
    if not entree and not sortie:  # le même compteur, redit
        return None
    return Appel(None, _quand(e.get("timestamp")), suivi.get("modele") or "inconnu", [entree - cache, 0, 0, cache, sortie])


def conversations():
    """Les journaux des conversations de chaque compte de l'installation, sous-agents compris ; ceux de ChatGPT sont chez Codex."""
    for compte, profil in comptes.journaux().items():
        if comptes.connecteur(compte) == connecteurs.CHATGPT:
            continue
        racine = f"{profil}/projects"
        for dossier, _, noms in os.walk(racine):
            morceaux = os.path.relpath(dossier, racine).split("/")
            for nom in noms:
                if not nom.endswith(".jsonl") or morceaux == ["."]:
                    continue
                chemin = f"{dossier}/{nom}"
                try:
                    s = os.stat(chemin)
                except OSError:
                    continue
                yield Journal(chemin, compte, morceaux[0], morceaux[1] if len(morceaux) > 1 else nom[:-6], s.st_size, s.st_mtime)


def sessions_codex():
    """Les journaux de Codex, pour chaque compte ChatGPT : sans aucun dans cette installation, rien n'est lu. Le dossier où l'agent
    travaillait n'est pas dans leur chemin : `dossier_codex`."""
    for compte in comptes.de(connecteurs.CHATGPT):
        for dossier, _, noms in os.walk(comptes.sessions_codex(compte)):
            for nom in noms:
                if nom.endswith(".jsonl"):
                    try:
                        s = os.stat(f"{dossier}/{nom}")
                    except OSError:
                        continue
                    yield Journal(f"{dossier}/{nom}", compte, "", nom[:-6], s.st_size, s.st_mtime)


def dossier_codex(chemin):
    """Où travaillait l'agent de ce journal de Codex, dit comme Claude Code nomme ses dossiers ; « » : il ne le dit pas."""
    try:
        with open(chemin, "rb") as f:
            return re.sub(r"[^A-Za-z0-9]", "-", json.loads(f.readline())["payload"]["cwd"])
    except (OSError, ValueError, TypeError, KeyError):
        return ""


def lignes(chemin):
    with open(chemin, "rb") as f:
        yield from f


def tache_de(dossier):
    """La tâche dont Claude Code range les conversations dans ce dossier (le chemin du worktree, ponctuation en tirets)."""
    for prefixe in reglages.WT_PREFIXES:
        debut = re.sub(r"[^A-Za-z0-9]", "-", prefixe)
        if dossier.startswith(debut):
            return dossier[len(debut):]
    return None


def _par_modele(modeles):
    """[(tarif, nombres)] de ce que `claude -p` dit avoir pris, modèle par modèle."""
    for nom, u in modeles.items():
        cache = {f"ephemeral_{d}_input_tokens": u.get(f"cacheCreationEphemeral{d}InputTokens") for d in ("5m", "1h")}
        n = prix.nombres({"input_tokens": u.get("inputTokens"), "output_tokens": u.get("outputTokens"), "cache_read_input_tokens": u.get("cacheReadInputTokens"),
                          "cache_creation_input_tokens": u.get("cacheCreationInputTokens"), "cache_creation": cache if any(cache.values()) else None})  # fmt: skip
        yield prix.tarif(nom, n), n


def automatismes():
    """[(tache, compte, quand, appels)] des passages sans conversation enregistrée : le point quotidien (« brief »), les
    relectures. Le compte est celui que dit la ligne ; sans lui, une relecture est à son relecteur (Codex, s'il n'est pas dit),
    le point quotidien au premier compte Claude : lui seul le rédigeait, avant qu'on le note. Il peut ne plus être de
    l'installation : à qui lit de le ranger."""
    try:
        with open(reglages.JOURNAL_DISCORD, encoding="utf-8", errors="replace") as f:
            lignes = f.readlines()
    except OSError:
        return
    for ligne in lignes:
        try:
            e = json.loads(ligne)
            tache, quand, appels = e["tache"], _quand(e["quand"]), []
            compte = e.get("compte") or (reglages.COMPTE_CLAUDE if tache == "brief" else e.get("relecteur") or "codex")
            if e.get("modeles"):
                appels = [Appel(None, quand, t, n) for t, n in _par_modele(e["modeles"])]
            elif isinstance(e.get("jetons"), list):  # le point quotidien les a longtemps notés autrement, en un seul objet
                for j in e["jetons"]:
                    if j.get("modeles"):
                        appels += [Appel(None, quand, t, n) for t, n in _par_modele(j["modeles"])]
                        continue
                    lus, relus = j.get("input_tokens", 0), j.get("cached_input_tokens", 0)  # Codex compte les relus dans les lus
                    appels.append(Appel(None, quand, RELECTURE, [lus - (relus if comptes.connecteur(compte) == connecteurs.CHATGPT else 0), 0, 0, relus, j.get("output_tokens", 0)]))
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
        yield tache, compte, quand, appels
