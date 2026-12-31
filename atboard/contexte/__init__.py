"""La fiche de contexte d'une tâche : ce qu'un autre agent doit savoir pour prendre la suite, tenu hors du dépôt du projet.

    fiche.py       les points que notent les agents et le propriétaire ; lire, noter, régler, corriger, dire en texte
    constats.py    ce que l'outil constate lui-même : la CI, une relecture, la validation du propriétaire ; la liste des contrôles
    passation.py   ce que reçoit l'agent qui prend la suite : la fiche, l'état de Git, puis les derniers échanges
    regles.py      les règles que le projet se donne, au commit de la tâche : ce que l'agent lit lui-même
    archives.py    ce qui reste d'une tâche dont le worktree est parti ; le ménage

Dans `<reglages.CONTEXTES>/<tâche>/`, à côté de la copie des échanges (conversations/copie.py). Aucun agent ne la rédige à part : celui
qui travaille y note une phrase au passage (`atboard noter`), et une fiche vide n'empêche rien."""
