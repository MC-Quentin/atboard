"""Journal de consommation des automatismes : `reglages.JOURNAL_DISCORD` (une ligne par exécution : tâche, compte ou
relecteur, modèle, jetons, coût équivalent API quand l'outil le donne, durée). Il s'écrit avec ou sans Discord : c'est là
que la page lit ce que consomment les relectures et le point quotidien, qui tournent sans conversation enregistrée."""
import datetime as dt
import json
import os

from atboard.socle import reglages

FICHIER = reglages.JOURNAL_DISCORD


def noter(tache, **champs):
    os.makedirs(os.path.dirname(FICHIER), exist_ok=True)
    ligne = {'quand': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), 'tache': tache, **champs}
    with open(FICHIER, 'a', encoding='utf-8') as f:
        f.write(json.dumps(ligne, ensure_ascii=False) + '\n')
