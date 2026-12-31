"""Ce qu'il reste à chaque compte, demandé à son propre outil (`claude /usage`, `codex app-server`), sans un jeton.

Un quota par compte Claude (`reglages.PROFILS`) et par compte ChatGPT, si Codex est installé sur la machine. Vibe et Antigravity ne
disent pas le leur : rien ne s'en montre, et rien ne s'en suppose.

Les relevés se gardent dans `reglages.QUOTAS`, des pourcentages et des heures seulement, jamais ce que l'outil a répondu : la page les
demande quand elle est ouverte, le relevé des jetons pour les comptes qui travaillent (seuils/quota.py), et chacun lit ceux de l'autre.

    {"essais": {compte: l'heure de la dernière demande, manquée ou non}, "releves": {compte: son relevé},
     "dits": {"compte/fenêtre": la remise à zéro de celle dont le propriétaire a été prévenu}}"""

import contextlib
import json
import os
import re
import select
import subprocess
import time
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

from atboard.socle import commun, comptes, connecteurs, reglages, systeme

UNITE = f"{reglages.PREFIXE}-quota-{{}}"  # .format(compte) : chaque relevé dans son unité
DELAI, PRESSE = 600, 240  # s entre deux demandes à un même compte ; la seconde, pour un compte au travail qui approche de sa limite
APPROCHE, BIENTOT = 75, 90  # % utilisés : on y regarde de plus près ; on prévient
RECENT = 7200  # s : au-delà, un relevé ne dit plus qu'un compte est libre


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


@contextlib.contextmanager
def tenir():
    """L'état, relu et réécrit d'un seul tenant : la page et le relevé des jetons l'écrivent tous les deux."""
    if not reglages.QUOTAS:  # les tests
        yield {"essais": {}, "releves": {}, "dits": {}}
        return
    dossier = os.path.dirname(reglages.QUOTAS)
    os.makedirs(dossier, mode=0o755, exist_ok=True)
    with commun.verrou(dossier, ".quotas"):
        etat = _lire()
        avant = json.dumps(etat)
        yield etat
        if json.dumps(etat) != avant:
            commun.ecrire_json(reglages.QUOTAS, etat)


def _lire():
    lu = commun.lire_json(reglages.QUOTAS) if reglages.QUOTAS else {}
    return {k: lu[k] if isinstance(lu.get(k), dict) else {} for k in ("essais", "releves", "dits")}


def chez_codex():
    """Les comptes ChatGPT dont le quota se relève : aucun si Codex n'est pas sur la machine, rien n'est alors demandé, ni dit."""
    siens = comptes.de(connecteurs.CHATGPT)
    return siens if siens and systeme.codex() else []


def redemander():
    """Un compte vient de se connecter : le prochain relevé n'attend pas son tour."""
    with tenir() as etat:
        etat["essais"].clear()


def relever(voulus=None, presse=False):
    """Demande leur quota à ces comptes (tous, sans choix), l'un après l'autre : chaque outil prend quelques centaines de Mio. Au plus
    toutes les `DELAI` s, échec compris ; `presse` : `PRESSE` pour celui qui approche de sa limite. Un appel manqué laisse le dernier
    relevé, avec sa date. Rend les comptes relevés."""
    lectures = {**{c: lambda c=c: codex_quota(read_codex_limits(compte=c) or {}, time.time()) for c in chez_codex()},
                **{c: lambda c=c: claude_usage(read_claude_usage(c), time.time()) for c in reglages.PROFILS}}  # fmt: skip
    now, faits = time.time(), []
    with tenir() as etat:  # l'heure se note avant de demander : l'autre processus ne redemande pas la même chose en même temps
        proches = {c for c in lectures if presse and (s := serree(_en_cours(etat["releves"].get(c), now))) and s.part >= APPROCHE}
        dus = [c for c in lectures if (voulus is None or c in voulus) and not 0 <= now - etat["essais"].get(c, 0) < (PRESSE if c in proches else DELAI)]
        etat["essais"].update(dict.fromkeys(dus, int(now)))
    for nom in dus:
        try:
            lu = lectures[nom]()
        except (OSError, ValueError, AttributeError, subprocess.SubprocessError) as exc:
            commun.dire(f"quota {nom} : {type(exc).__name__}")
            continue
        if not lu:
            commun.dire(f"quota {nom} : pas de réponse")
            continue
        with tenir() as etat:
            etat["releves"][nom] = lu
        faits.append(nom)
    return faits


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


def _en_cours(releve, now):
    """Ce relevé sans les fenêtres remises à zéro depuis : leur ancien chiffre ne vaut plus rien. None s'il n'en reste rien. Une fenêtre
    de 5 h qui n'a pas encore de fin n'est pas entamée : 0 %, vrai tant que le relevé a moins de 5 h."""
    if not releve:
        return None
    reste = {"releve": releve["releve"]}
    for cle in ("semaine", "fenetre"):
        if (releve.get(f"{cle}_fin") or 0) > now:
            reste[cle], reste[f"{cle}_fin"] = releve[cle], releve[f"{cle}_fin"]
    if releve.get("fenetre") == 0 and not releve.get("fenetre_fin") and now - releve["releve"] < 5 * 3600:
        reste["fenetre"] = 0
    modeles = {m: x for m, x in (releve.get("modeles") or {}).items() if x["semaine_fin"] > now}
    if modeles:
        reste["modeles"] = modeles
    return reste if len(reste) > 1 else None


def quotas():
    """{compte: relevé}, le plus récent de ce qu'on a demandé et de ce que Claude Code a noté de lui-même."""
    now, gardes, out = time.time(), _lire()["releves"], {}
    for nom in (*comptes.de(connecteurs.CHATGPT), *reglages.PROFILS):
        connus = [x for x in (gardes.get(nom), claude_quota(nom) if nom in reglages.PROFILS else None) if x]
        if connus and (vu := _en_cours(max(connus, key=lambda x: x["releve"]), now)):
            out[nom] = vu
    return out


class Limite(NamedTuple):
    part: float  # % utilisés
    fin: int  # sa remise à zéro ; 0 : pas entamée
    cle: str  # « fenetre », « semaine », ou le nom du modèle qu'elle limite
    dite: str  # « de ses 5 heures »


def serree(releve, modele=""):
    """La limite qui arrêtera ce compte la première, None si on n'en connaît aucune. Celle d'un modèle ne compte que pour qui l'emploie."""
    if not releve:
        return None
    vues = [Limite(releve[cle], releve.get(f"{cle}_fin") or 0, cle, dite) for cle, dite in (("fenetre", "de ses 5 heures"), ("semaine", "de sa semaine")) if releve.get(cle) is not None]
    vues += [Limite(x["semaine"], x["semaine_fin"], nom, f"de sa semaine avec {nom}") for nom, x in (releve.get("modeles") or {}).items() if modele and nom.split()[0].lower() in modele.lower()]
    return max(vues, key=lambda x: x.part, default=None)


def bientot(releve, modele=""):
    """La limite de ce compte sur le point de l'arrêter ; None : il a de quoi travailler, ou on n'en sait rien."""
    vue = serree(releve, modele)
    return vue if vue and vue.part >= BIENTOT else None
