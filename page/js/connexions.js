// Les réglages : les comptes que l'outil fait travailler (Claude, ChatGPT, GitHub), et s'y connecter. Le programme officiel de
// chacun fait la connexion ; la page montre le lien et le code qu'il donne, et lui passe celui que Claude demande de recoller.
import { $, busy, esc, fail, toast } from './base.js';
import { openSheet } from './fiche.js';
import { ICON } from './icones.js';
import { api, post } from './reseau.js';
import { cap, dayMonth } from './textes.js';

const CHEZ = { claude: 'Claude', codex: 'ChatGPT', github: 'GitHub' };
const SUIVI = 2000, BIENTOT = 7 * 86400; // ms entre deux regards sur une connexion en cours ; s avant une fin qui se dit

let lus = null, demande = '', suivi = null; // les comptes ; celui dont on demande confirmation ; le prochain regard
const ouverts = () => $('#connexions');
const compte = (id) => (lus || []).find((x) => x.id === id);
const enCours = (x) => x.en_cours && ['depart', 'attente', 'verifie'].includes(x.en_cours.etat);

function etatDe(x) { // [le point, le mot]
  if (x.absent) return ['gris', 'Programme absent de la machine'];
  if (x.inconnu) return ['gris', 'État inconnu'];
  if (!x.connecte) return ['ko', 'Pas connecté'];
  const fin = x.fin && x.fin - Date.now() / 1000 < BIENTOT ? `expire le ${dayMonth(x.fin)}` : '';
  return ['', [x.genre === 'claude' ? `Claude ${cap(x.offre || '')}`.trim() : x.offre === 'clé d\'API' ? 'Connecté par une clé d\'API' : x.qui ? '' : 'Connecté', x.qui, fin].filter(Boolean).join(' · ')];
}

const lien = (c, x, cls = '') => `<a class="btn ${cls}" href="${esc(c.lien)}" target="_blank" rel="noopener noreferrer">Ouvrir ${CHEZ[x.genre]} ${ICON.ext}</a>`;
const annuler = (x) => `<button class="btn sec" data-abandonner="${esc(x.id)}">Annuler</button>`;
const attend = (mot) => `<div class="suivi" role="status"><span class="tourne"></span>${mot}</div>`;

function pasDe(x) { // ce qu'il reste à faire pour ce compte
  const c = x.en_cours;
  if (demande === x.id) return `<div class="pas"><p>La connexion actuelle à ${CHEZ[x.genre]} s'efface dès le départ.</p><div class="actions"><button class="btn" data-confirmer="${esc(x.id)}">Continuer</button>${annuler(x)}</div></div>`;
  if (!c) return '';
  if (c.etat === 'ratee') return `<div class="pas refus" role="alert">${esc(c.erreur)}</div>`;
  if (c.etat === 'depart') return `<div class="pas">${attend('Demande du lien')}<div class="actions">${annuler(x)}</div></div>`;
  if (c.etat === 'verifie') return `<div class="pas">${attend('Vérification')}</div>`;
  if (c.etat !== 'attente') return '';
  if (c.a_recoller) return `<div class="pas"><p>Le compte ouvert dans ton navigateur sera connecté. Claude te donne ensuite un code à coller ici.</p>${lien(c, x)}
    <input id="recolle" aria-label="Code donné par Claude" placeholder="Code" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="done">
    <div class="actions"><button class="btn" data-recoller="${esc(x.id)}">Valider</button>${annuler(x)}</div></div>`;
  return `<div class="pas"><p>Copie ce code, puis donne-le à ${CHEZ[x.genre]}.</p><div class="court"><b>${esc(c.code)}</b><button class="btn sec sm" data-copier="${esc(c.code)}">Copier</button></div>
    ${lien(c, x)}${attend('En attente de ta confirmation')}<div class="actions">${annuler(x)}</div></div>`;
}

function rendre() {
  if (!ouverts()) return;
  const h = !lus ? attend('Lecture des comptes') : lus.map((x) => {
    const [point, mot] = etatDe(x), libre = !x.absent && !enCours(x) && demande !== x.id;
    return `<div class="raccord"><div class="rang"><span class="dot ${point}"></span><span class="grow"><b>${esc(x.nom)}</b><small class="${point === 'ko' ? 'ko' : ''}">${esc(mot)}</small></span>
      ${libre ? `<button class="btn ${x.connecte ? 'sec ' : ''}sm" data-connecter="${esc(x.id)}">${x.connecte ? 'Reconnecter' : 'Connecter'}</button>` : ''}</div>${pasDe(x)}</div>`;
  }).join('');
  if (h !== rendre.html) ouverts().innerHTML = rendre.html = h; // le code qu'on est en train de coller n'est pas effacé
}

async function lire() {
  const r = await api('connexions').catch(() => null);
  if (!ouverts()) return;
  if (!r || !r.ok) return fail((r && r.body.erreur) || 'Service injoignable');
  lus = r.body.comptes;
  rendre();
  regarder();
}

export function ouvrirReglages() {
  demande = rendre.html = '';
  openSheet('<div class="kicker">Réglages</div><h3 id="sheet-title">Comptes connectés</h3>', `<div id="connexions"></div>
    <section class="bloc"><h4>Affichage</h4><div class="rang"><span class="grow"><b>Organiser la page</b><small>Taille et place des blocs, sur cet écran</small></span><button class="btn sec sm" data-act="organiser">Organiser</button></div></section>`);
  rendre();
  lire();
}

// Tant qu'une connexion attend, la page regarde où elle en est ; fiche fermée, elle s'arrête, et reprend à la prochaine ouverture.
function regarder() {
  clearTimeout(suivi);
  if (!(lus || []).some(enCours)) return;
  suivi = setTimeout(async () => {
    if (!ouverts()) return;
    for (const x of lus.filter(enCours)) {
      const r = await api(`connexions/${x.id}`).catch(() => null);
      if (r && r.ok && enCours(x)) poser(x, r.body.connexion);
    }
    regarder();
  }, SUIVI);
}

function poser(x, connexion) {
  x.en_cours = connexion;
  if (connexion && connexion.etat === 'faite') {
    toast(`${x.nom} : connecté`);
    x.en_cours = null;
    lire();
  }
  rendre();
}

async function envoyer(id, plus) {
  const x = compte(id), r = await post('connecter', { compte: id, ...plus }).catch(() => null);
  if (!r || !r.ok) { fail((r && r.body.erreur) || 'Service injoignable'); return false; }
  if (x) poser(x, r.body.connexion);
  regarder();
  return true;
}

export function seConnecter(id, btn) {
  const x = compte(id);
  if (!x) return;
  if (x.coupe && x.connecte) { demande = id; return rendre(); }
  return busy(btn, 'Départ', () => envoyer(id));
}

export function confirmer(id) {
  demande = '';
  return envoyer(id);
}

export function abandonner(id) {
  if (demande === id) { demande = ''; return rendre(); }
  return envoyer(id, { annuler: true });
}

export function recoller(id, btn) {
  const code = $('#recolle').value.trim();
  if (!code) return $('#recolle').focus();
  return busy(btn, 'Vérification', () => envoyer(id, { code }));
}

export async function copierCode(code) {
  try { await window.navigator.clipboard.writeText(code); toast('Code copié'); } catch { toast('Copie impossible : sélectionne le code'); }
}

document.addEventListener('keydown', (e) => { if (e.target.id === 'recolle' && e.key === 'Enter') { e.preventDefault(); $('[data-recoller]')?.click(); } });
