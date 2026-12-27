// L'outil lui-même, quand le dépôt du projet porte son installation (OUTIL) : celui qui est en service est-il celui de main, et
// l'installer. Sans cela, la page n'en dit rien.
import { $, busy, esc, num, toast } from './base.js';
import { proprio } from './branches.js';
import { D } from './etat.js';
import { OUTIL, VERSION } from './reglages.js';
import { post, schedule } from './reseau.js';
import { cap, dayMonth, hhmm, parseSubj } from './textes.js';

// La version de la page ouverte ici : celle que nomme index.html, pas l'adresse de ce module, qu'un nouvel essai a pu changer (index.html, le secours).
const ICI = (/\/page\/([0-9a-f]{12})\//.exec(document.querySelector('script[type="module"]')?.src) || [])[1];
export const enInstallation = () => !!(D && (D.mise_a_jour || OUTIL && D.outil && D.outil.etat === 'en_cours'));
// Mise à jour depuis que cette page est ouverte. Par le numéro, pas par l'empreinte : un compte ajouté ailleurs change aussi celle-ci.
export const depassee = () => !!(D && D.version && D.version !== VERSION);

export function renderOutil() {
  if (!OUTIL) { $('#outil').innerHTML = renderOutil.html = ''; return; }
  const x = D.outil || { etat: 'inconnu' }, ancienne = ICI && D.page && D.page !== ICI;
  const pose = x.date ? `version du ${dayMonth(x.date)}, ${hhmm(x.date)}` : 'version inconnue';
  const geste = (texte) => (proprio() ? `<div class="actions"><button class="btn" data-act="installer">${texte}</button></div>` : '');
  const fusions = (x.fusions || []).map((f) => `<li>${f.numero ? `<b>#${num(f.numero)}</b> ` : ''}${esc(cap(parseSubj(f.titre).text))}</li>`).join('');
  const carte = (chip, dit, bouton) => `<div class="card outil"><div class="title">Atboard</div><div class="meta">${esc(cap(pose))} en service</div>
    <div class="chips">${chip}</div>${dit}${bouton}</div>`;
  const ligne = (cls, texte, plus = '') => `<div class="outil-ligne ${cls}">${texte}${plus}</div>`;
  const h = x.etat === 'attente' ? carte('<span class="chip wait">Fusionnée, pas encore installée</span>', fusions ? `<ul>${fusions}</ul>` : '', geste('Installer'))
    : x.etat === 'echec' ? carte('<span class="chip ko">Installation échouée</span>', `<pre class="log">${esc(x.raison || '')}</pre>${fusions ? `<ul>${fusions}</ul>` : ''}`, geste('Réessayer'))
      : x.etat === 'en_cours' ? ligne('', '<span class="tourne"></span>Atboard : installation en cours')
        : x.etat === 'a_jour' ? ligne('ok', `<span class="dot"></span>Atboard à jour<span class="m">${esc(pose)}</span>`, ancienne ? '<button class="btn sec sm" data-act="neuve">Recharger</button>' : '')
          : ligne('', '<span class="dot"></span>Atboard : état inconnu');
  if (h !== renderOutil.html) $('#outil').innerHTML = renderOutil.html = h;
}

export async function installer(btn) {
  const r = await busy(btn, 'Installation', () => post('installer').catch(() => null));
  if (!r || !r.ok) toast(`Pas lancée : ${(r && r.body.erreur) || 'service injoignable'}`);
  schedule(0);
}
