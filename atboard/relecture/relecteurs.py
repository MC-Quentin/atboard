"""Lancer un relecteur, Codex ou Claude, en lecture seule ; reconnaître un quota épuisé.

Les relecteurs d'une installation (`reglages.RELECTEURS`) : Codex s'il est actif, et un relecteur Claude par compte. Codex ne
relit que s'il est aussi installé sur la machine (`systeme.codex()`) : sans lui, on le dit, rien d'autre ne casse."""

import datetime as dt
import json
import os
import re
import subprocess

from atboard.relecture import consignes
from atboard.socle import reglages, systeme


class QuotaEpuise(Exception):
    def __init__(self, jusqu_a, message):
        super().__init__(message)
        self.jusqu_a = jusqu_a


def disponibles():
    """{relecteur: nom} de ceux qui peuvent relire ici : Codex seulement s'il est installé."""
    return {r: nom for r, nom in reglages.RELECTEURS.items() if r != "codex" or systeme.codex()}


def defaut():
    """Le relecteur pris sans choix : Codex s'il peut relire, sinon le compte par défaut."""
    return next(iter(disponibles()), reglages.COMPTE_DEFAUT)


def fin_de_quota(texte):
    """Heure de remise à zéro annoncée (« try again at 6:10 PM », « resets 7pm »…), en epoch ; sinon dans 1 h."""
    m = re.search(r"(?:at|resets?(?: at)?)\s+(\d{1,2})(?::(\d{2}))?\s*([AaPp][Mm])", texte)
    now = dt.datetime.now().astimezone()  # l'heure que dit un CLI est celle de l'horloge de la machine
    if not m:
        return (now + dt.timedelta(hours=1)).timestamp()
    h, mi = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0), int(m.group(2) or 0)
    t = now.replace(hour=h, minute=mi, second=0, microsecond=0)
    if t <= now:
        t += dt.timedelta(days=1)
    return t.timestamp() + 60


def quota_message(texte):
    return re.search(r"usage limit|rate limit|limit reached|out of (?:credits|usage)|quota", texte, re.I) is not None


def lancer_codex(dossier, prompt, schema, out):
    codex = systeme.codex()
    if not codex:
        raise RuntimeError("Codex n'est pas installé sur cette machine (`[outils] codex` des réglages, ou `[codex] actif = false`)")
    r = subprocess.run([codex, "exec", "--json", "--sandbox", "read-only", "--ephemeral", "-C", dossier,
                        "--output-schema", schema, "-o", out, prompt],
                       cwd=dossier, capture_output=True, text=True, timeout=1800, stdin=subprocess.DEVNULL,
                       env={**os.environ, "PATH": f"{os.path.dirname(codex)}:{os.environ.get('PATH', '/usr/local/bin:/usr/bin:/bin')}",  # son interpréteur est à côté de lui
                            "OTEL_EXPORTER_OTLP_METRICS_TEMPORALITY_PREFERENCE": "delta"})  # fmt: skip
    usage = [json.loads(l).get("usage") for l in r.stdout.splitlines() if l.startswith("{") and '"usage"' in l]
    sortie = (r.stdout + "\n" + r.stderr)
    if r.returncode != 0 or not os.path.exists(out):
        if quota_message(sortie):
            raise QuotaEpuise(fin_de_quota(sortie), "quota Codex épuisé")
        erreur = next((l for l in r.stderr.splitlines() if l.startswith("ERROR")), r.stderr.strip()[-300:])
        raise RuntimeError(f"codex exec : code {r.returncode} — {erreur[:300]}")
    with open(out, encoding="utf-8") as f:
        return json.load(f), [u for u in usage if u]


def lancer_claude(compte, dossier, prompt):
    """Claude Code en mode -p, outils de lecture seulement, sortie au schéma de la relecture."""
    lecture = ["Read", "Grep", "Glob", "Bash(git diff:*)", "Bash(git log:*)", "Bash(git show:*)", "Bash(rg:*)"]
    r = subprocess.run([reglages.CLAUDE, "-p", prompt, "--output-format", "json", "--json-schema", json.dumps(consignes.SCHEMA),
                        "--tools", "Read,Grep,Glob,Bash", "--allowedTools", *lecture, "--strict-mcp-config",
                        "--no-session-persistence"],
                       cwd=dossier, capture_output=True, text=True, timeout=1800, stdin=subprocess.DEVNULL, env=systeme.claude_env(compte))  # fmt: skip
    try:
        data = json.loads(r.stdout)
    except ValueError:
        data = {}
    sortie = r.stdout + "\n" + r.stderr
    rel = data.get("structured_output")
    if data.get("is_error") or not isinstance(rel, dict):
        if quota_message(sortie):
            raise QuotaEpuise(fin_de_quota(sortie), f"quota de {reglages.RELECTEURS[compte]} épuisé")
        raise RuntimeError(f"claude -p ({compte}) : {(data.get('result') or r.stderr or r.stdout).strip()[-300:]}")
    u = data.get("usage") or {}
    return rel, [{"input_tokens": u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0),
                  "cached_input_tokens": u.get("cache_read_input_tokens", 0), "output_tokens": u.get("output_tokens", 0),
                  "cout_usd": data.get("total_cost_usd"), "modeles": data.get("modelUsage")}]  # fmt: skip
