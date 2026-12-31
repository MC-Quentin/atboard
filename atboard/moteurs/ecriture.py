"""La conversation d'un agent, rangée sous la forme de celles de Claude Code : un journal de lignes JSON, et la fiche de la session.

    <reglages.AGENTS>/<compte>/projects/<dossier du worktree>/<session>.jsonl   le journal
    <reglages.AGENTS>/<compte>/projects/<dossier du worktree>/<session>.json    la suite : l'identifiant de la conversation chez le
                                                                                programme, son modèle, sa réflexion, et les
                                                                                messages pris qui attendent leur tour
    <reglages.AGENTS>/<compte>/sessions/<pid>.json                              la session ouverte : son dossier, son état

Aucun lecteur n'a donc à connaître le programme (conversations/transcription.py, machine/agents.py, socle/systeme.py) : `moteur`,
sur chaque ligne, dit seulement que ni le cache ni la fenêtre de contexte de Claude n'ont de sens ici."""

import contextlib
import datetime as dt
import json
import os
import re
import time
import uuid

from atboard.moteurs import faits
from atboard.socle import commun, comptes, reglages, systeme

RENDU_MAX = 4000  # le résultat d'une action, coupé : la page n'en montre que l'issue


def dossier(compte, chemin):
    """Où sont les conversations de ce compte dans ce worktree ; le même nom que donnerait Claude Code."""
    return f"{reglages.AGENTS}/{compte}/projects/{re.sub(r'[^A-Za-z0-9]', '-', chemin.rstrip('/'))}"


def derniere(compte, chemin):
    """(session, suite) de la conversation la plus récente de ce compte dans ce worktree, ou (None, {})."""
    ici, vus = dossier(compte, chemin), []
    with contextlib.suppress(OSError):
        vus = [(e.stat().st_mtime_ns, e.name[:-6]) for e in os.scandir(ici) if e.name.endswith(".jsonl")]
    if not vus:
        return None, {}
    session = max(vus)[1]
    return session, commun.lire_json(f"{ici}/{session}.json")


class Conversation:
    """Le journal d'une conversation, qui s'allonge. Un seul la tient : la session de la tâche (tour.py)."""

    def __init__(self, compte, chemin, session=None, suite=None):
        self.compte, self.chemin, self.session = compte, chemin, session or str(uuid.uuid4())
        # `modele` et `effort` : ceux du tour ; `vu` : le modèle qui répond ; `choix` : le réglage des prochains messages ; `file` : ceux qui
        # attendent, chacun avec le réglage qu'il avait en partant.
        self.suite = {"fil": None, "modele": "", "effort": "", "vu": "", "choix": {}, "file": [], **(suite or {})}
        self.moteur = comptes.connecteur(compte)
        self.ici, self.debut = dossier(compte, chemin), time.time()
        os.makedirs(self.ici, mode=0o700, exist_ok=True)
        self.fiche = f"{reglages.AGENTS}/{compte}/sessions/{os.getpid()}.json"
        self.reponse, self.confies = 0, {}  # {identifiant: le dernier SousAgent dit}

    # ── La session ────────────────────────────────────────────────────────────────────────────

    def etat(self, travaille):
        maintenant = int(time.time() * 1000)
        commun.ecrire_json(self.fiche, {"pid": os.getpid(), "procStart": systeme.depart(os.getpid()), "cwd": self.chemin, "sessionId": self.session, "kind": "interactive",
                                        "startedAt": int(self.debut * 1000), "status": "busy" if travaille else "idle", "statusUpdatedAt": maintenant}, indent=None)  # fmt: skip

    def fermer(self):
        with contextlib.suppress(OSError):
            os.unlink(self.fiche)

    def retenir(self, **neuf):
        """Ce qu'il faudra pour reprendre cette conversation."""
        if any(self.suite.get(k) != x for k, x in neuf.items()):
            suite = {**self.suite, **neuf}
            commun.ecrire_json(f"{self.ici}/{self.session}.json", suite)
            self.suite = suite

    # ── Le journal ────────────────────────────────────────────────────────────────────────────

    def _ecrire(self, genre, **reste):
        ligne = {"type": genre, "uuid": str(uuid.uuid4()), "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                 "sessionId": self.session, "cwd": self.chemin, "moteur": self.moteur, **reste}  # fmt: skip
        with open(os.open(f"{self.ici}/{self.session}.jsonl", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False, separators=(",", ":")) + "\n")

    def _repondre(self, contenu, fin=None, usage=None):
        self.reponse += 1
        message = {"id": f"msg_{self.session[:8]}_{int(self.debut)}_{self.reponse}", "role": "assistant", "model": self.suite["vu"] or self.suite["modele"], "content": contenu, "stop_reason": fin}
        self._ecrire("assistant", effort=self.suite["effort"] or None, message={**message, **({"usage": usage} if usage else {})})

    def demande(self, texte):
        self._ecrire("user", origin={"kind": "human"}, message={"role": "user", "content": texte})

    def mettre_en_file(self, texte):
        self._ecrire("queue-operation", operation="enqueue", content=texte)

    def sortir_de_la_file(self):
        self._ecrire("queue-operation", operation="dequeue")

    def refaire_la_file(self, textes):
        """Ce qui attend encore, redit : une file d'avant la dernière fin de tour passe pour celle d'une session coupée (conversations/fil.py)."""
        self._ecrire("queue-operation", operation="popAll")
        for texte in textes:
            self.mettre_en_file(texte)

    def interrompue(self):
        self._ecrire("user", message={"role": "user", "content": "[Request interrupted by user]"})

    def erreur(self, texte):
        """Écrite par l'outil, pas par l'agent : la page la montre à part."""
        self._ecrire("assistant", isApiErrorMessage=True, message={"model": "<synthetic>", "role": "assistant", "content": [{"type": "text", "text": texte}]})

    def confier(self, fait):
        """Un sous-agent : d'abord l'action qui le lance, écrite comme celle de Claude Code ; ensuite, ce qui a changé."""
        avant = self.confies.get(fait.ident)
        fait = avant._replace(**fait.dit()) if avant else fait
        if avant is None:
            self._repondre([{"type": "tool_use", "id": fait.ident, "name": "Agent", "input": {"description": fait.mission, "subagent_type": fait.type}}])
        if fait != avant:
            self._ecrire("sous-agent", sous_agent=fait.dit())
        self.confies[fait.ident] = fait

    def fin(self, duree):
        for fait in [x for x in self.confies.values() if x.etat == faits.TRAVAILLE]:  # le programme s'est fermé : ils se sont arrêtés avec lui
            self.confier(fait._replace(etat=faits.ARRETE))
        self._ecrire("system", subtype="turn_duration", durationMs=int(duree * 1000))

    def ranger(self, fait):
        """Un fait que dit le programme (faits.py), à sa place."""
        if isinstance(fait, faits.Fil):
            self.retenir(fil=fait.ident)
        elif isinstance(fait, faits.Modele):
            self.retenir(vu=fait.nom)
        elif isinstance(fait, faits.Texte):
            self._repondre([{"type": "text", "text": fait.texte}])
        elif isinstance(fait, faits.Outil):
            self._repondre([{"type": "tool_use", "id": fait.ident, "name": fait.nom, "input": fait.entree}])
        elif isinstance(fait, faits.Rendu):
            self._ecrire("user", message={"role": "user", "content": [{"type": "tool_result", "tool_use_id": fait.ident, "is_error": fait.rate, "content": fait.texte[-RENDU_MAX:]}]})
        elif isinstance(fait, faits.Usage):  # jetons/journaux.py la lit comme celle d'une réponse de Claude
            self._repondre([], usage={"input_tokens": fait.lus, "cache_read_input_tokens": fait.relus, "output_tokens": fait.ecrits})
        elif isinstance(fait, faits.SousAgent):
            self.confier(fait)
        elif isinstance(fait, faits.Etapes):
            self._ecrire("etapes", etapes=fait.liste)
        elif isinstance(fait, faits.Erreur):
            self.erreur(fait.texte)
