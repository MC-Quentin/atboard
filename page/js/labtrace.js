// Les profils entiers, dans l'accueil du Lab : ce que Chrome a enregistré, ouvert dans Firefox Profiler, servi d'ici (lab/afficheur.py). Cette page n'en lit rien.
import { busy, esc, fail } from './base.js';
import { quand } from './labreleve.js';
import { vers } from './reglages.js';
import { api, post } from './reseau.js';

const OCTETS = 24 << 20; // ce que la porte des fichiers joints laisse passer
const poids = (n) => `${(n / 1e6).toLocaleString('fr-FR', { maximumFractionDigits: 1 })} Mo`;

const ligne = (x, peut) => `<li class="trace"><a class="qui" ${peut ? `href="${esc(x.ouvrir)}" target="_blank" rel="noopener"` : ''}><b>${esc(x.nom)}</b><small>${esc([quand(x.t), x.origine === 'navigateur' ? 'pris par le navigateur piloté' : 'importé', poids(x.octets), (x.version || '').slice(0, 7)].filter(Boolean).join(' · '))}</small>${x.coupee ? '<span class="chip ko">incomplet : sa fin manque</span>' : ''}</a>
  <button class="retirer" data-lab="effacerTrace" data-id="${esc(x.id)}" aria-label="Effacer ${esc(x.nom)}">Effacer</button></li>`;

export const tracesHtml = ({ traces = [], afficheur = '' }) => `<section class="bloc" id="lab-traces"><h4>Profils entiers</h4>
  <p class="note">Chaque fonction, qui l'a appelée, quand, combien de temps, sur quel fil. S'ouvre dans Firefox Profiler, sur un ordinateur.</p>
  ${afficheur ? `<p class="prudence">${esc(afficheur)}.</p>` : ''}
  ${traces.length ? `<ul class="passees">${traces.map((x) => ligne(x, !afficheur)).join('')}</ul>` : '<p class="note">Aucun pour l\'instant.</p>'}
  <label class="importer">Importer une trace de Chrome<input type="file" id="lab-trace" accept=".json,.gz"></label>
  <p class="note">Dans Chrome : onglet Performances, enregistrer, arrêter, puis la flèche « Enregistrer le profil ». Les cinq derniers sont gardés. Pour juger l'outil : <a href="${esc(vers('/__versions/lab/temoin/'))}" target="_blank" rel="noopener">la page témoin</a>, dont les réponses sont connues.</p></section>`;

// Une trace se compresse dix fois : d'ici, elle passe.
async function compresser(f) {
  const [a, b] = new Uint8Array(await f.slice(0, 2).arrayBuffer());
  return a === 0x1f && b === 0x8b ? f : new Response(f.stream().pipeThrough(new CompressionStream('gzip'))).blob();
}

// Vrai si elle est arrivée ; sinon, la page a dit pourquoi.
export async function importerTrace(champ) {
  const [f] = champ.files;
  champ.value = '';
  if (!f) return false;
  const place = champ.closest('.importer');
  place.classList.add('occupe');
  const corps = await compresser(f).catch(() => null);
  const r = corps && corps.size <= OCTETS ? await api('joindre/~lab-trace', { method: 'POST', headers: { 'Content-Type': 'application/octet-stream', 'X-atboard-Nom': encodeURIComponent(f.name.slice(0, 60)) }, body: corps }).catch(() => null) : null;
  place.classList.remove('occupe');
  if (r && r.ok) return true;
  fail(`Pas importée : ${!corps ? 'ce fichier ne se lit pas' : corps.size > OCTETS ? `${poids(corps.size)} une fois compressée, 25 au plus : enregistre moins longtemps` : (r && r.body.erreur) || 'service injoignable'}`);
  return false;
}

export async function effacerTrace(b, fin) {
  if (!b.dataset.sur) { b.dataset.sur = '1'; b.textContent = 'Effacer pour de bon'; return undefined; }
  const r = await busy(b, 'Un instant', () => post('lab/trace-effacer', { trace: b.dataset.id }).catch(() => null));
  return r && r.ok ? fin() : fail('Pas effacée : service injoignable');
}
