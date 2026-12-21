#!/usr/bin/env python3
"""Prépare le serveur Discord du projet (idempotent) : crée les salons qui manquent, puis affiche les réglages à recopier.

    python3 -m atboard.discord.organiser                # les salons de l'outil, dans une catégorie « AGENTS »
    python3 -m atboard.discord.organiser --categorie OUTILS --salon taches=agents --salon idees=boite-a-idees
    python3 -m atboard.discord.organiser --essai        # dit ce qu'il créerait, sans rien créer

Il lui faut le serveur (`[discord] serveur` des réglages) et le jeton du bot (README.md de ce dossier) ; sans l'un des deux, il
le dit et ne fait rien. Il crée ce qui manque (la catégorie, les salons, leur sujet) et ne supprime, ne déplace ni ne renomme
jamais rien : un salon déjà réglé, ou qui porte déjà le nom voulu, est repris tel quel. Il n'écrit AUCUN fichier : les
identifiants vont dans les réglages de l'installation, de la main du propriétaire, jamais dans un dépôt.
"""
import argparse
import re

from atboard.discord import api
from atboard.socle import reglages

# Les salons où l'outil publie : (clé des réglages, nom par défaut, sujet). Un nom se change à la commande : --salon clé=nom.
PLAN = [
    ('taches', 'tâches', 'Tâches des agents : lancements, PR, CI, relectures, fusions ; bilan du jour.'),
    ('alertes', 'alertes', "Ce qui demande un coup d'œil : relecture impossible, quota épuisé, dépôt principal qui ne suit plus."),
    ('brief', 'brief', 'Le point quotidien : ce qui attend, ce qui a changé, la machine, les quotas.'),
    ('relecture', 'relecture', 'Chaque nuit : relecture des commits poussés sur main sans PR.'),
    ('idees', 'idées', 'Idées en vrac : le point quotidien les relit.'),
]
CATEGORIE = 'AGENTS'
TEXTE, CATEGORIE_DISCORD = 0, 4  # les types de salon de l'API


def plan(choix=()):
    """{clé: (nom, sujet)} : les salons de l'outil, renommés par « clé=nom ». Une clé de plus s'ajoute : un module du projet
    peut publier dans un salon à lui. Le nom est écrit comme Discord l'écrira (minuscules, tirets), pour le retrouver au tour suivant."""
    out = {cle: (nom, sujet) for cle, nom, sujet in PLAN}
    for c in choix:
        cle, _, nom = c.partition('=')
        cle, nom = cle.strip(), re.sub(r'\s+', '-', nom.strip().lower())
        if not re.fullmatch(r'[a-z][a-z0-9_]{0,30}', cle) or not 0 < len(nom) <= 100:
            raise SystemExit(f'--salon {c} : « clé=nom » attendu (clé en minuscules sans accent, nom de 1 à 100 caractères).')
        out[cle] = (nom, out.get(cle, ('', ''))[1])
    return out


def organiser(serveur, salons, categorie=CATEGORIE, essai=False, dire=print):
    """{clé: identifiant} des salons voulus, créés s'ils manquent. `essai` : rien n'est créé, ce qui manque vaut None."""
    existants = api.call('GET', f'/guilds/{serveur}/channels') or []
    par_id = {c['id']: c for c in existants}
    par_nom = {(c['type'], c['name']): c for c in existants}
    cat, out = par_nom.get((CATEGORIE_DISCORD, categorie)), {}
    for position, (cle, (nom, sujet)) in enumerate(salons.items()):
        ch = par_id.get(reglages.DISCORD['salons'].get(cle)) or par_nom.get((TEXTE, nom))
        if ch is None and essai:
            dire(f'à créer : #{nom} ({cle})')
        elif ch is None:
            if cat is None:
                cat = api.call('POST', f'/guilds/{serveur}/channels', {'name': categorie, 'type': CATEGORIE_DISCORD})
            ch = api.call('POST', f'/guilds/{serveur}/channels',
                          {'name': nom, 'type': TEXTE, 'topic': sujet, 'parent_id': cat['id'], 'position': position})
            dire(f'créé : #{nom} ({cle})')
        out[cle] = ch['id'] if ch else None
    return out


def en_toml(serveur, salons):
    """Le bloc à recopier dans le fichier de réglages de l'installation."""
    lignes = ['[discord]', f'serveur = "{serveur}"', '', '[discord.salons]']
    return '\n'.join(lignes + [f'{cle} = "{ident}"' for cle, ident in salons.items() if ident])


def main(argv=None):
    p = argparse.ArgumentParser(prog='python3 -m atboard.discord.organiser',
                                description='Crée les salons Discord qui manquent, puis affiche les réglages à recopier.')
    p.add_argument('--categorie', default=CATEGORIE, help='la catégorie où créer ce qui manque (créée au besoin)')
    p.add_argument('--salon', action='append', default=[], metavar='CLÉ=NOM', help='le nom du salon de cette clé')
    p.add_argument('--essai', action='store_true', help='dit ce qui serait créé, sans rien créer')
    a = p.parse_args(argv)
    salons = plan(a.salon)
    serveur = reglages.DISCORD['serveur']
    if not (serveur.isascii() and serveur.isdigit()) or not api.token():
        print(f"Discord n'est pas réglé (`[discord] serveur` de {reglages.CONFIG or 'vos réglages'}, et le jeton du bot) : rien à faire. "
              'Marche à suivre : atboard/discord/README.md.')
        return 0
    try:
        trouves = organiser(serveur, salons, a.categorie, a.essai)
    except api.Erreur as exc:
        raise SystemExit(f'Discord : {exc}') from None
    print(f'\n# À recopier dans {reglages.CONFIG or "le fichier de réglages"} :\n' + en_toml(serveur, trouves))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
