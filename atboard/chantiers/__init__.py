"""Les chantiers : un objectif plus grand qu'une tâche, et les tâches qui y travaillent. Une tâche sans chantier reste le cas normal.

    registre.py      les chantiers et leurs tâches : créer, renommer, ranger, rattacher, retrouver
    transmettre.py   ce que ses tâches en reçoivent, dans une taille bornée ; ce qu'une tâche finie y laisse, au geste du propriétaire

Un chantier a un nom, la même fiche qu'une tâche (contexte/fiche.py), et la liste de ses tâches, vives et finies. Ni étapes, ni dates, ni
avancement : ce qui compte se lit dans la fiche, et chaque tâche dit déjà où elle en est. Tout tient dans un fichier par chantier
(`<reglages.CONTEXTES>/.chantiers/<id>/fiche.json`), qui survit aux worktrees de ses tâches."""
