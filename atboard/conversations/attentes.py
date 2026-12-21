"""Ce que Claude Code attend du propriétaire, une question à choix ou une autorisation : la tenir ouverte, y répondre.

Par le crochet qu'il prévoit pour cela, `PermissionRequest` (posé au lancement : taches/attente.py). Essayé sur Claude Code 2.1.353 :
il démarre avec la demande entière pendant que l'app Claude et le terminal la montrent ; la première réponse l'emporte ; s'il n'écrit
rien, tombe ou dépasse son délai, la demande reste ouverte ; une réponse écrite trop tard est ignorée.

UN processus = UNE demande. Il l'écrit dans une fiche et écoute sur sa socket : répondre, c'est parler à CE processus, jamais à « la
demande en cours ». Il n'est plus là : elle a eu sa réponse ailleurs, et il n'y a rien à toucher. Il n'écoute que la page."""

import contextlib
import glob
import hashlib
import json
import os
import re
import secrets
import select
import socket
import struct
import time

from atboard.conversations import session
from atboard.socle import commun, reglages, systeme

QUESTION, PLAN = "AskUserQuestion", "ExitPlanMode"
ID_RE = re.compile(r"^[0-9a-f]{16}$")
PAS = 1  # entre deux regards sur la session
ANNONCE = 10  # une demande à laquelle il répond aussitôt ne s'annonce pas
PAS_VUE = 30  # jamais dite en attente par Claude Code au bout de ce temps : elle ne l'est pas
CONFIRMATION = 5
CORPS = 64 * 1024
MOT = 4000

# Ce que lit le propriétaire, tel quel.
PASSEE = "déjà répondue ailleurs, rien n'a été changé"
CHANGEE = "la demande a changé depuis l'affichage, relis-la"
RESERVEE = "cette demande se répond depuis la page en service"
INCOMPLETE = "réponse incomplète ou trop longue"
AILLEURS = "celle-ci se répond dans l'app Claude"
SEMBLABLE = "réponse pas confirmée, une demande semblable était ouverte : vérifie dans l'app Claude"
PAS_PRISE = "réponse pas prise, sans doute donnée ailleurs entre-temps : vérifie dans l'app Claude"

# Les mots mêmes de Claude Code pour un « No » au dialogue : écrit autrement, l'agent a pris le refus pour l'avis d'un programme.
REFUS = ("The user doesn't want to proceed with this tool use. The tool use was rejected (eg. if it was a file edit, the new_string was "
         "NOT written to the file). ")  # fmt: skip
SUITE = {True: "To tell you how to proceed, the user said:\n", False: "STOP what you are doing and wait for the user to tell you how to proceed."}


class TropLong(ValueError):
    pass


def empreinte(outil, entree):
    return hashlib.sha256(json.dumps([outil, entree], ensure_ascii=False, sort_keys=True).encode("utf-8", "surrogatepass")).hexdigest()


def recevoir(nom, e):
    """La demande que Claude Code décrit au crochet. `tenue` : la page peut y répondre. Celle d'un sous-agent, non : son dialogue ne
    s'ouvre qu'une fois le crochet fini, le retenir priverait l'app Claude de la demande. Ni un plan : l'accepter change de mode."""
    outil, entree, journal, agent = e["tool_name"], e["tool_input"], str(e.get("transcript_path") or ""), e.get("agent_id")
    if not isinstance(outil, str) or not isinstance(entree, dict):
        raise ValueError("demande illisible")
    if agent:  # un sous-agent a son journal à lui, rangé sous celui de la conversation
        journal = f"{journal.removesuffix('.jsonl')}/subagents/agent-{agent}.jsonl"
    return {"id": secrets.token_hex(8), "tache": nom, "outil": outil, "entree": entree, "empreinte": empreinte(outil, entree),
            "tenue": not agent and outil != PLAN, "agent": str(e.get("agent_type") or "") if agent else None,
            "journal": journal, "t": time.time()}  # fmt: skip


# ── Attend-elle encore ? ───────────────────────────────────────────────────────────────────────


class Journal:
    """Ce que le journal de la conversation dit d'une demande : son appel d'outil, la décision d'un crochet, son résultat."""

    RECUL = 4 << 20
    UTILES = (b'"tool_use"', b'"tool_result"', b'"hook_permission_decision"')

    def __init__(self, fichier, demande, depuis=None):
        self.fichier, self.demande, self.appel = fichier, demande, None
        self.appels, self.rendus, self.decisions, self.double = {}, set(), {}, False
        try:
            self.lu = max(0, os.path.getsize(fichier) - self.RECUL) if depuis is None else depuis
        except OSError:
            self.lu = 0

    def lire(self):
        """Ce qui s'y est ajouté ; un journal absent ou d'une autre forme n'apprend rien."""
        try:
            with open(self.fichier, "rb") as f:
                f.seek(self.lu)
                octets = f.read()
        except OSError:
            return
        entieres = octets[: octets.rfind(b"\n") + 1]
        self.lu += len(entieres)
        for ligne in entieres.split(b"\n"):
            if any(mot in ligne for mot in self.UTILES):
                with contextlib.suppress(ValueError, TypeError, KeyError, AttributeError):
                    self._noter(json.loads(ligne))

    def _noter(self, e):
        if e.get("type") == "attachment":
            if e["attachment"].get("type") == "hook_permission_decision":
                self.decisions[e["attachment"].get("toolUseID")] = e["attachment"].get("decision")
            return
        contenu = e["message"].get("content")
        for b in contenu if isinstance(contenu, list) else []:
            if b.get("type") == "tool_use" and b.get("name") == self.demande["outil"]:
                self.appels[b["id"]] = b.get("input") or {}
            elif b.get("type") == "tool_result":
                self.rendus.add(b.get("tool_use_id"))

    def trouver(self):
        """Son appel d'outil, que Claude Code ne donne pas au crochet ; None s'il ne se reconnaît pas, ou si deux appels ont demandé la
        même chose en même temps : le second peut n'arriver au journal qu'après coup, et rien ne dit plus lequel est le sien."""
        memes = [i for i, x in self.appels.items() if i not in self.rendus and i not in self.decisions and all(self.demande["entree"].get(k) == v for k, v in x.items())]
        self.double = self.double or len(memes) > 1
        self.appel = None if self.double else self.appel or next(iter(memes), None)  # gardé : son résultat dira qu'elle a eu sa réponse
        return self.appel


class Vigie:
    """Claude Code ne prévient pas le crochet quand la réponse est venue d'ailleurs (il ne le coupe qu'avec le tour) : à lui de voir."""

    def __init__(self, demande, claude):
        self.demande, self.claude, self.ne = demande, claude, systeme.depart(claude)
        self.journal, self.vue, self.libre = Journal(demande["journal"], demande), False, 0

    def attendue(self):
        if not self.ne or systeme.depart(self.claude) != self.ne:
            return False  # la session est finie
        statut = systeme.statut(systeme.fiche_session(self.claude))
        attend = statut in ("autorisation", "question")
        self.vue = self.vue or attend
        # Deux regards de suite. Un statut qu'on ne sait plus lire ne prouve rien : reste le journal.
        self.libre = self.libre + 1 if statut and not attend and (self.vue or time.time() - self.demande["t"] > PAS_VUE) else 0
        self.journal.lire()
        return self.libre < 2 and not (self.journal.trouver() and self.journal.appel in self.journal.rendus)


# ── Le crochet ─────────────────────────────────────────────────────────────────────────────────


def _fichiers(ident):
    return f"{reglages.ATTENTES}/{ident}.json", f"{reglages.ATTENTES}/{ident}.sock"


def _vit(demande):
    return bool(demande.get("depart")) and systeme.depart(demande.get("pid")) == demande["depart"]


@contextlib.contextmanager
def _ouverte(demande):
    """Sa fiche et sa socket, tant que ce processus la tient."""
    os.makedirs(reglages.ATTENTES, mode=0o700, exist_ok=True)
    for reste in glob.glob(f"{reglages.ATTENTES}/*.json"):  # d'un crochet tué net
        if not _vit(commun.lire_json(reste)):
            _effacer(os.path.basename(reste)[:-5])
    fiche, prise = _fichiers(demande["id"])
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as ecoute:
        try:
            if demande["tenue"]:
                ecoute.bind(prise)
                ecoute.listen(4)
            commun.ecrire_json(fiche, {**demande, "pid": os.getpid(), "depart": systeme.depart(os.getpid())})
            yield ecoute
        finally:
            _effacer(demande["id"])


def _effacer(ident):
    for fichier in _fichiers(ident):
        with contextlib.suppress(FileNotFoundError):
            os.unlink(fichier)


def tenir(demande, claude, annoncer):
    """Attend la réponse de la page. Ce que le crochet doit écrire, ou None : la demande a eu la sienne ailleurs."""
    vigie, dite = Vigie(demande, claude), False
    vigie.journal.double = any(d["empreinte"] == demande["empreinte"] for d in de(demande["tache"]))  # une jumelle attend déjà
    with _ouverte(demande) as ecoute:
        while vigie.attendue():
            if not dite and time.time() - demande["t"] >= ANNONCE:
                dite = True
                annoncer(demande)
            if not demande["tenue"]:
                time.sleep(PAS)
            elif select.select([ecoute], [], [], PAS)[0]:
                with contextlib.suppress(OSError, ValueError, TypeError, KeyError, AttributeError):  # coupé, ou mal formé : ne répond à rien
                    if reponse := _ecouter(ecoute, demande, vigie):
                        return reponse
    return None


def de_la_page(pid):
    """Ce processus est-il le service de la page ? Une version à l'essai ne répond qu'aux sessions qu'un essai a lancées."""
    unite = systeme.unite(pid)
    return unite == reglages.PAGE_UNITE or not reglages.INSTALLE and bool(reglages.ESSAI_UNITE.match(unite))


def _ecouter(ecoute, demande, vigie):
    """Une réponse venue par la socket ; None si elle ne vaut pas pour cette demande, et l'appelant sait pourquoi."""
    appel, _ = ecoute.accept()
    with appel:
        appel.settimeout(3)
        pid = struct.unpack("3i", appel.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0]
        x = json.loads(_tout(appel))
        ecrit, refus = None, RESERVEE
        if de_la_page(pid):
            refus = CHANGEE if x.get("empreinte") != demande["empreinte"] else None if vigie.attendue() else PASSEE
        if not refus:
            with contextlib.suppress(TropLong):
                ecrit = decision(demande, x)
            refus = None if ecrit else INCOMPLETE
        appel.sendall(json.dumps({"refus": refus, "appel": vigie.journal.trouver(), "double": vigie.journal.double}).encode())
        return ecrit


def _tout(prise):
    octets = b""
    while morceau := prise.recv(65536):
        octets += morceau
        if len(octets) > CORPS:
            raise ValueError("trop long")
    return octets


def _mot(x):
    """Ses mots, entiers ou pas du tout : coupés, ils diraient autre chose."""
    mot = session.propre(x) if isinstance(x, str) else ""
    if len(mot) > MOT:
        raise TropLong
    return mot


def decision(demande, x):
    """La sortie du crochet pour cette réponse ; None si elle ne répond pas à tout. Rien n'y change jamais un réglage d'autorisation."""
    if demande["outil"] == QUESTION:
        reponses = _reponses(demande["entree"].get("questions"), x.get("reponses"))
        dit = {"behavior": "allow", "updatedInput": {**demande["entree"], "answers": reponses}} if reponses else None
    elif x.get("decision") == "oui":
        dit = {"behavior": "allow"}
    elif x.get("decision") == "non":
        mot = _mot(x.get("mot"))
        dit = {"behavior": "deny", "message": REFUS + SUITE[bool(mot)] + mot}
    else:
        dit = None
    return {"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": dit}} if dit else None


def _reponses(questions, donnees):
    """{question: réponse}, comme l'écrit Claude Code : les choix, puis la réponse libre, séparés par une virgule."""
    if not isinstance(donnees, list) or not questions or len(donnees) != len(questions):
        return None
    out = {}
    for q, r in zip(questions, donnees):
        choix, autre = r.get("choix") or [], _mot(r.get("autre"))
        noms = [o["label"] for o in q["options"]]
        if any(type(k) is not int or not 0 <= k < len(noms) for k in choix) or len(set(choix)) != len(choix):
            return None
        dits = [noms[k] for k in sorted(choix)] + ([autre] if autre else [])
        if not dits or len(dits) > 1 and not q.get("multiSelect"):
            return None
        out[q["question"]] = ", ".join(dits)
    return out if len(out) == len(questions) else None  # deux fois la même question : une seule réponse la dirait


# ── La page ────────────────────────────────────────────────────────────────────────────────────


def de(nom):
    """Les demandes ouvertes de cette tâche, la plus ancienne d'abord."""
    fiches = (commun.lire_json(f) for f in glob.glob(f"{reglages.ATTENTES}/*.json"))
    return sorted((d for d in fiches if d.get("tache") == nom and _vit(d)), key=lambda d: d["t"])


def repondre(nom, ident, vue, reponse):
    """Donne cette réponse à CETTE demande, telle qu'elle a été vue (`vue` : son empreinte). None si l'agent l'a, sinon pourquoi pas."""
    if not ID_RE.match(ident or ""):
        return PASSEE
    fiche, prise = _fichiers(ident)
    demande = commun.lire_json(fiche)
    if demande.get("tache") != nom:
        return PASSEE
    if demande["empreinte"] != vue:
        return CHANGEE
    if not demande["tenue"]:
        return AILLEURS
    journal = Journal(demande["journal"], demande)
    journal.lire()
    semblables = [d for d in de(nom) if d["id"] != ident and d["tenue"] and d["outil"] == demande["outil"]]
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(5)
            s.connect(prise)
            s.sendall(json.dumps({**reponse, "empreinte": vue}, ensure_ascii=False).encode())
            s.shutdown(socket.SHUT_WR)
            dit = json.loads(_tout(s))
    except (FileNotFoundError, ConnectionRefusedError):
        return PASSEE
    except (OSError, ValueError):
        return PAS_PRISE
    if dit["refus"]:
        return dit["refus"]
    if dit.get("double") or any(d["empreinte"] == vue for d in semblables) or semblables and not dit["appel"]:
        return SEMBLABLE  # une décision va s'inscrire au journal, et rien ne dira de laquelle : même si l'autre vient de recevoir la sienne
    return None if _suivie(journal, dit["appel"]) else PAS_PRISE


def _suivie(journal, appel):
    """Claude Code note au journal la décision d'un crochet qu'il a suivie : c'est la preuve qu'elle n'est pas arrivée trop tard. Appel
    pas reconnu : une décision neuve sur un appel de cet outil est la sienne, puisque aucune autre demande n'en attendait."""
    avant = set(journal.decisions)

    def prise():
        journal.lire()
        return appel in journal.decisions if appel else bool((set(journal.decisions) - avant) & set(journal.appels))

    return session.attendre(prise, CONFIRMATION)
