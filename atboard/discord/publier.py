#!/usr/bin/env python3
"""Publie un texte dans un salon Discord du projet.

    python3 -m atboard.discord.publier taches < message.md
    python3 -m atboard.discord.publier alertes "Disque à 91 %"
    python3 -m atboard.discord.publier --sonne taches "Viens voir"     # mentionne le propriétaire

Salon = une clé de `[discord.salons]` des réglages : taches, alertes, brief, relecture, idees, ou une clé que le projet
ajoute pour ses modules. Découpe sous 2 000 caractères, aux fins de ligne ; sans --sonne, aucune mention ne notifie personne.
Salon ou jeton non réglé : rien n'est publié, la commande le dit et finit sans erreur.
"""
import sys

from atboard.discord import api
from atboard.socle import reglages


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    sonne, argv = argv[:1] == ['--sonne'], argv[argv[:1] == ['--sonne']:]
    if not argv:
        raise SystemExit(__doc__)
    texte = ' '.join(argv[1:]) if len(argv) > 1 else sys.stdin.read()
    if not texte.strip():
        raise SystemExit('Texte vide : rien publié.')
    if not api.pret(argv[0]):
        print(f'Discord : salon « {argv[0]} » ou jeton ({reglages.DISCORD_ENV}) non réglé, rien publié.', file=sys.stderr)
        return
    try:
        api.publier(argv[0], texte, sonne)
    except api.Erreur as exc:
        raise SystemExit(f'Discord : {exc}') from None


if __name__ == '__main__':
    main()
