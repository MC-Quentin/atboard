#!/usr/bin/env python3
"""Le point quotidien du projet, publié dans le salon « brief » de son Discord (facultatif).

    python3 -m atboard.discord.brief            # rassemble, rédige, publie
    python3 -m atboard.discord.brief --essai    # affiche sans publier

Le script relève les faits sur la machine : les commits du jour, les tâches des agents et leurs PR, les idées du salon
« idees », la dernière relecture de nuit, la mémoire et le disque, les quotas des comptes, la consommation de la veille
(conso.py). Un agent (`[discord] compte`, sinon le compte par défaut ; sans outil, hors du projet pour ne pas charger son contexte)
ne fait que les mettre en forme ; s'il échoue, les faits partent tels quels. Sans salon « brief » ou sans jeton, rien n'est
rédigé ni publié : aucun jeton n'est dépensé pour un texte que personne ne lirait.

Au-dessus, ce qui attend le propriétaire et ce qui est arrivé depuis le dernier point (point.py) : écrit tel quel, jamais donné à
cet agent, qui ne peut donc ni le déformer ni le répéter.
"""
import datetime as dt
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

from atboard.discord import api, conso, point
from atboard.discord.journal import noter
from atboard.moteurs import seul
from atboard.socle import comptes, connecteurs, reglages, systeme

ROOT = reglages.MAIN
STATE = reglages.STATE_DISCORD
JOURS = ('lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche')


def sh(*args, cwd=ROOT, timeout=60):
    try:
        r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):  # un programme absent de cette machine : ce fait manque, le reste part
        return ''
    return r.stdout.strip()


def git():
    log = sh('git', 'log', '--since=24 hours ago', '--format=%h|%an|%s', reglages.BRANCHE)
    commits = [dict(zip(('sha', 'auteur', 'sujet'), l.split('|', 2))) for l in log.splitlines() if l]
    pending = sh('git', 'status', '--porcelain')
    return {'commits_24h': commits, 'fichiers_non_commites': len(pending.splitlines()) if pending else 0,
            'non_pousses': sh('git', 'rev-list', '--count', f'{reglages.ORIGINE}..{reglages.BRANCHE}') or '0'}


def idees():
    """Ce qui s'est écrit depuis 24 h dans le salon des idées, s'il y en a un ; Discord muet : aucune."""
    ident = api.salon('idees')
    if not ident or not api.token():
        return []
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=24)
    try:
        msgs = api.call('GET', f'/channels/{ident}/messages?limit=50') or []
        return [m['content'][:500] for m in reversed(msgs)
                if m.get('content') and dt.datetime.fromisoformat(m['timestamp']) > since]
    except (api.Erreur, KeyError, TypeError, ValueError) as e:
        sys.stderr.write(f'idées : {e}\n')
        return []


def relecture():
    path = f'{STATE}/relecture/derniere.md'
    if not os.path.exists(path):
        return None
    age_h = (dt.datetime.now().timestamp() - os.path.getmtime(path)) / 3600
    with open(path, encoding='utf-8') as f:
        return {'il_y_a_heures': round(age_h, 1), 'texte': f.read()[:3000]}


def quotas():
    """Parts de quota lues sur la machine : pour chaque compte Claude, ce que Claude Code en garde (rafraîchi par ses sessions
    interactives) ; pour Codex, s'il est actif, le dernier relevé de ses journaux de session."""
    out = {'claude': {}}
    for compte, fichier in reglages.CLAUDE_STATE.items():
        try:
            with open(fichier, encoding='utf-8') as f:
                cu = json.load(f)['cachedUsageUtilization']
            sd = cu['utilization']['seven_day']
            out['claude'][conso.nom_de(compte)] = {
                'semaine_pct': sd.get('utilization_precise', sd.get('utilization')), 'reinitialisation': str(sd.get('resets_at') or '')[:16],
                'releve_le': dt.datetime.fromtimestamp(cu['fetchedAtMs'] / 1000, dt.timezone.utc).isoformat(timespec='minutes')}
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            pass
    if connecteurs.CODEX not in comptes.tous():
        return out
    files = sorted(glob.glob(f'{reglages.SESSIONS_CODEX}/*/*/*/*.jsonl'), key=os.path.getmtime)
    # Relevé Codex : le dernier qui porte un quota de la semaine (`secondary`). Une entrée sans lui, ou une ligne tronquée,
    # est passée : elle ferait tomber le point entier.
    for f in reversed(files[-5:]):
        try:
            with open(f, encoding='utf-8', errors='replace') as lu:
                rl = [l for l in lu if '"rate_limits"' in l]
        except OSError:
            continue
        for ligne in reversed(rl):
            try:
                e = json.loads(ligne)
                semaine = (e['payload']['rate_limits'].get('secondary') or {}).get('used_percent')
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            if semaine is not None:
                out['codex'] = {'nom': f"Codex ({reglages.ABONNEMENTS['codex']})", 'semaine_pct': semaine, 'releve_le': str(e.get('timestamp', ''))[:16]}
                break
        if 'codex' in out:
            break
    return out


def consommation():
    try:
        return conso.resume(conso.jour_de() - dt.timedelta(days=1))
    except Exception as e:  # le point part même si un journal est illisible
        sys.stderr.write(f'conso : {e}\n')
        return None


def machine():
    with open('/proc/meminfo') as f, open('/proc/loadavg') as g:
        mem, charge = dict(re.findall(r'^(\w+):\s+(\d+) kB', f.read(), re.M)), g.read().split()[:3]
    disk = shutil.disk_usage('/')
    out = {
        'memoire_disponible_Go': round(int(mem['MemAvailable']) / 1048576, 1),
        'memoire_totale_Go': round(int(mem['MemTotal']) / 1048576, 1),
        'disque_occupe_pct': round(100 * disk.used / disk.total),
        'charge_1_5_15': charge,
    }
    if shutil.which('earlyoom'):  # la machine a ce garde-fou : ce qu'il a tué faute de mémoire
        kills = sh('journalctl', '-u', 'earlyoom', '--since', '-24h', '--no-pager', '-q')
        out['processus_tues_faute_de_memoire_24h'] = len([l for l in kills.splitlines() if re.search(r'sending (?:SIGTERM|SIGKILL)', l)])
    return out


PROMPT = """Tu rédiges le point quotidien du projet « {projet} » pour le propriétaire de son dépôt, qui le lit sur son téléphone dans Discord.
Données ci-dessous (JSON). Règles :
- français, phrases courtes, tutoiement ; aucun tableau ; titres de section en gras (**Titre**) ;
- 1 900 caractères au plus ;
- n'utilise QUE les données fournies : aucun chiffre, aucune date, aucun fait inventé ; une donnée absente ne se devine pas ;
- des faits, jamais de verdict ni de félicitations ; pas de phrase d'introduction ni de conclusion.
Sections, dans cet ordre (omets une section vide) :
1. **Chez les agents** (donnée taches_des_agents) : les PR à corriger (CI en échec ou relecture bloquante), une ligne par PR : #numéro,
   titre court, état ; puis le nombre de tâches en cours. Ce qui attend le propriétaire (une question, une PR à décider)
   est déjà écrit au-dessus de ton texte : n'en parle pas.
2. **Ce qui a changé** : les commits des dernières 24 h regroupés par sujet (préfixe du commit), en une ligne par sujet ; puis le
   nombre de fichiers non commités du dépôt principal s'il dépasse 0.
3. **Relecture de nuit** : le nombre de problèmes relevés et le plus grave, en une ligne ; rien si la relecture date de plus de 20 h.
4. **Idées reçues** : les idées du salon des idées, une ligne chacune.
5. **Machine** : mémoire disponible, disque, processus tués faute de mémoire si la donnée existe ; une ligne.
6. **Quotas** : part de la semaine utilisée par chaque compte, avec la date du relevé ; une ligne.
7. **Consommation d'hier** (donnée consommation_hier) : une ligne par compte Claude (coût équivalent API arrondi au dollar,
   modèle le plus coûteux) ; puis, si reprises_a_froid dépasse 0, leur nombre et leur coût ; puis, si la donnée `autres` existe, une
   ligne par compte (ses jetons traités, sans coût) ; puis, si la donnée existe, une ligne Codex (jetons d'entrée en millions, dont cache, et les relectures)."""


def redacteur():
    """Le compte qui met en forme : celui des réglages, sinon le compte par défaut, sinon le premier dont le programme est là ; None : aucun."""
    voulus = dict.fromkeys((reglages.DISCORD_COMPTE, reglages.COMPTE_DEFAUT, *comptes.tous()))
    return next((c for c in voulus if c in comptes.tous() and systeme.pret(c) and connecteurs.peut_relire(comptes.connecteur(c))), None)


def rediger(faits):
    compte = redacteur()
    if not compte:
        return None
    # Mettre en forme : le modèle le moins cher suffit, quand on le connaît ; sinon celui que le compte prend sans choix.
    modele = 'sonnet' if comptes.est_claude(compte) and 'sonnet' in comptes.modeles(compte) else comptes.defaut(compte)['modele']
    os.makedirs(STATE, exist_ok=True)
    debut = time.time()
    try:
        r = seul.demander(compte, STATE, PROMPT.format(projet=reglages.PROJET) + '\n\n' + json.dumps(faits, ensure_ascii=False, indent=1), outils=False, modele=modele, delai=600)
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError) as e:
        sys.stderr.write(f'point quotidien ({compte}) : {type(e).__name__} : {str(e)[:300]}\n')
        return None
    fait = r.code == 0 and not r.erreur and bool(r.texte)
    noter('brief', ok=fait, compte=compte, duree_s=round(time.time() - debut), modeles=r.modeles, jetons=r.jetons, cout_usd_api=r.cout, essai='--essai' in sys.argv)
    if not fait:
        sys.stderr.write(f'point quotidien ({compte}) : code {r.code} {(r.erreur or r.plainte)[:500]}\n')
    return r.texte if fait else None


def _consomme(v):
    """Un coût ; « plus de » quand un modèle n'a pas de prix ici ; ses jetons quand aucun n'en a."""
    if v['cout_usd_api'] is None:
        return f"{v['jetons_traites'] / 1e6:.0f} M jetons"
    return ('plus de ' if v.get('cout_inconnu') else '') + f"{v['cout_usd_api']:.0f} $"


def brut(faits):
    """Les faits tels quels, quand personne ne les a mis en forme."""
    taches_ = faits.get('taches_des_agents') or []
    avec_pr = [t for t in taches_ if t.get('pr')]
    lignes = [f"**Chez les agents** : {len(avec_pr)} PR en cours, {len(taches_) - len(avec_pr)} tâche(s) sans PR."]
    lignes += [f"- #{t['pr']} {t.get('titre', '')}" + ''.join(f' — {x}' for x in [t.get('ci'), *(t.get('a_faire') or [])] if x) for t in avec_pr[:5]]
    lignes.append(f"**Ce qui a changé** : {len(faits['git']['commits_24h'])} commit(s) en 24 h, "
                  f"{faits['git']['fichiers_non_commites']} fichier(s) non commité(s).")
    m = faits['machine']
    tues = m.get('processus_tues_faute_de_memoire_24h')
    lignes.append(f"**Machine** : {m['memoire_disponible_Go']} Go libres sur {m['memoire_totale_Go']}, disque {m['disque_occupe_pct']} %"
                  + (f', {tues} processus tué(s) faute de mémoire.' if tues else '.'))
    c = faits.get('consommation_hier') or {}
    dits = {**(c.get('claude') or {}), **{k: {**v, 'cout_usd_api': None} for k, v in (c.get('autres') or {}).items()}}
    if dits:
        lignes.append("**Consommation d'hier** (équivalent API) : " + ', '.join(f'{k} {_consomme(v)}' for k, v in dits.items()) + '.')
    return '\n'.join(lignes)


def taches():
    """Tâches des agents (worktrees, PR, CI, relecture) : `atboard taches --json` (atboard/taches/liste.py)."""
    try:
        rows = json.loads(sh(sys.executable, reglages.COMMANDE, 'taches', '--json', timeout=120) or '[]')
    except ValueError:
        return None
    garde = ('nom', 'compte', 'session', 'pr', 'pr_etat', 'brouillon', 'titre', 'ci', 'relecture', 'risque', 'a_faire', 'modifies')
    return [{k: r[k] for k in garde if r.get(k) not in (None, '')} for r in rows]


def attend():
    """Ce qui attend le propriétaire (atboard/pr/decider.py), ou None : illisible. Dans un autre processus, comme `taches` : ce dossier
    ne dépend pas des PR, ce sont elles qui publient ici."""
    try:
        fait = subprocess.run([sys.executable, '-m', 'atboard.pr.decider'], cwd=reglages.OUTIL, capture_output=True, text=True, timeout=180,
                              env={**os.environ, 'ATBOARD_CONFIG': reglages.CONFIG or ''})
        return json.loads(fait.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        sys.stderr.write(f'ce qui attend : {type(e).__name__}\n')
        return None


def main():
    essai = '--essai' in sys.argv
    if not essai and not api.pret('brief'):
        print('Discord : salon « brief » ou jeton non réglé, rien à publier.', file=sys.stderr)
        return
    now = dt.datetime.now()
    vu = attend()
    tete, compte_rendu = point.tete('matin', vu)
    a_lui = {p['numero'] for p in (vu or {}).get('prs', ())}
    siennes = [t for t in taches() or [] if t.get('pr') not in a_lui]
    faits = {'date': f"{JOURS[now.weekday()]} {now.strftime('%d/%m/%Y')}", 'projet': reglages.PROJET, 'git': git(), 'taches_des_agents': siennes,
             'idees': idees(), 'relecture_de_nuit': relecture(), 'machine': machine(), 'quotas': quotas(), 'consommation_hier': consommation()}
    texte = rediger(faits) or brut(faits)
    message = f"## Brief du {JOURS[now.weekday()]} {now.strftime('%d/%m')}\n" + (f'{tete}\n' if tete else '') + texte
    os.makedirs(f'{STATE}/brief', exist_ok=True)
    with open(f"{STATE}/brief/{now.strftime('%Y-%m-%d')}.md", 'w', encoding='utf-8') as f:
        f.write(message + '\n')
    if essai:
        print(message)
        print(f'\n[{len(message)} caractères]')
        return
    try:
        api.publier('brief', message)
    except api.Erreur as exc:
        raise SystemExit(f'Discord : {exc}') from None
    compte_rendu()


if __name__ == '__main__':
    main()
