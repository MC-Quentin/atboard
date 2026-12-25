"""Client minimal de l'API Discord (REST seul), pour ce que l'outil y publie. Discord est FACULTATIF.

Le serveur et les salons viennent des réglages (`[discord]` : `serveur`, `salons = {clé = identifiant}`) ; le jeton du bot, de la
variable DISCORD_BOT_TOKEN, sinon du fichier `reglages.DISCORD_ENV` (une ligne `DISCORD_BOT_TOKEN=…`, lisible du seul compte
de l'outil). Sans salon ou sans jeton, rien n'est publié et rien n'échoue : `pret()` le dit, `publier()` ne fait rien.
Aucun identifiant n'est écrit dans le code. Marche à suivre : le README.md de ce dossier.

`publier` dit un texte et l'oublie. Un message qui se modifie ou s'efface ensuite (fils.py, questions.py) passe par `message`, `creer`,
`modifier` et `effacer` : `creer` ne le crée jamais deux fois, même quand la réponse de Discord s'est perdue.
"""
import json
import os
import re
import time
import urllib.error
import urllib.request

from atboard.socle import reglages

API = 'https://discord.com/api/v10'
# La forme que Discord demande à un bot : « DiscordBot (adresse, version) ».
UA = f"DiscordBot (atboard, {reglages.VERSION or '0'})"
LIMIT = 2000
SILENCE = 1 << 12  # SUPPRESS_NOTIFICATIONS : il s'écrit sans rien faire sonner
DISPARUS = (10003, 10008)  # salon inconnu, message inconnu
EPOQUE = 1420070400000  # les identifiants de Discord comptent les ms depuis 2015, puis 22 bits


class Erreur(RuntimeError):
    """Discord a refusé, ou n'a pas répondu : à qui appelle de dire si cela compte. `http`, `code` : ce qu'il a répondu, s'il l'a fait."""

    def __init__(self, texte, http=None, code=None):
        super().__init__(texte)
        self.http, self.code = http, code

    @property
    def refusee(self):
        """Il a dit non : rien n'a été fait. Sinon (silence, panne de son côté), on ne sait pas."""
        return self.http is not None and 400 <= self.http < 500

    @property
    def bouche(self):
        """Inutile d'insister pour ce tour : il se tait, freine, ou n'admet plus le bot."""
        return not self.refusee or self.http in (401, 403, 429)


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
            dit = e.read()
            code = re.search(rb'"code":\s*(\d+)', dit)
            raise Erreur(f'{method} {path} : {e.code} {dit[:300]!r}', e.code, int(code[1]) if code else None) from None
        except (OSError, ValueError) as e:  # réseau coupé, délai dépassé, réponse illisible
            raise Erreur(f'{method} {path} : {e}') from None
    raise Erreur(f'{method} {path} : trop de 429', 429)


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


def proprietaire():
    """L'identifiant Discord du propriétaire (`[discord] proprietaire`), ou vide : personne n'est jamais mentionné."""
    ident = reglages.DISCORD['proprietaire'].strip()
    return ident if ident.isascii() and ident.isdigit() else ''


def message(texte, sonne=False, boutons=()):
    """Le corps d'un message. `sonne` : il mentionne le propriétaire, et lui seul ; sans son identifiant, il part en silence, comme
    tous les autres. `boutons` : [(mot, adresse)] ; une adresse que Discord refuserait (un essai sans domaine) n'en fait pas un."""
    qui = proprietaire() if sonne else ''
    liens = [{'type': 2, 'style': 5, 'label': mot[:80], 'url': url} for mot, url in boutons
             if re.match(r'https?://(?!localhost\b)[^\s]+$', url or '') and len(url) <= 512]
    return {'content': f'<@{qui}> {texte}' if qui else texte, 'allowed_mentions': {'parse': [], **({'users': [qui]} if qui else {})},
            'components': [{'type': 1, 'components': liens[:5]}] if liens else [], 'flags': 0 if qui else SILENCE}


def publier(cle, texte, sonne=False):
    """Publie dans un salon (sa clé dans `[discord.salons]`, ou son identifiant) ; rend les messages créés. Salon non réglé
    ou jeton absent : rien n'est publié, la liste est vide. Discord qui refuse ou se tait : `Erreur`."""
    ident = salon(cle)
    if not ident or not token():
        return []
    morceaux = decouper(texte, LIMIT - 30)  # la place d'une mention
    corps = [message(m, sonne=True) if sonne and i == 0 else {'content': m, 'allowed_mentions': {'parse': []}} for i, m in enumerate(morceaux)]
    return [call('POST', f'/channels/{ident}/messages', c) for c in corps]


# ── Un message qu'on suit ──────────────────────────────────────────────────────────────────────


def _retrouver(fiche, marque):
    """Un envoi resté sans réponse est-il arrivé ? Un message du bot qui porte cette marque, écrit depuis."""
    apres = int((fiche['essai'] - 60) * 1000 - EPOQUE) << 22
    lus = call('GET', f"/channels/{fiche['salon']}/messages?limit=100&after={apres}") or []
    return next((m['id'] for m in lus if (m.get('author') or {}).get('bot') and marque in (m.get('content') or '')), None)


def creer(fiche, corps, marque, garder):
    """Crée ce message dans `fiche['salon']` et note son `id` dans la fiche, que `garder()` écrit sur le disque. Une seule fois : l'essai
    se note AVANT de partir. Si sa réponse se perd, il se cherche au tour suivant, par sa `marque` (des mots à lui, dans son texte),
    au lieu de se refaire. Vrai s'il vient d'être créé ; faux si c'est celui d'un essai passé, dont le texte a pu vieillir."""
    if fiche.get('essai'):
        fiche['id'] = _retrouver(fiche, marque)
        if fiche['id']:
            del fiche['essai']
            garder()
            return False
    fiche.setdefault('essai', time.time())
    garder()
    unique = {'nonce': f"{int(fiche['essai'] * 1000)}", 'enforce_nonce': True}  # la même demande reçue deux fois de suite par Discord
    try:
        fiche['id'] = call('POST', f"/channels/{fiche['salon']}/messages", {**corps, **unique})['id']
    except Erreur as exc:
        if exc.refusee:
            del fiche['essai']
            garder()
        raise
    del fiche['essai']
    garder()
    return True


def modifier(fiche, corps):
    """Remplace le texte d'un message ; faux s'il n'est plus là : effacé à la main, il ne se recrée pas."""
    try:
        call('PATCH', f"/channels/{fiche['salon']}/messages/{fiche['id']}", {k: v for k, v in corps.items() if k != 'flags'})
    except Erreur as exc:
        if exc.code not in DISPARUS:
            raise
        return False
    return True


def effacer(fiche, marque):
    """Efface ce message ; déjà parti, c'est fait. Un envoi resté sans réponse se cherche d'abord."""
    ident = fiche.get('id') or (_retrouver(fiche, marque) if fiche.get('essai') else None)
    if ident:
        try:
            call('DELETE', f"/channels/{fiche['salon']}/messages/{ident}")
        except Erreur as exc:
            if exc.code not in DISPARUS:
                raise
    fiche.pop('id', None)
    fiche.pop('essai', None)
