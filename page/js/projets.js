// Le volet « Projets » des réglages : ceux que montre cette page, en ajouter un par son dépôt GitHub, en retirer un. D'un projet qui a sa
// propre adresse, la page ne sait rien (socle/voisins.py).
import { montrerAjustes } from './ajustes.js';
import { $, busy, esc, fail } from './base.js';
import { ICON } from './icones.js';
import { montrerDossiers } from './memoire.js';
import { attendre, recharger, refaire } from './parametres.js';
import { COMPTES, estClaude } from './reglages.js';
import { api, post } from './reseau.js';

const SUIVI = 3000; // ms entre deux regards sur un projet qui s'ajoute ou s'en va
let lu = null, demande = '', suivi = null, attendu = false; // attendu : un geste parti d'ici, dont la fin recharge la page

const enCours = () => !!(lu && lu.geste && lu.geste.etat === 'en_cours');

function projetHtml(p) {
  const ici = p.id === lu.ici, geste = demande === p.id ? `<div class="pas"><p>${esc(p.nom)} quitte la page et ses services s'arrêtent. Son dépôt, ses worktrees et son historique restent sur la machine.</p>
      <div class="actions"><button class="btn ko" data-regler="projet-retirer" data-id="${esc(p.id)}">Retirer</button><button class="btn sec" data-regler="projet-demander" data-id="">Annuler</button></div></div>` : '';
  return `<div class="raccord"><div class="rang"><span class="grow"><b>${esc(p.nom)}</b><small>${esc(p.github || p.depot)}</small></span>
    ${ici ? '<span class="chip">Ouvert ici</span>' : `<a class="btn sec sm" href="${esc(p.adresse)}">Ouvrir</a>`}
    ${p.retirable && !enCours() && !geste ? `<button class="btn sec sm" data-regler="projet-demander" data-id="${esc(p.id)}">Retirer</button>` : ''}</div>${geste}</div>`;
}

function rendre() {
  const corps = $('#projets-regles');
  if (!corps) return;
  const g = lu && lu.geste, connu = g && lu.projets.some((p) => p.id === g.projet);
  const h = !lu ? attendre('Lecture des projets') : `<section class="bloc"><h4>Projets de cette page</h4>${lu.projets.map(projetHtml).join('')}</section>
    <section class="bloc"><h4>Ajouter un projet</h4>${enCours() ? attendre(`${connu ? 'Retrait' : 'Ajout'} de ${g.projet} : quelques minutes`)
    : `<div class="pas"><div class="champs"><label>Dépôt GitHub<input id="p-github" placeholder="compte/depot" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="next"></label>
      <label>Nom<input id="p-nom" maxlength="40" placeholder="Celui du dépôt" autocomplete="off" enterkeyhint="done"></label></div>
      <p class="note">Le dépôt est cloné sur la machine et reçoit ses propres services.${COMPTES.some(estClaude) ? ' Claude Code demande une fois, dans un terminal, de faire confiance à son dossier.' : ''}</p>
      <div class="actions"><button class="btn" data-regler="projet-ajouter">${ICON.plus}Ajouter</button></div></div>`}
    ${g && g.etat === 'echec' ? `<div class="pas refus" role="alert">${esc(`${g.projet} : ${g.raison || 'échec'}`)}</div>` : ''}</section>`;
  if (h !== rendre.html) refaire(corps, rendre.html = h);
}

async function lire() {
  clearTimeout(suivi);
  const r = await api('projets').catch(() => null);
  if (!$('#projets-regles')) return;
  if (r && r.ok) lu = r.body;
  else if (!attendu) return fail((r && r.body.erreur) || 'Service injoignable'); // un geste en route peut le faire taire un instant
  if (attendu && lu && lu.geste && lu.geste.etat === 'ok') { attendu = false; return recharger('projets'); }
  if (!enCours() && r && r.ok) attendu = false;
  rendre();
  if (enCours() || attendu) suivi = setTimeout(lire, SUIVI);
}

export function montrerProjets(el) {
  demande = rendre.html = '';
  el.innerHTML = '<div id="projets-regles"></div><div id="ajustes"></div><div id="memoire-regles"></div>';
  montrerAjustes($('#ajustes'));
  montrerDossiers($('#memoire-regles'));
  rendre();
  lire();
}

async function partir(btn, mot, demandee) {
  const r = await busy(btn, mot, () => post('projet', demandee).catch(() => null));
  if (!r || !r.ok) return fail((r && r.body.erreur) || 'Service injoignable');
  demande = '';
  attendu = true;
  return lire();
}

export function ajouterProjet(btn) {
  const github = $('#p-github').value.trim();
  return github ? partir(btn, 'Départ', { github, nom: $('#p-nom').value.trim() }) : $('#p-github').focus();
}

export function demanderRetrait(btn) {
  demande = btn.dataset.id;
  rendre();
}
export const retirerProjet = (btn) => partir(btn, 'Départ', { retirer: btn.dataset.id });

document.addEventListener('keydown', (e) => { if (['p-github', 'p-nom'].includes(e.target.id) && e.key === 'Enter' && !e.isComposing) { e.preventDefault(); $('[data-regler="projet-ajouter"]')?.click(); } });
