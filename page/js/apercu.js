// L'aperçu d'un commit : le demander, suivre sa préparation, l'ouvrir, le fermer. Le module du projet en sert un, ou plusieurs à la fois. Une installation sans aperçu (APERCU) ne montre rien
// de tout cela ; sans app servie (APP), pas même « Ouvrir main ».
import { renderGraph } from './arbre.js';
import { $, esc, go, num, toast } from './base.js';
import { apercuDe, branchByName, etatApercu, isPreviewed, labelOf, plusieurs } from './branches.js';
import { render } from './cartes.js';
import { AP, asked, D, poserAP, poserAskedMin } from './etat.js';
import { closeSheet } from './fiche.js';
import { ICON } from './icones.js';
import { APERCU, APP, BRANCHE, cle, STEPS } from './reglages.js';
import { post, schedule } from './reseau.js';
import { rel, short } from './textes.js';

let pending = sessionStorage.getItem(cle('voir'));

export function checkPending() {
  if (!APERCU || !pending || !AP) return;
  const x = apercuDe(pending);
  if (!x) { // fermée, ou remplacée par une autre : demande abandonnée, jamais ouverte plus tard
    sessionStorage.removeItem(cle('voir'));
    pending = null;
    return;
  }
  if (x.etat === 'pret') {
    sessionStorage.removeItem(cle('voir'));
    pending = null;
    ouvrirApercu(x.sha);
  } else if (x.etat === 'echec' || x.etat === 'aucun') {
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
  if (isPreviewed(sha)) return ouvrirApercu(apercuDe(sha).sha);
  closeSheet();
  const r = await post('voir', { cible: sha }).catch(() => null);
  if (!r || !r.ok) return toast(refus(r));
  poserAskedMin(asked + 1);
  pending = sha;
  sessionStorage.setItem(cle('voir'), sha);
  const neuf = { etat: 'preparation', etape: 'version', sha: r.body.sha, libelle: labelOf(sha), debut: new Date().toISOString() };
  if (plusieurs()) {
    const la = apercuDe(neuf.sha);
    if (!la || la.etat !== 'preparation') poserAP({ ...AP, apercus: [neuf, ...AP.apercus.filter((x) => x !== la)] });
    render(); // chaque « Voir » de ce commit dit qu'il se prépare
  } else {
    poserAP(neuf);
    renderApercu();
  }
  $('[data-widget="apercu"]').scrollIntoView({ behavior: 'smooth', block: 'nearest' }); // où que cet écran le range
  schedule(1500);
}

export async function arreter(sha) { // sha : celui-là, quand il y en a plusieurs
  if (!sha || pending && sha.startsWith(pending)) {
    pending = null;
    sessionStorage.removeItem(cle('voir'));
  }
  const r = await post('arreter', sha ? { sha } : {}).catch(() => null);
  if (!r || !r.ok) return toast(refus(r));
  if (sha) {
    poserAskedMin(asked + 1); // une réponse demandée avant le montrerait encore ouvert
    if (plusieurs()) poserAP({ ...AP, apercus: AP.apercus.filter((x) => x.sha !== sha) });
    return render();
  }
  poserAP({ etat: 'aucun' });
  renderApercu();
  renderGraph(true);
}

const CROIX = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>';
const avancement = (x) => { // [ses étapes, celle d'où il en est]
  const i = Math.max(0, STEPS.findIndex((s) => s[0] === x.etape)), since = x.debut ? Math.max(0, Math.round((Date.now() - Date.parse(x.debut)) / 1000)) : 0;
  return [STEPS.map((_, k) => `<i class="${k < i ? 'done' : k === i ? 'now' : ''}"></i>`).join(''), `${STEPS[i][1]} · ${since} s`];
};

// Une ligne par version ouverte : où elle en est, l'ouvrir, la fermer.
function ligneHtml(x) {
  const b = x.branche && branchByName(x.branche), lib = b ? (b.pr ? `#${num(b.pr.numero)} · ` : '') + short(b.nom) : x.libelle || x.sha.slice(0, 7), prete = x.etat === 'pret';
  const [bars, dit] = x.etat === 'preparation' ? avancement(x) : ['', ''], ici = D && D.moi && x.adresse && D.moi.vue === 'apercu.' + x.adresse;
  const quoi = dit || [prete ? x.sha.slice(0, 7) : 'Échec', prete && x.pret ? rel(Date.parse(x.pret) / 1000) : '', prete && b && b.type === 'active' && !b.perimee && !x.sha.startsWith(b.tete) ? 'version précédente' : '', ici ? 'ouvert ici' : ''].filter(Boolean).join(' · ');
  const ouvrir = prete || x.etat === 'echec' && x.servi ? `<button class="btn sm ${prete ? '' : 'sec'}" data-ouvrir="${esc(x.sha)}">${ICON.eye}Ouvrir</button>` : '';
  return `<div class="ouvert ${esc(x.etat)}"><div class="grow"><div class="n">${esc(lib)}</div><div class="m">${esc(quoi)}</div>${bars ? `<div class="steps">${bars}</div>` : ''}</div>
    ${ouvrir}${x.etat === 'echec' ? `<button class="btn sec sm" data-voir="${esc(x.sha)}">Réessayer</button>` : ''}<button class="btn sec sm more" data-fermer="${esc(x.sha)}" aria-label="Fermer l'aperçu ${esc(lib)}">${CROIX}</button>
    ${x.etat === 'echec' && x.message ? `<pre class="log">${esc(x.message)}</pre>` : ''}</div>`;
}

export function renderApercu() {
  const el = $('#apercu');
  if (plusieurs()) {
    el.innerHTML = AP.apercus.length ? `<div class="card ouverts"><h2>Aperçus <small>${AP.apercus.length}/${num(AP.max)}</small></h2>${AP.apercus.map(ligneHtml).join('')}</div>` : '';
    return;
  }
  if (!APERCU || !AP || !['preparation', 'pret', 'echec'].includes(AP.etat)) { el.innerHTML = ''; return; }
  const lib = esc(AP.libelle || (AP.sha || '').slice(0, 7));
  if (AP.etat === 'preparation') {
    const [bars, dit] = avancement(AP);
    el.innerHTML = `<div class="card"><div class="title">Aperçu · ${lib}</div>
      <div class="steps">${bars}</div><div class="step-label">${dit}</div>
      <div class="actions"><button class="btn sec sm" data-act="stop">Arrêter</button></div></div>`;
  } else if (AP.etat === 'pret') {
    const here = D && D.moi && AP.adresse && D.moi.vue === 'apercu.' + AP.adresse;
    const b = D && AP.branche && branchByName(AP.branche);
    const newer = b && b.type === 'active' && b.avance && !b.perimee && !AP.sha.startsWith(b.tete) ? b : null;
    el.innerHTML = `<div class="card lane" style="--lane:var(--ko)">
      <div class="kicker">Aperçu · ${esc((AP.sha || '').slice(0, 7))}${AP.pret ? ' · ' + rel(Date.parse(AP.pret) / 1000) : ''}${here ? ' · ouvert ici' : ''}</div>
      <div class="title" style="-webkit-line-clamp:1">${lib}</div>
      <div class="actions">${newer ? `<button class="btn" data-voir="${esc(newer.tete)}">Version récente</button><button class="btn sec" data-ouvrir="${esc(AP.sha)}">Ouvrir</button>` : `<button class="btn" data-ouvrir="${esc(AP.sha)}">${ICON.eye}Ouvrir</button>`}
      <button class="btn sec more" data-act="stop" aria-label="Arrêter l'aperçu">${CROIX}</button></div></div>`;
  } else {
    el.innerHTML = `<div class="card"><div class="title">Aperçu impossible · ${lib}</div>
      ${AP.message ? `<pre class="log">${esc(AP.message)}</pre>` : ''}
      <div class="actions">${AP.servi ? `<button class="btn" data-ouvrir="${esc(AP.sha)}">Ouvrir quand même</button>` : ''}${AP.sha ? `<button class="btn ${AP.servi ? 'sec' : ''}" data-act="retry">Réessayer</button>` : ''}<button class="btn sec" data-act="stop">Fermer</button></div></div>`;
  }
}

// « Voir », et où en est cette version avant même le clic. Un module qui n'en sert qu'une ne le dit pas : le bouton reste nu.
const DITS = { pret: 'prête', preparation: 'en construction', construit: 'construite', absent: 'à construire' };
export function voirHtml(sha, cls = '', mot = 'Voir', oeil = true) {
  const etat = plusieurs() ? etatApercu(sha) : '';
  return `<button class="btn ${cls}" data-voir="${esc(sha)}"${etat ? ` data-etat="${etat}"` : ''}>${etat === 'preparation' ? '<span class="tourne"></span>' : oeil ? ICON.eye : ''}${mot}${etat ? `<small>${DITS[etat]}</small>` : ''}</button>`;
}

export function voirButton(sha, label) { // '' : rien à ouvrir ici
  if (sha === D.main.locale) return APP ? `<a class="btn" href="${esc(APP)}/__vue/main">${ICON.eye}Ouvrir ${BRANCHE}</a>` : '';
  if (!APERCU) return '';
  if (plusieurs()) return voirHtml(sha);
  if (isPreviewed(sha)) return `<button class="btn" data-ouvrir="${esc(AP.sha)}">${ICON.eye}Ouvrir l'aperçu</button>`;
  return voirHtml(sha, '', label || 'Voir cette version');
}
