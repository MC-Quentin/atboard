#!/usr/bin/env python3
"""Un faux programme : ce fichier, copié sous le nom de celui dont il tient la place (claude, codex, vibe, agy, gh, ou un agent déclaré).

Il parle comme le vrai, autant que l'outil en lit, et ne joint personne. Un agent redit la fin du message et la conversation qu'il reprend :
c'est ainsi qu'on voit si elle a suivi. « Relis. » lui fait rendre une relecture. « Livre. » lui fait faire ce que fait un agent dans son
worktree, avec l'environnement qu'on lui a donné : commiter, pousser, dire ce qu'il change. S'en servent test_agents.py, et l'installation
réelle de la CI (installation_reelle.py)."""

import json
import os
import re
import signal
import subprocess
import sys
import time

RELECTURE = {"resume": "Rien de grave.", "remarques": [{"id": "R1", "titre": "Cas vide", "gravite": "mineur", "ou": "a.py:1", "texte": "t", "statut": "nouveau"}]}
VERSIONS = {"claude": "2.1.353 (Claude Code)", "codex": "codex-cli 0.177.4", "gh": "gh version 2.108.0 (2026-01-01)"}
LIVRE = "livre.txt"
PR = "/root/.faux-pr.json"  # la seule PR que connaisse le faux GitHub, si l'épreuve en pose une
LIVRER = (["git", "add", LIVRE], ["git", "commit", "-q", "-m", "Un commit d'agent"], ["git", "push", "-q", "-u", "origin", "HEAD"], ["atboard", "decrire", "Un essai", "Un fichier de plus"])
CONNECTES = (["auth", "status"], ["login", "status"], ["login", "--status"])
ID = "0a1b2c3d-0000-4000-8000-00000000abcd"


def dire(**x):
    print(json.dumps(x), flush=True)


def repondre(message, fil):
    if "Livre." in message:
        with open(LIVRE, "w", encoding="utf-8") as f:
            f.write(f"{time.time_ns()}\n")
        for commande in LIVRER:
            subprocess.run(commande, check=True, stdout=sys.stderr)
    return json.dumps(RELECTURE) if "Relis." in message else f"{message[-7:]}, {fil or 'neuf'}"


def github(args):
    """Un compte connecté, un dépôt sans PR (sauf celle de `PR`) ni version publiée."""
    if args[:2] == ["auth", "status"]:
        print(json.dumps({"hosts": {"github.com": [{"active": True, "state": "success", "login": "essai"}]}}) if "--json" in args else "Logged in to github.com")
    elif "list" in args:
        print("[]")
    elif args[:2] == ["pr", "view"] and os.path.exists(PR):
        with open(PR, encoding="utf-8") as f:
            print(f.read())
    else:
        sys.exit("gh: Not Found (HTTP 404)")


def claude_ouvert(args, apres):
    """`claude -w <tâche> … <consigne>`, dans un terminal : il demande son worktree au crochet du dépôt, y tient son journal, et reste ouvert."""
    if os.environ.get("FAUX_CLAUDE") != str(os.getpid()):  # l'outil reconnaît une session à son nom, que cache l'interpréteur
        os.environ["FAUX_CLAUDE"] = str(os.getpid())
        os.execv(sys.executable, ["claude", os.path.abspath(sys.argv[0]), *args])
    if "remote-control" not in args[:1]:
        if apres("-w"):
            with open(".claude/settings.json", encoding="utf-8") as f:
                crochet = json.load(f)["hooks"]["WorktreeCreate"][0]["hooks"][0]["command"]
            demande = json.dumps({"name": apres("-w"), "cwd": os.getcwd(), "session_id": ID})
            os.chdir(subprocess.run(crochet, shell=True, input=demande, stdout=subprocess.PIPE, text=True, check=True).stdout.strip())
        compte, ici, message = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"), os.getcwd(), args[-1]
        quand = lambda: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())  # noqa: E731
        entree = lambda n, genre, **m: {"type": genre, "uuid": f"u{n}", "sessionId": ID, "cwd": ici, "timestamp": quand(), "isSidechain": False, "message": m}  # noqa: E731
        lignes = [{**entree(1, "user", role="user", content=message), "origin": {"kind": "human"}}]
        lignes.append(entree(2, "assistant", id="m1", role="assistant", model="claude-opus-5-6", stop_reason="end_turn", usage={"input_tokens": 5, "output_tokens": 2}, content=[{"type": "text", "text": repondre(message, "")}]))
        journaux = f"{compte}/projects/{re.sub('[^A-Za-z0-9]', '-', ici)}"
        os.makedirs(journaux, exist_ok=True)
        os.makedirs(f"{compte}/sessions", exist_ok=True)
        with open(f"{journaux}/{ID}.jsonl", "a", encoding="utf-8") as f:
            f.writelines(json.dumps(x) + "\n" for x in lignes)
        with open("/proc/self/stat", encoding="utf-8") as f:
            depart = f.read().rpartition(")")[2].split()[19]
        with open(f"{compte}/sessions/{os.getpid()}.json", "w", encoding="utf-8") as f:
            json.dump({"pid": os.getpid(), "sessionId": ID, "cwd": ici, "procStart": depart, "status": "idle", "statusUpdatedAt": int(time.time() * 1000)}, f)
    while True:
        signal.pause()


def agent(nom, args):
    def apres(option):
        return args[args.index(option) + 1] if option in args else ""

    if nom == "claude" and "-p" not in args:
        return claude_ouvert(args, apres)
    message = sys.stdin.read() if nom == "claude" else apres("-p") or args[-1]
    dit = repondre(message, apres("--resume") or apres("--conversation") or apres("--session") or apres("resume"))
    relu = json.loads(dit) if "Relis." in message else None
    if nom == "claude":
        dire(result=dit, structured_output=relu, usage={})
    elif nom == "codex":
        if "-o" in args:
            with open(apres("-o"), "w", encoding="utf-8") as f:
                f.write(dit)
        dire(type="thread.started", thread_id="fil-1")
        dire(type="item.completed", item={"id": "m", "type": "agent_message", "text": dit})
        dire(type="turn.completed", usage={"input_tokens": 5, "output_tokens": 2})
    elif nom == "vibe":
        dire(session_id="fil-1", role="assistant", content=dit)
    elif nom == "agy" and apres("--output-format") == "json":
        dire(response=dit, structured_output=relu)
    elif nom == "agy":
        dire(event="init", conversation_id="fil-1", init={})
        dire(event="result", result={"status": "SUCCESS", "response": dit})
    else:
        print("\x1b[1m" + dit + "\x1b[0m")
        print("session: fil-1", file=sys.stderr)


def main(nom, args):
    if args[:1] == ["--version"]:
        return print(VERSIONS.get(nom, "1.0.0"))
    if nom == "gh":
        return github(args)
    if args[:2] in CONNECTES:
        return dire(loggedIn=True, subscriptionType="max") if nom == "claude" else print("Logged in using ChatGPT")
    return None if args[:1] == ["app-server"] else agent(nom, args)


if __name__ == "__main__":
    main(os.path.basename(sys.argv[0]), sys.argv[1:])
