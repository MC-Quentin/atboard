"""Client minimal de l'API Discord (REST seul), pour ce que l'outil y publie. Discord est FACULTATIF.

Le serveur et les salons viennent des réglages (`[discord]` : `serveur`, `salons = {clé = identifiant}`) ; le jeton du bot, de la
variable DISCORD_BOT_TOKEN, sinon du fichier `reglages.DISCORD_ENV` (une ligne `DISCORD_BOT_TOKEN=…`, lisible du seul compte
de l'outil). Sans salon ou sans jeton, rien n'est publié et rien n'échoue : `pret()` le dit, `publier()` ne fait rien.
Aucun identifiant n'est écrit dans le code. Marche à suivre : le README.md de ce dossier.
"""
import json
import os
import time
import urllib.error
import urllib.request

from atboard.socle import reglages

API = 'https://discord.com/api/v10'
# La forme que Discord demande à un bot : « DiscordBot (adresse, version) ».
UA = f"DiscordBot (atboard, {reglages.VERSION or '0'})"
LIMIT = 2000


class Erreur(RuntimeError):
    """Discord a refusé, ou n'a pas répondu : à qui appelle de dire si cela compte."""


def token():
    """Le jeton du bot, ou None : celui de l'environnement, sinon celui du fichier des réglages."""
    if os.environ.get('DISCORD_BOT_TOKEN', '').strip():
        return os.environ['DISCORD_BOT_TOKEN'].strip()
    try:
        with open(reglages.DISCORD_ENV, encoding='utf-8') as f:
            for line in f:
                if line.startswith('DISCORD_BOT_TOKEN='):
                    return line.split('=', 1)[1].strip().strip('"\'') or None
    except OSError:
        pass
    return None


def salon(cle):
    """L'identifiant du salon réglé sous cette clé (`[discord.salons]`), ou None. Un identifiant donné tel quel passe aussi ;
    ce qui n'est pas fait de chiffres n'en est pas un, et n'ira jamais dans une adresse."""
    ident = str(reglages.DISCORD['salons'].get(cle) or cle or '')
    return ident if ident.isascii() and ident.isdigit() else None


def pret(cle):
    """Peut-on publier dans ce salon ? Il est réglé, et le bot a son jeton."""
    return bool(salon(cle) and token())


def call(method, path, body=None, tries=5):
    jeton = token()
    if not jeton:
        raise Erreur(f'aucun jeton (DISCORD_BOT_TOKEN, ou {reglages.DISCORD_ENV})')
    data = json.dumps(body).encode() if body is not None else None
    for _ in range(tries):
        req = urllib.request.Request(API + path, data=data, method=method, headers={
            'Authorization': f'Bot {jeton}', 'User-Agent': UA, 'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            if e.code == 429:
                try:
                    attente = float(json.loads(e.read() or b'{}').get('retry_after', 1))
                except (ValueError, TypeError, AttributeError):  # une page d'erreur à la place du JSON
                    attente = 1.0
                time.sleep(attente + 0.2)
                continue
            raise Erreur(f'{method} {path} : {e.code} {e.read()[:300]!r}') from None
        except (OSError, ValueError) as e:  # réseau coupé, délai dépassé, réponse illisible
            raise Erreur(f'{method} {path} : {e}') from None
    raise Erreur(f'{method} {path} : trop de 429')


def decouper(texte, limite=LIMIT):
    """Découpe aux fins de paragraphe, puis de ligne, sous la limite de Discord."""
    morceaux, courant = [], ''
    for ligne in texte.split('\n'):
        while len(ligne) > limite:
            if courant:
                morceaux.append(courant)
                courant = ''
            morceaux.append(ligne[:limite])
            ligne = ligne[limite:]
        if len(courant) + len(ligne) + 1 > limite:
            morceaux.append(courant)
            courant = ligne
        else:
            courant = f'{courant}\n{ligne}' if courant else ligne
    if courant.strip():
        morceaux.append(courant)
    return morceaux


def publier(cle, texte):
    """Publie dans un salon (sa clé dans `[discord.salons]`, ou son identifiant) ; rend les messages créés. Salon non réglé
    ou jeton absent : rien n'est publié, la liste est vide. Discord qui refuse ou se tait : `Erreur`."""
    ident = salon(cle)
    if not ident or not token():
        return []
    return [call('POST', f'/channels/{ident}/messages',
                 {'content': m, 'allowed_mentions': {'parse': []}}) for m in decouper(texte)]
