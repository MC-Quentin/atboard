// L'aperçu d'un commit : le demander, suivre sa préparation, l'ouvrir. Une installation sans aperçu (APERCU) ne montre rien
// de tout cela ; sans app servie (APP), pas même « Ouvrir main ».
import { renderGraph } from './arbre.js';
import { $, esc, go, toast } from './base.js';
import { branchByName, isPreviewed, labelOf } from './branches.js';
import { AP, asked, D, poserAP, poserAskedMin } from './etat.js';
import { closeSheet } from './fiche.js';
import { ICON } from './icones.js';
import { APERCU, APP, STEPS, cle } from './reglages.js';
import { post, schedule } from './reseau.js';
import { rel } from './textes.js';

let pending = sessionStorage.getItem(cle('voir'));

export function checkPending() {
  if (!APERCU || !pending || !AP) return;
  if (!(AP.sha || '').startsWith(pending)) { // remplacée par une autre : demande abandonnée, jamais ouverte plus tard
    sessionStorage.removeItem(cle('voir'));
    pending = null;
    return;
  }
  if (AP.etat === 'pret') {
    sessionStorage.removeItem(cle('voir'));
    pending = null;
    ouvrirApercu(AP.sha);
  } else if (AP.etat === 'echec' || AP.etat === 'aucun') {
    sessionStorage.removeItem(cle('voir'));
    pending = null;
  }
}

// Ouvrir l'aperçu de CE commit (celui du bouton, pas celui du moment) : le service vérifie qu'il est toujours servi
// et pose le choix de ce navigateur. Remplacé entre-temps : refusé.
export async function ouvrirApercu(sha) {
  const r = await post('choisir', { sha }).catch(() => null);
  if (!r || !r.ok) { schedule(0); return toast((r && r.body.erreur) || 'Aperçu éteint'); }
  go(APP + '/');
}

// Ce que dit un refus. Préparer ou éteindre un aperçu fait travailler la machine : selon l'installation, le service le garde au
// propriétaire (403), et un autre compte doit le lire en clair plutôt que toucher un bouton qui ne fait rien.
const refus = (r) => (!r ? 'Service injoignable' : r.status === 403 ? 'Aperçu réservé au propriétaire' : r.body.erreur || 'Refusé');

export async function voir(sha) {
  if (!D) return;
  if (sha === D.main.locale) return APP ? go(APP + '/__vue/main') : undefined;
  if (!APERCU) return;
  if (isPreviewed(sha)) return ouvrirApercu(AP.sha);
  closeSheet();
  const r = await post('voir', { cible: sha }).catch(() => null);
  if (!r || !r.ok) return toast(refus(r));
  poserAskedMin(asked + 1);
  pending = sha;
  sessionStorage.setItem(cle('voir'), sha);
  poserAP({ etat: 'preparation', etape: 'version', sha: r.body.sha, libelle: labelOf(sha), debut: new Date().toISOString() });
  renderApercu();
  $('[data-widget="apercu"]').scrollIntoView({ behavior: 'smooth', block: 'nearest' }); // où que cet écran le range
  schedule(1500);
}

export async function arreter() {
  pending = null;
  sessionStorage.removeItem(cle('voir'));
  const r = await post('arreter').catch(() => null);
  if (!r || !r.ok) return toast(refus(r));
  poserAP({ etat: 'aucun' });
  renderApercu();
  renderGraph(true);
}

export function renderApercu() {
  const el = $('#apercu');
  if (!APERCU || !AP || !['preparation', 'pret', 'echec'].includes(AP.etat)) { el.innerHTML = ''; return; }
  const lib = esc(AP.libelle || (AP.sha || '').slice(0, 7));
  if (AP.etat === 'preparation') {
    const i = Math.max(0, STEPS.findIndex((s) => s[0] === AP.etape));
    const bars = STEPS.map((_, k) => `<i class="${k < i ? 'done' : k === i ? 'now' : ''}"></i>`).join('');
    const since = AP.debut ? Math.max(0, Math.round((Date.now() - Date.parse(AP.debut)) / 1000)) : 0;
    el.innerHTML = `<div class="card"><div class="title">Aperçu · ${lib}</div>
      <div class="steps">${bars}</div><div class="step-label">${STEPS[i][1]} · ${since} s</div>
      <div class="actions"><button class="btn sec sm" data-act="stop">Arrêter</button></div></div>`;
  } else if (AP.etat === 'pret') {
    const here = D && D.moi && AP.adresse && D.moi.vue === 'apercu.' + AP.adresse;
    const b = D && AP.branche && branchByName(AP.branche);
    const newer = b && b.type === 'active' && b.avance && !b.perimee && !AP.sha.startsWith(b.tete) ? b : null;
    el.innerHTML = `<div class="card lane" style="--lane:var(--ko)">
      <div class="kicker">Aperçu · ${esc((AP.sha || '').slice(0, 7))}${AP.pret ? ' · ' + rel(Date.parse(AP.pret) / 1000) : ''}${here ? ' · ouvert ici' : ''}</div>
      <div class="title" style="-webkit-line-clamp:1">${lib}</div>
      <div class="actions">${newer ? `<button class="btn" data-voir="${esc(newer.tete)}">Version récente</button><button class="btn sec" data-ouvrir="${esc(AP.sha)}">Ouvrir</button>` : `<button class="btn" data-ouvrir="${esc(AP.sha)}">${ICON.eye}Ouvrir</button>`}
      <button class="btn sec more" data-act="stop" aria-label="Arrêter l'aperçu"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg></button></div></div>`;
  } else {
    el.innerHTML = `<div class="card"><div class="title">Aperçu impossible · ${lib}</div>
      ${AP.message ? `<pre class="log">${esc(AP.message)}</pre>` : ''}
      <div class="actions">${AP.servi ? `<button class="btn" data-ouvrir="${esc(AP.sha)}">Ouvrir quand même</button>` : ''}${AP.sha ? `<button class="btn ${AP.servi ? 'sec' : ''}" data-act="retry">Réessayer</button>` : ''}<button class="btn sec" data-act="stop">Fermer</button></div></div>`;
  }
}

export function voirButton(sha, label) { // '' : rien à ouvrir ici
  if (sha === D.main.locale) return APP ? `<a class="btn" href="${esc(APP)}/__vue/main">${ICON.eye}Ouvrir main</a>` : '';
  if (!APERCU) return '';
  if (isPreviewed(sha)) return `<button class="btn" data-ouvrir="${esc(AP.sha)}">${ICON.eye}Ouvrir l'aperçu</button>`;
  return `<button class="btn" data-voir="${esc(sha)}">${ICON.eye}${label || 'Voir cette version'}</button>`;
}
