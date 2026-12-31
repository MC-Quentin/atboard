"""Le journal de Claude Code, réduit à quelques faits : qui a parlé, quand, sur quel modèle.

C'est le format interne de Claude Code, qui change d'une version à l'autre : une entrée inconnue ou illisible est passée,
jamais une erreur."""

import datetime as dt
import io
import json
import os
import re

from atboard.conversations import attentes, contenu
from atboard.moteurs.faits import A_FAIRE, ARRETE, EN_COURS, FAITE, FINI, RATE, entier
from atboard.socle import cache, comptes

BLOC = 1 << 20  # ce qui se lit d'un coup, depuis la fin du fichier : la mémoire d'une lecture tient à lui, pas à la taille du journal
PASTED = re.compile(r"</?pasted_content\b[^>]*>\n?")
INJECTE = re.compile(
    r"<(system-reminder|task-notification|ide_[a-z_]+|artifact-[a-z-]+|local-command-[a-z]+)\b[^>]*>.*?</\1>\s*", re.S)  # fmt: skip
EN_COURS_DE_TOUR = re.compile(
    r"^(?:<system-reminder>\s*)?The user sent a new message while you were working:\n(.*?)"
    r"(?:\n\n(?:This is how Claude Code|IMPORTANT:).*)?(?:\s*</system-reminder>)?$", re.S)  # fmt: skip
COMMANDE = re.compile(r"<command-name>(.*?)</command-name>(?:.*?<command-args>(.*?)</command-args>)?", re.S)
FOND_FINI = re.compile(r"<task-id>([\w-]+)</task-id>.*?<status>(\w+)</status>", re.S)  # une commande ou un sous-agent d'arrière-plan
FINS = {"completed": FINI, "failed": RATE, "killed": ARRETE, "stopped": ARRETE}  # celles d'un sous-agent, comme l'annonce les nomme
RAPPORT = "SubagentHandback"  # l'outil par lequel un sous-agent rend son dernier message
ETAPES = {"pending": A_FAIRE, "in_progress": EN_COURS, "completed": FAITE}  # comme Claude Code les nomme
REGLAGE_CLI = ("/model", "/effort")  # tapées par `regler` : un réglage, pas un message

# Ce qu'ajoutent `atboard tache`, `atboard reprendre` et `en_message` autour des mots du propriétaire (taches/lancement.py) :
# devant, UN paragraphe qui commence par « Tu reprends la tâche « », quelle qu'en soit la suite, puis les notes épinglées
# (memoire/epingles.py), la fiche de la tâche, l'état de Git (contexte/passation.py) et ce qui s'est dit avant (passation.py), chacun dans
# son bloc ; derrière, une parenthèse, et les notes épinglées après elle.
BLOCS = ("notes", "chantier", "fiche", "git", "echanges")
ATBOARD_AVANT = re.compile(rf"^(?:Tu reprends la (?:tâche|discussion) « [^\n]*\n(?:<({'|'.join(BLOCS)})>\n(?s:.*?)\n</\1>\n)*\n)?(?:Consigne :\n)?")
ATBOARD_APRES = re.compile(r"\n\n\((?:Tâche « [^»]+ », lancée par `[\w.-]+ tache`|Discussion « [^»]+ », ouverte par `[\w.-]+ discuter`)\..*$", re.S)

# Durée de vie du cache de prompt, remise à zéro à chaque appel au modèle.
CACHE_LONG, CACHE_COURT = 3600, 300


def journaux(chemin):
    """[(mtime_ns, taille, compte, fichier)] de toutes les conversations du worktree, celles de chaque compte."""
    dossier = re.sub(r"[^A-Za-z0-9]", "-", chemin.rstrip("/"))
    trouves = []
    for compte, profil in comptes.journaux().items():
        try:
            with os.scandir(f"{profil}/projects/{dossier}") as entrees:
                for e in entrees:
                    if e.name.endswith(".jsonl") and e.is_file():
                        s = e.stat()
                        trouves.append((s.st_mtime_ns, s.st_size, compte, e.path))
        except OSError:
            continue
    return trouves


def journal(chemin):
    """(compte, fichier, mtime_ns, taille) de la conversation la plus récente du worktree, ou None."""
    trouves = journaux(chemin)
    if not trouves:
        return None
    mtime, taille, compte, fichier = max(trouves)
    return compte, fichier, mtime, taille


_DEBUTS = cache.Recents()  # {fichier: heure de sa première entrée} : elle ne change plus


def debut(fichier):
    """Quand cette conversation a commencé ; None tant que rien n'y est daté."""
    if fichier not in _DEBUTS:
        with open(fichier, "rb") as f:
            for ligne in f.readlines(BLOC):
                try:
                    t = _epoch(json.loads(ligne).get("timestamp"))
                except (ValueError, AttributeError):
                    continue
                if t:
                    _DEBUTS[fichier] = int(t)
                    break
    return _DEBUTS.get(fichier)


def _epoch(horodate):
    try:
        return dt.datetime.fromisoformat(horodate.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return 0.0


def textes(contenu):
    """Le texte d'un message (str ou blocs) ; « (image) » s'il n'a que des images."""
    if isinstance(contenu, str):
        return contenu
    blocs = [b for b in contenu or [] if isinstance(b, dict)]
    texte = "\n".join(b.get("text") or "" for b in blocs if b.get("type") == "text")
    return texte if texte.strip() or not any(b.get("type") == "image" for b in blocs) else "(image)"


def humain(texte):
    """Les mots du propriétaire, sans ce que Claude Code, l'éditeur ou `atboard` mettent autour ('' : rien de lui)."""
    texte = texte.strip()
    en_cours = EN_COURS_DE_TOUR.match(texte)
    if en_cours:
        texte = en_cours.group(1)
    if texte.startswith("<command-"):  # « /compact », un skill : ce qu'il a lancé se voit ; un réglage, non
        c = COMMANDE.search(texte)
        return f"{c.group(1)} {c.group(2) or ''}".strip() if c and c.group(1) not in REGLAGE_CLI else ""
    texte = PASTED.sub("", INJECTE.sub("", texte)).strip()
    return ATBOARD_APRES.sub("", ATBOARD_AVANT.sub("", texte, count=1)).strip()


def _reponse(b, fait):
    """[[question, réponse]] : ce que le propriétaire a répondu à une demande de Claude Code, lu dans le résultat qu'en a eu l'agent."""
    donnees = fait.get("answers")
    if isinstance(donnees, dict):
        return [[str(q), str(a)] for q, a in donnees.items()]
    dit = textes(b.get("content"))
    if not b.get("is_error") or not dit.startswith(attentes.REFUS):
        return []
    mot = dit.partition(attentes.SUITE[True])[2].partition("\n\nNote: The user's next message")[0].strip()
    return [["Refusé", mot]] if mot or dit == attentes.REFUS + attentes.SUITE[False] else []


def _fond_fini(texte, t):
    """L'annonce qu'une commande ou un sous-agent d'arrière-plan a fini. Pour le second, elle dit comment, en combien de temps et avec combien
    de jetons, et elle reste quand Claude Code a effacé ses fichiers ; son rapport, lui, n'y est pas (sous_agents.py)."""
    if fini := FOND_FINI.search(texte):
        yield "fond_fini", fini[1]
        action = re.search(r"<tool-use-id>([\w-]+)</tool-use-id>.*?<summary>Agent ", texte, re.S)
        if action and fini[2] in FINS:
            lu = {cle: re.search(rf"<{cle}>(\d+)</{cle}>", texte) for cle in ("duration_ms", "subagent_tokens")}
            duree, jetons = (int(x[1]) if x else 0 for x in lu.values())
            yield "sous_agent", t, f"{action[1]}-fin", action[1], {"etat": FINS[fini[2]], "duree": duree // 1000, "jetons": jetons}


def _etapes(ident, nom, entree):
    """Les étapes que pose ou avance un appel d'outil : la liste entière (TodoWrite), ou une seule (TaskCreate, TaskUpdate). D'après la
    documentation de Claude Code (agent-sdk/todo-tracking, relevée le 31/12/2026) : ses modèles récents n'en tiennent plus d'eux-mêmes."""
    if nom == "TodoWrite":
        actif = lambda x: x["activeForm"] if x.get("status") == "in_progress" and x.get("activeForm") else x.get("content")  # noqa: E731
        yield "etapes", [[str(actif(x)), ETAPES.get(x.get("status"))] for x in entree.get("todos") or []]
    elif nom == "TaskCreate":  # son numéro n'est que dans le résultat
        yield "etape", ident, None, {"texte": entree.get("subject"), "actif": entree.get("activeForm"), "etat": A_FAIRE}
    elif nom == "TaskUpdate":  # `task_id`, `active_form` : l'outil les accepte aussi
        numero, actif, etat = entree.get("taskId") or entree.get("task_id") or entree.get("id"), entree.get("activeForm") or entree.get("active_form"), entree.get("status")
        yield "etape", None, str(numero), {"texte": entree.get("subject"), "actif": actif, "etat": ETAPES.get(etat, etat)}


def _reduire(e, laterale=False):
    """Une entrée du journal → les quelques faits utiles, en petits tuples (le journal entier pèse trop en mémoire). `laterale` : le
    journal d'un sous-agent, dont toutes les entrées sont marquées ainsi."""
    genre = e.get("type")
    if bool(e.get("isSidechain")) != laterale:
        return
    t, uid = _epoch(e.get("timestamp")), e.get("uuid")
    origine = e.get("origin") if isinstance(e.get("origin"), dict) else {}

    if genre == "assistant":
        m = e["message"]
        if m.get("model") == "<synthetic>":  # écrit par le CLI (quota épuisé, erreur de l'API), pas par l'agent
            if e.get("isApiErrorMessage"):
                yield "note", t, uid, textes(m.get("content")).strip()
            yield ("tour", "attend")
            return
        u = m.get("usage") or {}
        ecrit, lu = u.get("cache_creation_input_tokens") or 0, u.get("cache_read_input_tokens") or 0
        if e.get("moteur"):  # un autre programme que Claude Code (atboard/moteurs/) : ni cache à garder chaud, ni contexte à montrer
            yield "modele", m.get("model"), e.get("effort"), 0
            yield "appel", t, m.get("id"), 0
            ecrit = lu = 0
        else:
            yield "modele", m.get("model"), e.get("effort"), ecrit + lu + (u.get("input_tokens") or 0)
        if ecrit or lu:
            long = ((u.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0) > 0
            yield "appel", t, m.get("id"), (CACHE_LONG if long else CACHE_COURT) if ecrit else None
        yield "tour", "attend" if m.get("stop_reason") in ("end_turn", "stop_sequence", "max_tokens", "refusal") else "travaille"
        for b in m.get("content") or []:
            if b.get("type") == "text" and (b.get("text") or "").strip():
                yield "agent", t, uid, b["text"].strip(), m.get("id")
            elif b.get("type") == "tool_use":
                entree = b.get("input") or {}
                if b.get("name") == RAPPORT:
                    yield "agent", t, uid, str(entree.get("message") or "").strip(), None
                    continue
                yield "outil", t, b.get("id"), contenu.libelle(b.get("name"), entree)
                yield from _etapes(b.get("id"), b.get("name"), entree)
                if b.get("name") == "Agent":  # lancé ici ; la suite est dans ses fichiers (sous_agents.py) ou, pour un autre programme, plus bas
                    yield "delegue", t, b.get("id"), contenu.mission(entree), str(entree.get("subagent_type") or "")
                if b.get("name") == "TaskStop":
                    yield "fond_arret", b.get("id"), entree.get("task_id")
                if b.get("name") == "AskUserQuestion":
                    questions = (b.get("input") or {}).get("questions") or []
                    yield "demande", b.get("id"), " ".join(q.get("question") or "" for q in questions).strip(), questions

    elif genre == "user":
        if e.get("isCompactSummary"):
            return
        dit = e["message"].get("content")
        rendus = [b for b in dit if b.get("type") == "tool_result"] if isinstance(dit, list) else []
        if rendus:
            fait = e.get("toolUseResult") if isinstance(e.get("toolUseResult"), dict) else {}
            if isinstance(fait.get("task"), dict) and fait["task"].get("id"):
                yield "etape", rendus[0].get("tool_use_id"), str(fait["task"]["id"]), {}
            if fait.get("agentId") and fait.get("status") == "completed":  # attendu sur place : son rapport est le résultat de l'action
                yield "sous_agent", t, uid, rendus[0].get("tool_use_id"), {"etat": FINI, "resultat": textes(fait.get("content")).strip(), "duree": entier(fait.get("totalDurationMs")) // 1000, "jetons": entier(fait.get("totalTokens"))}
            yield ("rendu", [b.get("tool_use_id") for b in rendus], [b.get("tool_use_id") for b in rendus if b.get("is_error")],
                   fait.get("backgroundTaskId"), fait.get("agentId"))  # fmt: skip
            if reponses := [x for b in rendus for x in _reponse(b, fait)]:
                yield "reponse", t, uid, reponses
            return
        texte = textes(dit).strip()
        if texte.startswith("<task-notification>"):
            yield from _fond_fini(texte, t)
        if texte.startswith("[Request interrupted"):
            yield "note", t, uid, "Interrompu"
            yield "tour", "attend"
        elif e.get("isMeta") or origine.get("kind", "human") != "human":
            if origine or e.get("promptSource"):  # notification de tâche, autre agent : l'agent se remet au travail
                yield "tour", "travaille"
        else:
            # Une commande que le CLI exécute lui-même (« /compact », écrite sans origine) se montre, mais ne demande rien à
            # l'agent : aucune réponse ne viendrait rendre la session au repos. Un skill, lui, ouvre un tour (origine humaine).
            locale = texte.startswith("<command-") and not origine
            texte = humain(texte)
            if texte:
                yield "moi", t, uid, texte
                if not locale:
                    yield "tour", "travaille"

    elif genre == "attachment":  # un message envoyé pendant que l'agent travaille entre ainsi dans le tour
        a = e.get("attachment") or {}
        if not laterale and a.get("type") == "queued_command" and (a.get("origin") or {}).get("kind") == "human":
            texte = humain(textes(a.get("prompt")))
            if texte:
                yield "moi", _epoch(a.get("timestamp")) or t, uid, texte

    elif genre == "queue-operation":
        yield "file", e.get("operation"), t, e.get("content")
        yield from _fond_fini(e.get("content") or "", t)

    elif genre == "sous-agent":  # un autre programme que Claude Code (moteurs/ecriture.py), comme les étapes
        yield "sous_agent", t, uid, e["sous_agent"]["ident"], e["sous_agent"]
    elif genre == "etapes":
        yield "etapes", e["etapes"]

    elif genre == "system":
        sorte = e.get("subtype")
        if sorte == "turn_duration":
            # Tour fini, mais des sous-agents travaillent encore et le réveilleront : il n'attend personne.
            yield ("tour", "travaille", "sous_agents") if e.get("pendingBackgroundAgentCount") else ("tour", "attend")
            yield "fin", t
        elif sorte == "compact_boundary":
            yield "compaction", t, uid
        elif sorte == "bridge_status" and e.get("url"):
            yield "url", e["url"]

    elif genre == "bridge-session" and str(e.get("bridgeSessionId") or "").startswith("cse_"):
        yield "url", "https://claude.ai/code/session_" + e["bridgeSessionId"][4:]


# Les plus grosses entrées ne portent rien d'utile : les reconnaître coûte moins que les décoder.
LOURDES = tuple(b'{"type":"%s"' % g for g in (b"api-request", b"call-started", b"data-flow", b"file-history", b"last-prompt"))


def lire_faits(octets, laterale=False):
    faits = []
    for ligne in io.BytesIO(octets):  # une ligne à la fois : `split` tiendrait le bloc deux fois en mémoire
        if ligne.startswith(LOURDES) or (b'"type":"attachment"' in ligne and b'"queued_command"' not in ligne):
            continue
        try:
            faits.extend(_reduire(json.loads(ligne), laterale))
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
            continue
    return faits


def remonter(fichier, taille, assez, plafond, laterale=False):
    """Les faits du journal, lus depuis la FIN par blocs jusqu'à `assez(faits)`. Rend (faits, tout le journal lu ?)."""
    faits, fin, bloc = [], taille, BLOC
    with open(fichier, "rb") as f:
        while fin > 0:
            debut = max(0, fin - bloc)
            f.seek(debut)
            octets = f.read(fin - debut)
            coupe = octets.find(b"\n") + 1 if debut else 0  # la première ligne est entamée : pour le bloc d'avant
            if debut and (not coupe or debut + coupe >= fin):
                bloc *= 4  # une ligne plus longue que le bloc
                continue
            faits[:0] = lire_faits(memoryview(octets)[coupe:], laterale)
            fin, bloc = debut + coupe, BLOC
            if assez(faits) or taille - fin >= plafond:
                break
    return faits, fin == 0
