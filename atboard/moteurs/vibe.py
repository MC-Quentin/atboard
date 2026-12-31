"""Vibe (Mistral) : `vibe -p … --output streaming`, puis `--resume <fil>` pour le message suivant.

Écrit d'après sa documentation (docs.mistral.ai/mistral-vibe, relevée le 22/12/2026), jamais essayé sur un vrai compte. Elle dit
« un objet JSON par message » sans nommer leurs champs : ceux qu'emploie l'API de Mistral (role, content, tool_calls) sont lus, tout
le reste est passé. Le bilan (jetons, conversation) est dans `export.json`, que Vibe pose à la fin dans `--output-dir`.

Ses sous-agents et ses étapes sont deux de ses outils, `task` et `todo` (vibe/core/tools/builtins/, relevés le 31/12/2026)."""

import json
import re

from atboard.moteurs import faits, lecture
from atboard.socle import commun, connecteurs

MOT = {connecteurs.PRUDENTE: ("--approval-policy", "smart-approve"), connecteurs.TOTALE: ("--approval-policy", "auto-approve"), lecture.SEULE: lecture.VIBE}
ETAPES = {"pending": faits.A_FAIRE, "in_progress": faits.EN_COURS, "completed": faits.FAITE}  # une étape annulée ne compte plus
OUTILS = {"bash": "Bash", "shell": "Bash", "write_file": "Write", "search_replace": "Edit", "edit_file": "Edit", "read_file": "Read", "grep": "Grep"}


def commande(programme, demande):
    return [programme, "-p", demande.texte, "--output", "streaming", "--output-dir", demande.sortie, "--trust", "--workdir", demande.dossier,
            *MOT[demande.autonomie], *(["--model", demande.modele] if demande.modele else []),
            *(["--thinking", demande.effort] if demande.effort else []), *(["--resume", demande.fil] if demande.fil else [])]  # fmt: skip


def _texte(contenu):
    if isinstance(contenu, str):
        return contenu
    return "\n".join(str(b.get("text")) for b in contenu if isinstance(b, dict) and b.get("type", "text") == "text" and b.get("text")) if isinstance(contenu, list) else ""


def _objet(texte):
    if isinstance(texte, str):
        try:
            texte = json.loads(texte)
        except ValueError:
            return {}
    return texte if isinstance(texte, dict) else {}


def _entree(nom, arguments):
    a = _objet(arguments)
    premier = lambda *cles: next((str(a[c]) for c in cles if a.get(c)), "")  # noqa: E731
    if nom == "Bash":
        return {"command": premier("command", "cmd")}
    return {"pattern": premier("pattern", "query")} if nom == "Grep" else {"file_path": premier("file_path", "path")} if nom in ("Write", "Edit", "Read") else {}


class Lecture:
    def __init__(self, sortie=None):
        self.sortie, self.fil, self.confies = sortie, None, {}

    def lire(self, ligne):
        try:
            e = json.loads(ligne)
        except ValueError:
            return
        if not isinstance(e, dict):
            return
        if e.get("session_id") and e["session_id"] != self.fil:
            self.fil = str(e["session_id"])
            yield faits.Fil(self.fil)
        e = e["message"] if isinstance(e.get("message"), dict) else e
        if e.get("role") == "assistant":
            if _texte(e.get("content")).strip():
                yield faits.Texte(_texte(e.get("content")))
            for appel in e.get("tool_calls") or []:
                fonction = appel.get("function") if isinstance(appel, dict) and isinstance(appel.get("function"), dict) else {}
                if fonction.get("name") in ("task", "todo"):
                    yield from self._confier(str(appel.get("id")), _objet(fonction.get("arguments"))) if fonction["name"] == "task" else self._etapes(_objet(fonction.get("arguments")))
                elif fonction.get("name"):
                    nom = OUTILS.get(fonction["name"], str(fonction["name"]))
                    yield faits.Outil(str(appel.get("id")), nom, _entree(nom, fonction.get("arguments")))
        elif e.get("role") == "tool" and e.get("tool_call_id"):
            if str(e["tool_call_id"]) in self.confies:
                yield self._conclure(str(e["tool_call_id"]), _texte(e.get("content")))
            yield faits.Rendu(str(e["tool_call_id"]), _texte(e.get("content")), False)

    def _confier(self, ident, a):
        """Son outil `task` attend la réponse du sous-agent : le lancement est l'appel, la conclusion son résultat."""
        if vu := faits.sous_agent({"ident": ident, "mission": a.get("task"), "type": a.get("agent"), "etat": faits.TRAVAILLE}):
            self.confies[ident] = vu
            yield vu

    def _conclure(self, ident, texte):
        """`task` rend {response, turns_used, completed}, en JSON ou une ligne par champ ; une autre forme se prend telle quelle."""
        dit, lignes = _objet(texte), re.fullmatch(r"\s*response: (.*?)(?:\n(?:turns_used|completed): \w+)*\s*", texte, re.S)
        coupe = dit.get("completed") is False or bool(lignes and re.search(r"(?m)^completed: False\s*$", texte))
        conclusion = str(dit["response"]) if dit.get("response") else lignes[1] if lignes else texte
        return self.confies.pop(ident)._replace(etat=faits.ARRETE if coupe else faits.FINI, resultat=conclusion.strip())

    def _etapes(self, a):
        dites = [(t.get("content"), ETAPES.get(t.get("status", "pending"))) for t in a.get("todos") or [] if isinstance(t, dict)] if a.get("action") == "write" else []
        return [vues] if (vues := faits.etapes(dites)) else []

    def finir(self, code, erreur):
        """Le bilan que Vibe laisse à côté : la conversation à reprendre, le modèle, les jetons s'il les nomme comme son API."""
        bilan, out = commun.lire_json(f"{self.sortie}/export.json"), []
        if bilan.get("session_id") and bilan["session_id"] != self.fil:
            out.append(faits.Fil(str(bilan["session_id"])))
        if isinstance(bilan.get("model"), str):
            out.append(faits.Modele(bilan["model"]))
        u = bilan.get("usage") if isinstance(bilan.get("usage"), dict) else {}
        lus = faits.entier(u.get("prompt_tokens") or u.get("input_tokens"))
        relus = min(lus, faits.entier(u.get("cached_tokens") or u.get("cached_input_tokens")))
        ecrits = faits.entier(u.get("completion_tokens") or u.get("output_tokens"))
        if lus or ecrits:
            out.append(faits.Usage(lus - relus, relus, ecrits))
        if code == 3:  # sa documentation : arrêté avant d'avoir fini
            out.append(faits.Erreur("Vibe s'est arrêté avant d'avoir fini"))
        return out
