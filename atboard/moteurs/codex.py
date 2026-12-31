"""Codex (ChatGPT) : `codex exec --json`, un tour par message, puis `resume <fil>` pour le suivant.

Essayé avec Codex 0.177.4 : il commite et pousse depuis un worktree lié avec `--approve-for-me`, sa propre relecture de ce qu'il
veut lancer hors de son bac à sable. Ses jetons se lisent dans ses journaux à lui (jetons/journaux.py), relectures comprises : ceux
qu'il annonce ici sont ceux de toute la conversation, et ne se comptent pas une seconde fois."""

import glob
import json
import re

from atboard.moteurs import faits, lecture
from atboard.socle import comptes, connecteurs

MOT = {connecteurs.PRUDENTE: ("--approve-for-me",), connecteurs.TOTALE: ("--dangerously-bypass-approvals-and-sandbox",), lecture.SEULE: lecture.CODEX}


def commande(programme, demande):
    """La ligne de commande de ce tour. Les options se disent avant `resume`, et le message après « -- » : il peut commencer par « - »."""
    return [programme, "exec", "--json", *MOT[demande.autonomie], "-C", demande.dossier,
            *(["-m", demande.modele] if demande.modele else []), *(["-c", f"model_reasoning_effort={demande.effort}"] if demande.effort else []),
            *(["resume", demande.fil] if demande.fil else []), "--", demande.texte]  # fmt: skip


OUTILS = {"command_execution": "Bash", "file_change": "Edit", "web_search": "WebSearch", "mcp_tool_call": "mcp"}
COQUILLE = re.compile(r"^\S*/(?:ba|z)?sh -lc (['\"])(.*)\1$", re.S)  # il redit chaque commande dans le shell qui la lance


def _nom(item):
    return "__".join(["mcp", *(str(item[k]) for k in ("server", "tool") if item.get(k))]) if item["type"] == "mcp_tool_call" else OUTILS[item["type"]]


def _entree(item):
    genre, commande_ = item.get("type"), str(item.get("command") or "")
    if genre == "command_execution":
        seule = COQUILLE.match(commande_)
        return {"command": seule[2] if seule else commande_}
    if genre == "file_change":
        chemins = [str(c.get("path")) for c in item.get("changes") or [] if isinstance(c, dict) and c.get("path")]
        return {"file_path": chemins[0] if len(chemins) == 1 else f"{len(chemins)} fichiers"} if chemins else {}
    return {"query": str(item.get("query") or "")} if genre == "web_search" else {}


class Lecture:
    """Une ligne de Codex → ses faits. Une ligne inconnue ou illisible est passée."""

    def __init__(self):
        self.lancees, self.mot, self.dite = set(), "", False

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

    def finir(self, code, erreur):
        """Ce que dit la fin du programme, quand il n'a pas tout dit lui-même."""
        return [faits.Erreur(self.mot)] if code and self.mot and not self.dite else []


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
