"""Antigravity (Gemini) : `agy -p … --output-format stream-json`, puis `--conversation <fil>` pour le message suivant.

Écrit d'après sa documentation (antigravity.google/docs/cli, relevée le 22/12/2026), jamais essayé sur un vrai compte. Sans
terminal, ce qui demanderait une autorisation est refusé et le tour continue : git, gh et la commande de l'outil sont donc permis
d'avance, le reste passe par son mode « auto », qui juge lui-même. Une commande qui en cache une autre (« $(…) ») reste jugée.

De ses sous-agents, il ne dit que le rôle et la sorte, à leur lancement (`subagent_info`) : ni s'ils ont fini, ni ce qu'ils ont conclu."""

import json
import os

from atboard.moteurs import faits, lecture
from atboard.socle import connecteurs, reglages

OUTILS = {"run_command": "Bash", "write_to_file": "Write", "replace_file_content": "Edit", "multi_replace_file_content": "Edit", "view_file": "Read",
          "write_file": "Write", "edit_file": "Edit", "read_file": "Read", "grep_search": "Grep", "find_by_name": "Glob", "search_web": "WebSearch", "read_url_content": "WebFetch"}  # fmt: skip


def permis():
    """Ce qu'une tâche fait toujours : commiter, pousser, ouvrir sa PR, dire ce qu'elle change."""
    noms = dict.fromkeys(("git", "gh", reglages.NOM, os.path.basename(reglages.COMMANDE)))
    return {"permissions": {"allow": [f"command({nom})" for nom in noms]}}


def commande(programme, demande):
    if demande.autonomie == lecture.SEULE:
        mot = ["--settings", json.dumps(lecture.ANTIGRAVITY)]
    else:
        mot = ["--dangerously-skip-permissions"] if demande.autonomie == connecteurs.TOTALE else ["--mode", "auto", "--settings", json.dumps(permis())]
    return [programme, "-p", demande.texte, "--output-format", "stream-json", *mot, *(["--model", demande.modele] if demande.modele else []),
            *(["--effort", demande.effort] if demande.effort else []), *(["--conversation", demande.fil] if demande.fil else [])]  # fmt: skip


def _entree(nom, parametres):
    p = {str(k).casefold().replace("_", ""): v for k, v in parametres.items()} if isinstance(parametres, dict) else {}
    premier = lambda *cles: next((str(p[c]) for c in cles if p.get(c)), "")  # noqa: E731
    if nom == "Bash":
        return {"command": premier("commandline", "command")}
    if nom in ("Write", "Edit", "Read"):
        return {"file_path": premier("targetfile", "absolutepath", "filepath", "path")}
    if nom in ("Grep", "Glob"):
        return {"pattern": premier("query", "pattern")}
    if nom in ("WebSearch", "WebFetch"):
        return {"query": premier("query"), "url": premier("url")}
    return {}


class Lecture:
    def __init__(self):
        self.lancees, self.dits, self.fini, self.a_parle = set(), {}, False, False

    def lire(self, ligne):
        try:
            e = json.loads(ligne)
        except ValueError:
            return
        if not isinstance(e, dict):
            return
        genre = e.get("event")
        dit = e.get(genre) if isinstance(genre, str) and isinstance(e.get(genre), dict) else {}
        fil = e.get("conversation_id") or dit.get("conversation_id")
        if genre == "init":
            if fil:
                yield faits.Fil(str(fil))
            if dit.get("model"):
                yield faits.Modele(str(dit["model"]))
        elif genre == "step_update":
            yield from self._etape(dit)
        elif genre == "result":
            self.fini = True
            u = dit.get("usage") if isinstance(dit.get("usage"), dict) else {}
            if u:
                relus = faits.entier(u.get("cache_read_tokens"))
                yield faits.Usage(max(0, faits.entier(u.get("input_tokens")) - relus), relus, faits.entier(u.get("output_tokens")) + faits.entier(u.get("thinking_tokens")))
            if dit.get("status") not in ("SUCCESS", None):
                yield faits.Erreur(str(dit.get("error") or f"Antigravity s'est arrêté ({dit.get('status')})"))
            elif not self.a_parle and str(dit.get("response") or "").strip():
                yield faits.Texte(str(dit["response"]))

    def _etape(self, dit):
        rang, finie = str(dit.get("step_index")), dit.get("state") == "DONE"
        if dit.get("step_type") == "agent_response":  # par morceaux, et un message entier à la fin de l'étape
            self.dits[rang] = self.dits.get(rang, "") + str(dit.get("text_delta") or "")
            if finie and (texte := self.dits.pop(rang)).strip():
                self.a_parle = True
                yield faits.Texte(texte)
        elif isinstance(dit.get("subagent_info"), dict):
            confies = dit["subagent_info"].get("subagents")
            for x in confies if isinstance(confies, list) else []:
                vu = faits.sous_agent({"ident": x.get("conversation_id"), "mission": x.get("role"), "type": x.get("type_name")}) if isinstance(x, dict) else None
                if vu and vu.ident not in self.lancees:
                    self.lancees.add(vu.ident)
                    yield vu
                    yield faits.Rendu(vu.ident, "", False)  # il travaille de son côté : l'agent, lui, continue
        elif dit.get("step_type") == "tool":
            info = dit.get("tool_info") if isinstance(dit.get("tool_info"), dict) else {}
            brut = str(dit.get("tool_name") or info.get("name") or "outil")
            nom = OUTILS.get(brut, brut)
            if rang not in self.lancees:
                self.lancees.add(rang)
                yield faits.Outil(f"etape-{rang}", nom, _entree(nom, info.get("parameters")))
            if finie:
                yield faits.Rendu(f"etape-{rang}", str(info.get("error") or info.get("output") or ""), bool(info.get("error")))

    def finir(self, code, erreur):
        """Sans son mot de la fin, ce qu'il avait commencé à dire ne se perd pas ; et ce qu'il n'a pas eu le droit de faire se dit :
        il finit alors sans erreur, et ne l'écrit que sur sa sortie d'erreur."""
        refus = [x.strip() for x in erreur.splitlines() if "denied" in x.casefold()]
        return [*(faits.Texte(t) for t in self.dits.values() if t.strip()), *([faits.Erreur(f"Refusé, faute d'autorisation : {refus[-1][:300]}")] if refus else [])]
