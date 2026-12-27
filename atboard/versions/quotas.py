"""Ce qu'il reste à chaque compte, demandé à son propre outil (`claude /usage`, `codex app-server`), sans un jeton.

Un quota par compte Claude (`reglages.PROFILS`) et par compte ChatGPT, si Codex est installé sur la machine. Vibe et Antigravity ne
disent pas le leur : rien ne s'en montre."""

import json
import os
import re
import select
import subprocess
import time
from datetime import datetime, timedelta, timezone

from atboard.socle import commun, comptes, connecteurs, reglages, systeme
from atboard.versions import gardees

UNITE = f"{reglages.PREFIXE}-quota-{{}}"  # .format(compte) : chaque relevé dans son unité


def read_codex_limits(limit=15, compte=connecteurs.CODEX):
    """Les fenêtres de quota de ce compte ChatGPT, demandées à `codex app-server` (aucun jeton consommé). Dans sa propre unité : ses
    100 Mio tiendraient mal dans les 300 du service, et systemd l'arrête à l'échéance quoi qu'il arrive. La réponse porte
    l'identifiant du compte : elle ne va jamais au journal."""
    codex = systeme.codex()
    if not codex:
        return None
    unite = UNITE.format(compte)
    cmd = ["systemd-run", f"--unit={unite}", "--collect", "--quiet", "--pipe", "--wait", f"--slice={reglages.SLICE}",
           "-p", f"RuntimeMaxSec={limit}", "-p", "MemoryMax=300M", f"--setenv=HOME={reglages.DOMICILE}",
           f"--setenv=PATH={os.path.dirname(codex)}:/usr/local/bin:/usr/bin:/bin",
           *(f"--setenv={k}={v}" for k, v in systeme.variables(compte).items()), codex, "app-server"]  # fmt: skip
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
    send = lambda message: proc.stdin.write(json.dumps(message).encode() + b"\n")  # noqa: E731
    end, pending = time.monotonic() + limit, b""
    try:
        send({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "atboard-versions", "version": "1"}}})
        while (left := end - time.monotonic()) > 0 and select.select([proc.stdout], [], [], left)[0]:
            chunk = os.read(proc.stdout.fileno(), 65536)
            if not chunk:
                break
            *lines, pending = (pending + chunk).split(b"\n")
            for message in map(json.loads, filter(None, lines)):
                if message.get("id") == 1:
                    send({"method": "initialized"})
                    send({"id": 2, "method": "account/rateLimits/read"})
                elif message.get("id") == 2:
                    return (message.get("result") or {}).get("rateLimits")
        return None
    finally:
        proc.stdin.close()  # il s'arrête quand plus personne ne lui parle
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            subprocess.run(["systemctl", "stop", unite], capture_output=True, timeout=20)
            proc.kill()
            proc.wait()
        proc.stdout.close()


def codex_quota(limits, now):
    """Chaque fenêtre se reconnaît à sa durée (la semaine, les 5 h), pas à sa place : elle change selon l'abonnement."""
    out = {"releve": int(now)}
    for w in (limits.get("primary"), limits.get("secondary")):
        if isinstance(w, dict) and isinstance(w.get("usedPercent"), (int, float)) and isinstance(w.get("resetsAt"), (int, float)):
            key = "semaine" if (w.get("windowDurationMins") or 0) >= 1440 else "fenetre"
            out[key], out[f"{key}_fin"] = w["usedPercent"], int(w["resetsAt"])
    return out if len(out) > 1 else None


def read_claude_usage(account, limit=45):
    """Ce que répond la commande `/usage` de Claude pour ce compte : l'outil la traite lui-même, sans appel au modèle (0 jeton).
    Dans sa propre unité, comme Codex, et sans laisser de conversation derrière elle."""
    dossier = systeme.dossier_claude(account)  # None : le dossier que Claude Code prend de lui-même
    profile = [f"--setenv=CLAUDE_CONFIG_DIR={dossier}"] if dossier else []
    done = subprocess.run(["systemd-run", f"--unit={UNITE.format(account)}", "--collect", "--quiet", "--pipe", "--wait", f"--slice={reglages.SLICE}",
                           "-p", f"RuntimeMaxSec={limit}", "-p", "MemoryMax=700M", "-p", "WorkingDirectory=/run", f"--setenv=HOME={reglages.DOMICILE}",
                           f"--setenv=PATH={os.path.dirname(reglages.CLAUDE)}:/usr/local/bin:/usr/bin:/bin", *profile,
                           reglages.CLAUDE, "-p", "/usage", "--output-format", "json", "--no-session-persistence"],
                          capture_output=True, text=True, timeout=limit + 15, stdin=subprocess.DEVNULL)  # fmt: skip
    return str(json.loads(done.stdout).get("result") or "") if done.returncode == 0 else ""


USAGE_RE = re.compile(r"^Current (session|week \((?:all models|[A-Z][\w .-]*)\)): (\d+(?:\.\d+)?)% used(?:.*?resets (?:([A-Z][a-z]{2}) (\d{1,2}), )?(\d{1,2})(?::(\d{2}))?([ap])m \(UTC\))?", re.M)


def claude_usage(text, now):
    """Les limites lues dans le texte de `/usage` : « Current week (all models): 63% used · resets Jan 15, 9am (UTC) ». Une
    semaine au nom d'un modèle (« Current week (Fable) ») est la limite de ce modèle, rangée sous `modeles`."""
    out, today = {"releve": int(now)}, datetime.fromtimestamp(now, timezone.utc)
    for kind, used, month, day, hour, minute, half in USAGE_RE.findall(text):
        key, modele, value = "fenetre" if kind == "session" else "semaine", kind[6:-1], float(used) if "." in used else int(used)
        if hour:
            end = today.replace(hour=int(hour) % 12 + (12 if half == "p" else 0), minute=int(minute or 0), second=0, microsecond=0)
            if month:
                end = end.replace(month="JanFebMarAprMayJunJulAugSepOctNovDec".index(month) // 3 + 1, day=int(day))
                end = end.replace(year=end.year + 1) if (today - end).days > 180 else end
            elif end <= today:  # l'heure seule : la prochaine
                end += timedelta(days=1)
            if modele not in ("", "all models"):
                out.setdefault("modeles", {})[modele] = {"semaine": value, "semaine_fin": int(end.timestamp())}
                continue
            out[f"{key}_fin"] = int(end.timestamp())
        elif key == "semaine" or value:  # sans date de remise à zéro, le chiffre ne dit pas jusqu'à quand il vaut
            continue
        out[key] = value
    return out if len(out) > 1 else None


_releves = {}  # {compte: dernier relevé demandé à son outil}
_essai = {"quand": None}


def chez_codex():
    """Les comptes ChatGPT dont le quota se relève : aucun si Codex n'est pas sur la machine, rien n'est alors demandé, ni dit."""
    siens = comptes.de(connecteurs.CHATGPT)
    return siens if siens and systeme.codex() else []


def redemander():
    """Un compte vient de se connecter : le prochain relevé n'attend pas son tour."""
    _essai["quand"] = None


def refresh_quotas():
    """Les comptes l'un après l'autre (chaque outil prend quelques centaines de Mio), au plus toutes les 10 min, échec
    compris ; un appel manqué laisse le dernier relevé, avec sa date."""
    now = time.monotonic()
    if reglages.ESSAI or _essai["quand"] is not None and now - _essai["quand"] < 600:  # à l'essai : la page en service les relève déjà
        return
    _essai["quand"] = now
    for name, read in (*((acc, lambda acc=acc: codex_quota(read_codex_limits(compte=acc) or {}, time.time())) for acc in chez_codex()),
                       *((acc, lambda acc=acc: claude_usage(read_claude_usage(acc), time.time())) for acc in reglages.PROFILS)):  # fmt: skip
        try:
            found = read()
        except (OSError, ValueError, AttributeError, subprocess.SubprocessError) as exc:
            commun.dire(f"quota {name} : {type(exc).__name__}")
            continue
        if found:
            _releves[name] = found
        else:
            commun.dire(f"quota {name} : pas de réponse")
    gardees.expire_payload()


def claude_quota(account):
    """Les limites d'un compte Claude, telles que l'outil les a notées de lui-même : le repli si `/usage` ne répond pas."""
    try:
        with open(reglages.CLAUDE_STATE[account], encoding="utf-8") as f:
            usage = json.load(f)["cachedUsageUtilization"]
        out, noted = {"releve": int(usage["fetchedAtMs"] / 1000)}, usage["utilization"]
        for key, name in (("semaine", "seven_day"), ("fenetre", "five_hour")):
            w = noted.get(name) or {}
            used = w["utilization"] if w.get("utilization") is not None else w.get("utilization_precise")
            if used is not None and (w.get("resets_at") or key == "fenetre" and not used):
                out.update({key: used, **({f"{key}_fin": commun.epoch(w["resets_at"])} if w.get("resets_at") else {})})
        for limit in noted.get("limits") or []:
            model = ((limit.get("scope") or {}).get("model") or {}).get("display_name")
            if limit.get("kind") == "weekly_scoped" and model and limit.get("resets_at"):
                out.setdefault("modeles", {})[model] = {"semaine": limit["percent"], "semaine_fin": commun.epoch(limit["resets_at"])}
        return out if len(out) > 1 else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def quotas():
    """{compte: relevé}, sans les fenêtres remises à zéro depuis : leur ancien chiffre ne vaut plus rien. Une fenêtre de 5 h
    qui n'a pas encore de fin n'est pas entamée : 0 %, vrai tant que le relevé a moins de 5 h."""
    now, out = time.time(), {}
    for name in (*comptes.de(connecteurs.CHATGPT), *reglages.PROFILS):
        found = _releves.get(name) or (claude_quota(name) if name in reglages.PROFILS else None)
        if not found:
            continue
        kept = {"releve": found["releve"]}
        for key in ("semaine", "fenetre"):
            if (found.get(f"{key}_fin") or 0) > now:
                kept[key], kept[f"{key}_fin"] = found[key], found[f"{key}_fin"]
        if found.get("fenetre") == 0 and not found.get("fenetre_fin") and now - found["releve"] < 5 * 3600:
            kept["fenetre"] = 0
        models = {m: x for m, x in (found.get("modeles") or {}).items() if x["semaine_fin"] > now}
        if models:
            kept["modeles"] = models
        if len(kept) > 1:
            out[name] = kept
    return out
