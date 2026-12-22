"""Lancer un relecteur en lecture seule ; reconnaître un quota épuisé.

Les relecteurs d'une installation (`reglages.RELECTEURS`) sont ses comptes, quel que soit leur connecteur. Un compte ne relit que si
son programme est sur la machine (`systeme.pret`) : sans lui, on le dit, rien d'autre ne casse. Chacun a sa façon d'être tenu en
lecture : un bac à sable pour Codex, une liste d'outils permis pour les autres."""

import datetime as dt
import json
import os
import re
import subprocess
import tempfile

from atboard.moteurs import faits, vibe
from atboard.relecture import consignes
from atboard.socle import comptes, connecteurs, depot, reglages, systeme


class QuotaEpuise(Exception):
    def __init__(self, jusqu_a, message):
        super().__init__(message)
        self.jusqu_a = jusqu_a


def disponibles():
    """{relecteur: nom} de ceux qui peuvent relire ici : ceux dont le programme est installé."""
    return {r: nom for r, nom in reglages.RELECTEURS.items() if systeme.pret(r)}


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


def epuise(compte, sortie):
    return QuotaEpuise(fin_de_quota(sortie), f"quota de {reglages.RELECTEURS.get(compte, compte)} épuisé")


def lancer_codex(dossier, prompt, schema, out, compte=connecteurs.CODEX):
    codex = systeme.codex()
    if not codex:
        raise RuntimeError("Codex n'est pas installé sur cette machine (`[outils] codex` des réglages, ou `[codex] actif = false`)")
    r = subprocess.run([codex, "exec", "--json", "--sandbox", "read-only", "--ephemeral", "-C", dossier,
                        "--output-schema", schema, "-o", out, prompt],
                       cwd=dossier, capture_output=True, text=True, timeout=1800, stdin=subprocess.DEVNULL,
                       env={**systeme.env_agent(compte), "OTEL_EXPORTER_OTLP_METRICS_TEMPORALITY_PREFERENCE": "delta"})  # fmt: skip
    usage = [json.loads(l).get("usage") for l in r.stdout.splitlines() if l.startswith("{") and '"usage"' in l]
    sortie = (r.stdout + "\n" + r.stderr)
    if r.returncode != 0 or not os.path.exists(out):
        if quota_message(sortie):
            raise epuise(compte, sortie)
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
            raise epuise(compte, sortie)
        raise RuntimeError(f"claude -p ({compte}) : {(data.get('result') or r.stderr or r.stdout).strip()[-300:]}")
    u = data.get("usage") or {}
    return rel, [{"input_tokens": u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0),
                  "cached_input_tokens": u.get("cache_read_input_tokens", 0), "output_tokens": u.get("output_tokens", 0),
                  "cout_usd": data.get("total_cost_usd"), "modeles": data.get("modelUsage")}]  # fmt: skip


def valide(rel):
    """Cette relecture a la forme demandée : tous les programmes ne la garantissent pas."""
    voulu = consignes.SCHEMA["properties"]["remarques"]["items"]
    permis = {k: x["enum"] for k, x in voulu["properties"].items() if "enum" in x}
    return isinstance(rel, dict) and isinstance(rel.get("resume"), str) and isinstance(rel.get("remarques"), list) and all(
        isinstance(r, dict) and all(isinstance(r.get(k), str) and r[k] in permis.get(k, (r[k],)) for k in voulu["required"]) for r in rel["remarques"])  # fmt: skip


def en_json(texte):
    """L'objet JSON d'une réponse, même entouré de mots ou d'un bloc de code ; None sans objet."""
    debut, fin = texte.find("{"), texte.rfind("}")
    try:
        return json.loads(texte[debut : fin + 1]) if 0 <= debut < fin else None
    except ValueError:
        return None


def _lancer(compte, commande, dossier):
    """Ce que rend le programme de ce compte, dans ce dossier."""
    programme = systeme.programme(comptes.connecteur(compte))
    if not programme:
        raise RuntimeError(f"{connecteurs.CONNECTEURS[comptes.connecteur(compte)].agent} n'est pas installé sur cette machine")
    return subprocess.run([programme, *commande], cwd=dossier, capture_output=True, text=True, timeout=1800, stdin=subprocess.DEVNULL, env=systeme.env_agent(compte))


def _rendre(compte, rel, r, erreur, jetons):
    if valide(rel) and not erreur and r.returncode == 0:  # une réponse bien formée ne vaut rien d'un programme qui a échoué ensuite
        return rel, [jetons]
    if quota_message(f"{erreur}\n{r.stderr}"):
        raise epuise(compte, f"{erreur}\n{r.stderr}")
    dit = erreur or ((r.stderr.strip()[-300:] or f"arrêté avec le code {r.returncode}") if r.returncode else "sa réponse n'a pas la forme demandée")
    raise RuntimeError(f"{reglages.RELECTEURS.get(compte, compte)} : {dit[:300]}")


# Sans terminal, Antigravity refuse ce qu'il faudrait autoriser : tout ce qui n'est pas ici.
LECTURE_AGY = {"permissions": {"allow": ["read_file(*)", "command(git diff)", "command(git log)", "command(git show)", "command(rg)"], "deny": ["write_file(*)"]}}


def lancer_antigravity(compte, dossier, prompt):
    r = _lancer(compte, ["-p", prompt, "--output-format", "json", "--json-schema", json.dumps(consignes.SCHEMA), "--settings", json.dumps(LECTURE_AGY)], dossier)
    data = en_json(r.stdout) or {}
    u = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    relus = faits.entier(u.get("cache_read_tokens"))
    jetons = {"input_tokens": max(0, faits.entier(u.get("input_tokens")) - relus), "cached_input_tokens": relus, "output_tokens": faits.entier(u.get("output_tokens")) + faits.entier(u.get("thinking_tokens"))}
    return _rendre(compte, data.get("structured_output") or en_json(str(data.get("response") or "")), r, str(data.get("error") or ""), jetons)


SANS_SHELL = """

Tu n'as pas de terminal : ce que rendrait `git diff` est déjà dans le fichier `{diff}`, à la racine du dossier courant. Ta DERNIÈRE
réponse est un seul objet JSON, sans un mot autour, conforme à ce schéma :
{schema}"""


def lancer_vibe(compte, dossier, prompt, depuis):
    """Vibe n'a ni bac à sable de lecture ni schéma de réponse : seuls ses outils de lecture restent, le diff lui est donné en
    fichier (`depuis` : le commit d'où il part), et la forme de sa réponse est vérifiée ici."""
    # Un nom que la PR ne peut pas deviner, et un fichier que personne d'autre n'a créé : un lien qu'elle y aurait mis ferait écrire ailleurs.
    ouvert, chemin = tempfile.mkstemp(prefix="atboard-relecture-", suffix=".diff", dir=dossier)
    with open(ouvert, "w", encoding="utf-8") as f:
        f.write(depot.git("diff", f"{depuis}..HEAD", cwd=dossier))
    demande = prompt + SANS_SHELL.format(diff=os.path.basename(chemin), schema=json.dumps(consignes.SCHEMA, ensure_ascii=False))
    with tempfile.TemporaryDirectory() as sortie:
        r = _lancer(compte, ["-p", demande, "--output", "streaming", "--output-dir", sortie, "--trust", "--workdir", dossier, "--enabled-tools", "read_file", "--enabled-tools", "grep"], dossier)
        lecture = vibe.Lecture(sortie)
        dits = [f for ligne in r.stdout.splitlines() for f in lecture.lire(ligne)] + lecture.finir(r.returncode, r.stderr)
    textes = [f.texte for f in dits if isinstance(f, faits.Texte)]
    usage = next((f for f in dits if isinstance(f, faits.Usage)), faits.Usage(0, 0, 0))
    erreur = next((f.texte for f in dits if isinstance(f, faits.Erreur)), "")
    return _rendre(compte, en_json(textes[-1]) if textes else None, r, erreur, {"input_tokens": usage.lus, "cached_input_tokens": usage.relus, "output_tokens": usage.ecrits})


def lancer(compte, dossier, prompt, depuis):
    """(la relecture, ses jetons) de ce compte. `depuis` : le commit d'où part le diff à lire."""
    voulu = comptes.connecteur(compte)
    if voulu == connecteurs.CLAUDE:
        return lancer_claude(compte, dossier, prompt)
    if voulu == connecteurs.CHATGPT:
        with tempfile.TemporaryDirectory() as tmp:
            schema, out = f"{tmp}/schema.json", f"{tmp}/sortie.json"
            with open(schema, "w") as f:
                json.dump(consignes.SCHEMA, f)
            return lancer_codex(dossier, prompt, schema, out, compte)
    return lancer_antigravity(compte, dossier, prompt) if voulu == connecteurs.GEMINI else lancer_vibe(compte, dossier, prompt, depuis)
