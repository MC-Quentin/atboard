"""Ce qu'une tâche dépense, et les deux seuils du propriétaire : une alerte, l'agent continue ; un arrêt, il attend sa décision. Et ce qu'il
reste au compte qui la porte : prévenir avant qu'il n'arrive au bout.

    etat.py      ce que l'outil retient de chaque tâche : l'alerte donnée, l'arrêt en cours, ce qui a été accordé
    regle.py     où en est une tâche devant ces seuils, et les mots pour le dire
    veiller.py   à la suite du relevé des jetons : prévenir, arrêter, vérifier que l'arrêt a pris
    quota.py     à la suite aussi : un compte au travail arrive au bout de son quota, et qui pourrait prendre la suite
    accord.py    la suite : le propriétaire accorde une tranche ; personne d'autre ne relance une tâche arrêtée"""
