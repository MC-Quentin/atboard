// Le volet « Version » des réglages : celle d'Atboard qui tourne ici, s'il y en a une plus récente, et l'état de ses services.
import { $, esc, fail, num } from './base.js';
import { attendre } from './parametres.js';
import { VERSION } from './reglages.js';
import { api } from './reseau.js';
import { dayMonth, hhmm, plural, rel } from './textes.js';

const ETATS = { ok: ['', 'En marche'], arrete: ['gris', 'Arrêté'], echec: ['ko', 'En échec'], absent: ['gris', 'Pas installé'] };

function nouveauteHtml(x) {
  if (x.etat === 'a_jour') return '<div class="chips"><span class="chip ok"><span class="dot"></span>À jour</span></div>';
  if (x.etat !== 'nouvelle') return '<div class="chips"><span class="chip">Impossible de savoir s\'il y en a une plus récente</span></div>';
  const autre = x.plus_recente && x.plus_recente !== x.version ? ` : ${x.plus_recente}` : '', reste = num(x.nombre) - (x.titres || []).length;
  return `<div class="chips"><span class="chip acc"><i class="pastille"></i>Nouvelle version${esc(autre)}</span></div>
    <ul class="nouveautes">${(x.titres || []).map((t) => `<li>${esc(t)}</li>`).join('')}${reste > 0 ? `<li>et ${plural(reste, 'autre')}</li>` : ''}</ul>
    ${x.commande ? `<div class="pas"><p>Pour la mettre en service, sur la machine, en root :</p><div class="court"><code>${esc(x.commande)}</code><button class="btn sec sm" data-copier="${esc(x.commande)}">Copier</button></div></div>`
    : x.par_le_projet ? '<p class="note">La version est fixée par le dépôt du projet : c\'est là qu\'elle se change.</p>' : ''}`;
}

function serviceHtml(s) {
  const [point, mot] = ETATS[s.etat] || ['gris', 'État inconnu'];
  return `<div class="raccord"><div class="rang"><span class="dot ${point}"></span><span class="grow"><b>${esc(s.nom)}</b><small class="${point === 'ko' ? 'ko' : ''}">${mot}${s.depuis ? ` depuis ${rel(s.depuis).replace('il y a ', '')}` : ''}</small></span></div></div>`;
}

export async function montrerVersion(el) {
  el.innerHTML = `<div id="version"><section class="bloc"><h4>Atboard ${esc(VERSION)}</h4>${attendre('Lecture')}</section></div>`;
  const r = await api('outil').catch(() => null);
  const corps = $('#version');
  if (!corps) return;
  if (!r || !r.ok) return fail((r && r.body.erreur) || 'Service injoignable');
  const x = r.body, pose = [x.commit, x.date && `installée le ${dayMonth(x.date)} à ${hhmm(x.date)}`].filter(Boolean).join(' · ');
  corps.innerHTML = `<section class="bloc"><h4>Atboard ${esc(x.version)}<small>${esc(pose)}</small></h4>${nouveauteHtml(x)}</section>
    <section class="bloc"><h4>État</h4>${(x.services || []).map(serviceHtml).join('') || '<div class="empty">Services illisibles d\'ici</div>'}</section>`;
}
