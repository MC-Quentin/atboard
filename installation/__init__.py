"""L'installation d'Atboard sur une machine, pour un projet : `install.sh` et `essai.sh` n'en sont que l'entrée.

    reglages.exemple.toml   tous les réglages d'une installation, avec leur valeur par défaut
    COMPATIBILITE           les versions des programmes avec lesquelles cette version a été essayée
    systemd/, nginx.conf, pages/, pre-push
                            les gabarits de ce qui se pose sur la machine (rendre.py dit comment ils s'écrivent)
    rendre.py               les gabarits, rendus pour les réglages d'une installation
    forme.py                la configuration de nginx rendue, lue sans nginx : sa forme, ce que valent ses variables
    exemple.py              l'exemple de réglages, lu comme la liste de tous les réglages : ce qu'un fichier a d'inconnu
    prerequis.py            ce qu'il faut à la machine, et ce qui diffère de ce qui a été essayé
    epreuves.py             ce que l'outil lui demandera, essayé pour de vrai
    verifier.py             les deux, puis les comptes et les services : `install.sh --verifier`, `atboard verifier`
    crochets.py             les crochets posés dans le dépôt du projet, sans écraser les siens
    machine.py              poser un fichier, un lien, lancer une commande : pour de vrai, ou à blanc, et tout remettre
    installer.py            l'installation, étape par étape (install.sh)
    essai.py                une page à l'essai à côté de celle en service (essai.sh)
"""
