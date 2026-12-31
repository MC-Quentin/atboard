"""Codex (ChatGPT) : `codex exec --json`, un tour par message, puis `resume <fil>` pour le suivant.

Essayé avec Codex 0.177.4 : il commite et pousse depuis un worktree lié avec `--approve-for-me`, sa propre relecture de ce qu'il
veut lancer hors de son bac à sable. Ses jetons se lisent dans ses journaux à lui (jetons/journaux.py), relectures comprises : ceux
qu'il annonce ici sont ceux de toute la conversation, et ne se comptent pas une seconde fois.

De ses sous-agents, ce qu'il écrit ici ne dit guère que le lancement (`collab_tool_call`, d'après son code, codex-rs/exec/src/exec_events.rs,
relevé le 31/12/2026). La suite est dans le journal que Codex tient de chacun, comme d'une conversation : `sous_agent`, `echanges`."""

import glob
import json
import os
import re

from atboard.moteurs import faits, lecture
from atboard.socle import cache, commun, comptes, connecteurs

MOT = {connecteurs.PRUDENTE: ("--approve-for-me",), connecteurs.TOTALE: ("--dangerously-bypass-approvals-and-sandbox",), lecture.SEULE: lecture.CODEX}


def commande(programme, demande):
    """La ligne de commande de ce tour. Les options se disent avant `resume`, et le message après « -- » : il peut commencer par « - »."""
    return [programme, "exec", "--json", *MOT[demande.autonomie], "-C", demande.dossier,
            *(["-m", demande.modele] if demande.modele else []), *(["-c", f"model_reasoning_effort={demande.effort}"] if demande.effort else []),
            *(["resume", demande.fil] if demande.fil else []), "--", demande.texte]  # fmt: skip


OUTILS = {"command_execution": "Bash", "file_change": "Edit", "web_search": "WebSearch", "mcp_tool_call": "mcp"}
ENTRE_AGENTS = {"wait": "Wait", "send_input": "SendMessage", "send_message": "SendMessage", "followup_task": "SendMessage"}
ETATS = {"completed": faits.FINI, "errored": faits.RATE, "interrupted": faits.ARRETE}  # les autres ne disent pas que c'est fini
COQUILLE = re.compile(r"^\S*/(?:ba|z)?sh -lc (['\"])(.*)\1$", re.S)  # il redit chaque commande dans le shell qui la lance


def _nom(item):
    return "__".join(["mcp", *(str(item[k]) for k in ("server", "tool") if item.get(k))]) if item["type"] == "mcp_tool_call" else OUTILS[item["type"]]


def _entree(item):
    genre, commande_ = item.get("type"), str(item.get("command") or "")
    if genre == "command_execution":
        seule = COQUILLE.match(commande_)
        return {"command": seule[2] if seule else commande_}
    if genre == "file_change":
        dits = item.get("changes") or []
        chemins = [str(c) for c in dits] if isinstance(dits, dict) else [str(c.get("path")) for c in dits if isinstance(c, dict) and c.get("path")]
        return {"file_path": chemins[0] if len(chemins) == 1 else f"{len(chemins)} fichiers"} if chemins else {}
    return {"query": str(item.get("query") or "")} if genre == "web_search" else {}


class Lecture:
    """Une ligne de Codex → ses faits. Une ligne inconnue ou illisible est passée. `compte` : celui dont lire les journaux."""

    def __init__(self, compte=""):
        self.compte, self.lancees, self.mot, self.dite, self.confies = compte, set(), "", False, {}

    def lire(self, ligne):
        try:
            e = json.loads(ligne)
        except ValueError:
            return
        if not isinstance(e, dict):
            return
        genre, item = e.get("type"), e.get("item") if isinstance(e.get("item"), dict) else {}
        if genre == "thread.started" and e.get("thread_id"):
            yield faits.Fil(str(e["thread_id"]))
        elif genre == "turn.failed":
            self.dite = True
            yield faits.Erreur(str((e.get("error") or {}).get("message") or self.mot or "Codex s'est arrêté sur une erreur"))
        elif genre == "error":  # il réessaie seul (« Reconnecting… ») ; ce qui l'arrête pour de bon est un `turn.failed`, ou sa fin
            self.mot = str(e.get("message") or "")
        elif genre in ("item.started", "item.completed") and item.get("type") in OUTILS:
            ident = str(item.get("id"))
            if ident not in self.lancees:
                self.lancees.add(ident)
                yield faits.Outil(ident, _nom(item), _entree(item))
            if genre == "item.completed":
                yield faits.Rendu(ident, str(item.get("aggregated_output") or ""), item.get("status") in ("failed", "declined") or bool(item.get("exit_code")))
        elif genre == "item.completed" and item.get("type") == "agent_message" and str(item.get("text") or "").strip():
            yield faits.Texte(str(item["text"]))
        elif item.get("type") == "todo_list":
            yield from self._etapes(item.get("items"))
        elif item.get("type") in ("collab_tool_call", "sub_agent_activity"):
            yield from self._entre_agents(genre, item)

    def _etapes(self, items):
        """Il ne dit que « fait » ou « pas fait » ; son plan n'avance qu'une étape à la fois : la première pas faite est en cours."""
        dites = [(x.get("text"), bool(x.get("completed"))) for x in items if isinstance(x, dict)] if isinstance(items, list) else []
        ici = next((k for k, (_, faite) in enumerate(dites) if not faite), None)
        vues = faits.etapes([(texte, faits.FAITE if faite else faits.EN_COURS if k == ici else faits.A_FAIRE) for k, (texte, faite) in enumerate(dites)])
        return [vues] if vues else []

    def _entre_agents(self, genre, item):
        outil, ident = item.get("tool"), str(item.get("id"))
        if outil in ENTRE_AGENTS and ident not in self.lancees:
            self.lancees.add(ident)
            yield faits.Outil(ident, ENTRE_AGENTS[outil], {})
        if genre != "item.completed":
            return
        lances = item.get("receiver_thread_ids") if outil == "spawn_agent" and isinstance(item.get("receiver_thread_ids"), list) else []
        neufs = [x for x in map(str, lances) if x not in self.confies and faits.IDENT.fullmatch(x)]
        for fil in neufs:
            self.confies[fil] = faits.SousAgent(fil, str(item.get("prompt") or "").strip(), etat=faits.TRAVAILLE)
        yield from self._nouvelles(item.get("agents_states"), neufs)
        yield from (faits.Rendu(fil, "", False) for fil in neufs)  # il travaille de son côté : l'agent, lui, continue
        if outil in ENTRE_AGENTS:
            yield faits.Rendu(ident, "", item.get("status") == "failed")

    def _nouvelles(self, etats=None, neufs=()):
        """Ceux dont l'état a changé, d'après le journal de chacun, ou à défaut ce que Codex en dit ici ; et les `neufs`."""
        for fil, avant in self.confies.items():
            dit = etats.get(fil) if isinstance(etats, dict) and isinstance(etats.get(fil), dict) else {}
            vu = sous_agent(self.compte, fil) or avant
            vu = vu._replace(mission=avant.mission or vu.mission)
            if vu.etat == faits.TRAVAILLE and dit.get("status") in ETATS:
                vu = vu._replace(etat=ETATS[dit["status"]], resultat=str(dit.get("message") or ""))
            if fil in neufs or (vu.etat, vu.resultat) != (avant.etat, avant.resultat):
                self.confies[fil] = vu
                yield vu

    def finir(self, code, erreur):
        """Ce que dit la fin du programme, quand il n'a pas tout dit lui-même."""
        return [*self._nouvelles(), *([faits.Erreur(self.mot)] if code and self.mot and not self.dite else [])]


# ── Le journal que Codex tient de chaque conversation, celles de ses sous-agents comprises ───────────────────────────────────────────

_CHEMINS, _LUS = cache.Recents(), cache.Recents()  # {(compte, fil): son journal} ; {journal: (date, taille, ce qu'il en dit)}
PLACE = 4 << 20  # octets lus depuis la fin : bien plus que ce qu'écrit un sous-agent
UTILES = re.compile(rb'"(?:item_completed|task_started|task_complete|turn_aborted|token_count)"')


def _journal(compte, fil):
    chemin = _CHEMINS.get((compte, fil))
    if not chemin or not os.path.exists(chemin):
        chemin = next(iter(glob.glob(f"{glob.escape(comptes.sessions_codex(compte))}/**/*{glob.escape(fil)}.jsonl", recursive=True)), None) if compte and fil else None
        if chemin:
            _CHEMINS[compte, fil] = chemin
    return chemin


def _entrees(chemin):
    """(ce qu'il dit de lui, [(heure, entrée)]) ; un sous-agent peut recopier la conversation d'où il part : ces entrées-là ne sont pas les siennes."""
    with open(chemin, "rb") as f:
        lui, dites = json.loads(f.readline())["payload"], []
        f.seek(max(f.tell(), os.path.getsize(chemin) - PLACE))
        for ligne in f:
            if UTILES.search(ligne):
                try:
                    e = json.loads(ligne)  # coupée par la lecture, ou en cours d'écriture : passée
                    if (e.get("ordinal") or 0) >= (lui.get("subagent_history_start_ordinal") or 0) and isinstance(e["payload"], dict):
                        dites.append((commun.epoch(e.get("timestamp")) or 0, e["payload"]))
                except (ValueError, KeyError, AttributeError, TypeError):
                    continue
    return lui, dites


def _faits(entree):
    """Une entrée → les faits qu'elle porte, les mêmes que ceux de la conversation principale."""
    item = entree.get("item") if entree.get("type") == "item_completed" and isinstance(entree.get("item"), dict) else {}
    genre = re.sub(r"(?<!^)(?=[A-Z])", "_", str(item.get("type") or "")).lower()  # « CommandExecution » ici, « command_execution » dans ce qu'il écrit
    if genre == "agent_message":
        texte = "\n".join(str(b["text"]) for b in item.get("content") or [] if isinstance(b, dict) and b.get("text")).strip()
        return [faits.Texte(texte)] if texte else []
    if genre not in OUTILS:
        return []
    commande_ = item.get("command")
    entree_ = _entree({**item, "type": genre, "command": commande_[-1] if isinstance(commande_, list) and commande_ else commande_})
    ident = str(item.get("id"))
    return [faits.Outil(ident, _nom({**item, "type": genre}), entree_), faits.Rendu(ident, "", item.get("status") in ("failed", "declined"))]


def _lire(compte, fil):
    """(le `SousAgent`, [(heure, fait)]) ; None si son journal manque ou ne se lit pas."""
    chemin = _journal(compte, fil)
    try:
        s = os.stat(chemin) if chemin else None
        if not s:
            return None
        garde = _LUS.get(chemin)
        if garde and garde[:2] == (s.st_mtime_ns, s.st_size):
            return garde[2]
        lui, dites = _entrees(chemin)
        etat, duree, resultat, jetons = faits.TRAVAILLE, 0, "", 0
        for _, e in dites:
            if e.get("type") == "task_started":
                etat, resultat = faits.TRAVAILLE, ""
            elif e.get("type") == "task_complete":
                etat, resultat = faits.RATE if e.get("error") else faits.FINI, str(e.get("last_agent_message") or "")
            elif e.get("type") == "turn_aborted":
                etat = faits.ARRETE
            elif e.get("type") == "token_count":
                jetons = faits.entier(((e.get("info") or {}).get("last_token_usage") or {}).get("total_tokens")) or jetons
            duree += faits.entier(e.get("duration_ms")) if e.get("type") in ("task_complete", "turn_aborted") else 0  # relancé, il a plusieurs tours
        nom = str(lui.get("agent_path") or "").rstrip("/").rpartition("/")[2].replace("_", " ").strip()  # sa consigne est chiffrée ; ce nom, l'agent l'a choisi
        suite = [(t, fait) for t, e in dites for fait in _faits(e)]
        vu = faits.SousAgent(fil, nom[:1].upper() + nom[1:], "", etat, (), resultat.strip(), duree // 1000 if etat != faits.TRAVAILLE else 0, jetons)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    _LUS[chemin] = (s.st_mtime_ns, s.st_size, (vu, suite))
    return vu, suite


def sous_agent(compte, fil):
    """Où en est ce sous-agent, d'après son journal ; None s'il manque. Ses actions : `echanges`."""
    lu = _lire(compte, fil)
    return lu and lu[0]


def echanges(compte, fil):
    """[(heure, fait)] : ce qu'il a dit et fait, du plus ancien au plus récent."""
    lu = _lire(compte, fil)
    return lu[1] if lu else []


def modele_du_fil(compte, fil):
    """Le modèle que Codex a pris de lui-même pour cette conversation : il ne le dit que dans son journal."""
    trouves = glob.glob(f"{glob.escape(comptes.sessions_codex(compte))}/**/*{glob.escape(fil)}.jsonl", recursive=True) if fil else []
    modele = ""
    for chemin in trouves[:1]:
        with open(chemin, encoding="utf-8", errors="replace") as f:
            for ligne in f:
                if '"turn_context"' in ligne:
                    try:
                        modele = str(json.loads(ligne)["payload"].get("model") or modele)
                    except (ValueError, KeyError, TypeError, AttributeError):
                        continue
    return modele
