#!/usr/bin/env python3
"""Consommation de jetons d'une journée (calendrier de la machine), lue dans les journaux de la machine.

    python3 -m atboard.discord.conso              # hier
    python3 -m atboard.discord.conso 2030-01-31   # un jour donné

Sources, toutes locales (rien ne sort de la machine) :
- Claude Code : le dossier de chaque compte de l'installation (`reglages.PROFILS`), sous-agents compris.
- Mistral et Gemini : ce que l'outil a noté des conversations de leurs comptes (atboard/moteurs/ecriture.py) ; des jetons, sans coût.
- Automatismes : `reglages.JOURNAL_DISCORD` (le point quotidien et les relectures tournent sans conversation enregistrée).
- Codex, s'il y a un compte ChatGPT : ses journaux (différence des compteurs cumulés de chaque session sur la journée).

Les journaux se lisent et se comptent comme partout dans l'outil : atboard/jetons/. Coût en équivalent API (tarifs publics) ; un
modèle dont le prix n'y est pas connu compte pour ses jetons, pas pour son coût. Ce qu'une journée a pris du quota d'un
abonnement ne se calcule pas d'ici : le relevé exact est la ligne « Quotas » du point quotidien. Une « reprise à froid » = une
requête qui réécrit plus de 20 000 jetons en cache plus d'une heure après la précédente de sa session (cache expiré : limite
atteinte, pause…).
"""
import collections
import datetime as dt
import json
import sys
import time

from atboard.jetons import journaux, prix
from atboard.socle import comptes as les_comptes
from atboard.socle import connecteurs, reglages

REPRISE_GAP_S = 3600
REPRISE_MIN_JETONS = 20000


def nom_de(compte):
    """Le nom sous lequel un compte paraît : le sien, et son abonnement."""
    return f'{reglages.NOMS_COMPTES[compte]} ({reglages.ABONNEMENTS[compte]})'


def jour_de(t=None):
    """Le jour du calendrier de la machine où tombe cet instant ; sans lui, aujourd'hui."""
    return dt.datetime.fromtimestamp(time.time() if t is None else t).date()


def fenetre(jour):
    """[début, fin[ de ce jour du calendrier de la machine, en UTC."""
    debut, fin = (dt.datetime.combine(j, dt.time(0)).astimezone(dt.timezone.utc) for j in (jour, jour + dt.timedelta(days=1)))
    return debut, fin


def cout(appel):
    """Coût total et coût des seules écritures de cache, en $ ; nuls si le prix du modèle n'est pas connu."""
    _, cinq, heure, _, _ = appel.nombres
    total, ecriture = (sum(prix.cout(appel.tarif, n) or (0.0,)) for n in (appel.nombres, [0, cinq, heure, 0, 0]))
    return total, ecriture


def compter(modeles, a):
    """Ajoute un appel aux compteurs de son modèle ; rend ce qu'ont coûté ses écritures de cache."""
    total, ecriture = cout(a)
    modeles[prix.modele_de(a.tarif)].update({'requetes': 1, 'jetons_traites': sum(a.nombres), 'sortie': a.nombres[4], 'usd': total, 'usd_ecriture_cache': ecriture})
    return ecriture


def claude(debut, fin):
    """Compteurs par (compte, session) : jetons et coût par modèle, reprises à froid."""
    sessions = collections.defaultdict(lambda: {'modeles': collections.defaultdict(collections.Counter), 'reprises': 0, 'reprises_usd': 0.0})
    vus = set()
    for j in journaux.conversations():
        if j.mtime < debut.timestamp():
            continue
        s = sessions[(j.compte, j.conversation)]
        precedent = None  # dernière requête de CE fichier (un sous-agent a son propre cache)
        for ligne in journaux.lignes(j.chemin):
            a = journaux.appel_claude(ligne)
            if not a or a.ident in vus or not a.quand:
                continue
            vus.add(a.ident)
            _, cinq, heure, _, _ = a.nombres
            froid = precedent is not None and a.quand - precedent > REPRISE_GAP_S and cinq + heure > REPRISE_MIN_JETONS
            precedent = a.quand
            if not debut.timestamp() <= a.quand < fin.timestamp():
                continue
            ecriture = compter(s['modeles'], a)
            if froid:
                s['reprises'] += 1
                s['reprises_usd'] += ecriture
    return sessions


def automatismes(debut, fin):
    """Ce qui tourne sans conversation enregistrée. ({compte: compteurs} du point quotidien, compteurs des relectures de Codex,
    {compte: {modèle: compteurs}} des autres relectures : par compte puis par modèle, comme une session). Une ligne au nom
    d'un compte qui n'est plus de l'installation : le point quotidien va au premier compte Claude, s'il y en a un ; une relecture ne se
    range nulle part."""
    briefs, relectures = collections.defaultdict(collections.Counter), collections.Counter()
    ici, chatgpt = les_comptes.tous(), les_comptes.de(connecteurs.CHATGPT)
    par_compte = {compte: collections.defaultdict(collections.Counter) for compte in ici if compte not in chatgpt}
    for tache, compte, quand, appels in journaux.automatismes():
        if not debut.timestamp() <= quand < fin.timestamp():
            continue
        if tache == 'brief' and compte not in ici:
            compte = reglages.COMPTE_CLAUDE
        if not compte:
            continue
        if tache != 'brief' and compte in par_compte:
            for a in appels:
                compter(par_compte[compte], a)
            continue
        if tache != 'brief' and compte not in chatgpt:
            continue
        c = briefs[compte] if tache == 'brief' else relectures
        c['executions'] += 1
        for a in appels:
            lus, _, _, relus, ecrits = a.nombres
            c.update({'usd': cout(a)[0], 'jetons_traites': sum(a.nombres), 'entree': lus + relus, 'dont_cache': relus, 'sortie': ecrits})
    return briefs, relectures, par_compte


def codex(debut, fin):
    """Sessions Codex enregistrées (interactives, exec sans --ephemeral)."""
    tot = collections.Counter()
    for j in journaux.sessions_codex():
        if j.mtime < debut.timestamp():
            continue
        suivi, dedans = {}, False
        for ligne in journaux.lignes(j.chemin):
            a = journaux.appel_codex(ligne, suivi)
            if a and debut.timestamp() <= a.quand < fin.timestamp():
                dedans, (lus, _, _, relus, ecrits) = True, a.nombres
                tot.update({'entree': lus + relus, 'dont_cache': relus, 'sortie': ecrits})
        tot['sessions'] += dedans
    return tot


def resume(jour):
    """{jour, claude: {« Nom (abonnement) »: compteurs}, autres: {« Nom (abonnement) »: jetons}, codex: {sessions, relectures}} ;
    `autres` (Mistral, Gemini, connecteurs déclarés, et le point quotidien rédigé par un compte qui n'est pas à Claude) seulement
    s'ils ont servi, `codex` seulement s'il y a un compte ChatGPT."""
    debut, fin = fenetre(jour)
    sessions = claude(debut, fin)
    comptes = collections.defaultdict(lambda: {'sessions': 0, 'requetes': 0, 'jetons_traites': 0, 'sortie': 0,
                                               'usd': 0.0, 'usd_ecriture_cache': 0.0, 'reprises_a_froid': 0,
                                               'usd_reprises_a_froid': 0.0, 'usd_par_modele': collections.Counter(), 'sans_prix': set()})
    briefs, relectures_codex, relectures = automatismes(debut, fin)  # par compte : sans conversation, mais sur son quota
    parts = [(compte, modeles) for compte, modeles in relectures.items() if modeles]
    for (compte, _), s in sessions.items():
        if not s['modeles']:
            continue
        parts.append((compte, s['modeles']))
        comptes[compte]['sessions'] += 1
        comptes[compte]['reprises_a_froid'] += s['reprises']
        comptes[compte]['usd_reprises_a_froid'] += s['reprises_usd']
    for compte, modeles in parts:
        c = comptes[compte]
        for modele, m in modeles.items():
            for k in ('requetes', 'jetons_traites', 'sortie', 'usd', 'usd_ecriture_cache'):
                c[k] += m[k]
            if modele in prix.PRIX:
                c['usd_par_modele'][modele.removeprefix('claude-')] += m['usd']
            else:
                c['sans_prix'].add(modele)
    out = {'jour': jour.isoformat(), 'claude': {}}
    for compte in reglages.PROFILS:  # dans l'ordre des réglages
        if compte not in comptes:
            continue
        c = comptes[compte]
        out['claude'][nom_de(compte)] = {
            'sessions': c['sessions'], 'requetes': c['requetes'], 'jetons_traites': c['jetons_traites'],
            'jetons_ecrits_en_sortie': c['sortie'], 'cout_usd_api': round(c['usd'], 2) if c['usd'] or not c['sans_prix'] else None,
            'part_ecritures_cache_pct': round(100 * c['usd_ecriture_cache'] / c['usd']) if c['usd'] else 0,
            'reprises_a_froid': c['reprises_a_froid'], 'cout_reprises_a_froid_usd': round(c['usd_reprises_a_froid'], 2),
            'cout_par_modele_usd': {k: round(v, 2) for k, v in c['usd_par_modele'].most_common()},
            **({'cout_inconnu': sorted(c['sans_prix'])} if c['sans_prix'] else {}),
        }
    autres = {nom_de(nom): {k: comptes[nom][k] for k in ('sessions', 'requetes', 'jetons_traites')} for nom in les_comptes.autres() if nom in comptes}
    for compte, b in briefs.items():
        dit = {'executions': b['executions'], 'jetons_traites': b['jetons_traites']}
        if les_comptes.est_claude(compte):
            out['claude'][f'Point quotidien ({les_comptes.nom(compte)})'] = {**dit, 'cout_usd_api': round(b['usd'], 2)}
        else:  # sans coût : l'outil ne connaît les prix que de Claude
            autres[f'Point quotidien ({les_comptes.nom(compte)})'] = dit
    if autres:
        out['autres'] = autres
    if les_comptes.de(connecteurs.CHATGPT):
        out['codex'] = {}
        cx = codex(debut, fin)
        if cx['sessions']:
            out['codex']['sessions'] = dict(cx)
        if relectures_codex['executions']:
            out['codex']['relectures'] = {k: relectures_codex[k] for k in ('executions', 'entree', 'dont_cache', 'sortie')}
    return out


if __name__ == '__main__':
    jour = dt.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else jour_de() - dt.timedelta(days=1)
    print(json.dumps(resume(jour), ensure_ascii=False, indent=1))
