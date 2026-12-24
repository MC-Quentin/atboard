// Le volet « Version » des réglages : celle d'Atboard qui tourne ici, toutes celles qui sont publiées, leurs nouveautés à dérouler, et l'état
// de ses services. S'y mettre se propose sur la page principale (miseajour.js).
import { $, esc, fail, num } from './base.js';
import { md } from './markdown.js';
import { attendre } from './parametres.js';
import { VERSION } from './reglages.js';
import { api } from './reseau.js';
import { dayMonth, hhmm, plural, rel } from './textes.js';

const SERVICES = { ok: ['', 'En marche'], arrete: ['gris', 'Arrêté'], echec: ['ko', 'En échec'], absent: ['gris', 'Pas installé'] };
const PUBLIEES = { en_service: '<span class="chip ok">En service</span>', nouvelle: '<span class="chip acc">Nouvelle</span>' };

function publieeHtml(v, i, toutes) {
  const dit = [v.date && dayMonth(v.date), v.nombre && plural(num(v.nombre), 'nouveauté')].filter(Boolean).join(' · ');
  const sans = i === toutes.length - 1 ? 'La première version publiée.' : "Cette version n'a pas de notes.";
  return `<details class="publiee"${i ? '' : ' open'}><summary><b>${esc(v.version)}</b><small>${esc(dit)}</small>${PUBLIEES[v.etat] || ''}</summary><div class="md">${v.notes ? md(v.notes) : `<p>${sans}</p>`}</div></details>`;
}

function serviceHtml(s) {
  const [point, mot] = SERVICES[s.etat] || ['gris', 'État inconnu'];
  return `<div class="raccord"><div class="rang"><span class="dot ${point}"></span><span class="grow"><b>${esc(s.nom)}</b><small class="${point === 'ko' ? 'ko' : ''}">${mot}${s.depuis ? ` depuis ${rel(s.depuis).replace('il y a ', '')}` : ''}</small></span></div></div>`;
}

export async function montrerVersion(el) {
  el.innerHTML = `<div id="version"><section class="bloc"><h4>Atboard ${esc(VERSION)}</h4>${attendre('Lecture')}</section></div>`;
  const corps = $('#version'), r = await api('outil').catch(() => null);
  if (!corps.isConnected) return; // un autre volet, entre-temps
  if (!r || !r.ok) { $('.suivi', corps).remove(); return fail((r && r.body.erreur) || 'Service injoignable'); }
  const x = r.body, pose = [x.commit, x.date && `installée le ${dayMonth(x.date)} à ${hhmm(x.date)}`].filter(Boolean).join(' · ');
  corps.innerHTML = `<section class="bloc"><h4>Atboard ${esc(x.version)}<small>${esc(pose)}</small></h4>
    ${!x.versions ? '<p class="note">GitHub ne dit pas quelles versions sont publiées : rouvre ce volet dans un moment.</p>' : x.versions.map(publieeHtml).join('') || '<p class="note">Aucune version publiée.</p>'}</section>
    <section class="bloc"><h4>État</h4>${(x.services || []).map(serviceHtml).join('') || '<div class="empty">Services illisibles d\'ici</div>'}</section>`;
}
