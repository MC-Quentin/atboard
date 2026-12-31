// Dates, durées, quantités et titres, en français.
import { NOMS } from './reglages.js';

export const dayKey = (t) => new Date(t * 1000).toDateString();
export const hhmm = (t) => new Date(t * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });

export function rel(t) {
  const s = Date.now() / 1000 - t;
  if (s < 60) return "à l'instant";
  if (s < 3600) return `il y a ${Math.floor(s / 60)} min`;
  if (s < 86400) return `il y a ${Math.floor(s / 3600)} h`;
  if (s < 7 * 86400) return `il y a ${Math.floor(s / 86400)} j`;
  return new Date(t * 1000).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: s > 300 * 86400 ? 'numeric' : undefined });
}

export function dayLabel(t, court) { // court : « Mar. 15 déc. »
  const d = new Date(t * 1000), now = new Date(), y = new Date(now);
  y.setDate(now.getDate() - 1);
  if (d.toDateString() === now.toDateString()) return "Aujourd'hui";
  if (d.toDateString() === y.toDateString()) return 'Hier';
  const o = { weekday: court ? 'short' : 'long', day: 'numeric', month: court ? 'short' : 'long' };
  if (d.getFullYear() !== now.getFullYear()) o.year = 'numeric';
  const s = d.toLocaleDateString('fr-FR', o);
  return s[0].toUpperCase() + s.slice(1);
}
export const fullDate = (t) => new Date(t * 1000).toLocaleString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', hour: '2-digit', minute: '2-digit' });
export const dayMonth = (t) => new Date(t * 1000).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: new Date(t * 1000).getFullYear() !== new Date().getFullYear() ? 'numeric' : undefined });

export function unwrap(msg) {
  return String(msg || '').split(/\n{2,}/).map((para) => {
    const out = [];
    for (const line of para.split('\n')) {
      const t = line.trim();
      if (!t) continue;
      if (!out.length || /^([-*•]|\d+[.)])\s/.test(t)) out.push(t);
      else out[out.length - 1] += ' ' + t;
    }
    return out.join('\n');
  }).join('\n\n');
}

export function parseSubj(m) {
  const r = /^(\w+)(?:\(([^)]*)\))?!?:\s*(.+)$/.exec(m || '');
  const text = (r ? r[3] : m || '').replace(/\s*\(#\d+\)$/, '');
  return { type: r ? r[1] : null, scope: r ? r[2] || null : null, text };
}
export const short = (name) => (name || '').replace(/^(?:tache|discussion)\//, '');
export const cap = (t) => (t && !/^\S+\.\w/.test(t) ? t[0].toUpperCase() + t.slice(1) : t || ''); // un nom de fichier ou d'hôte en tête (« main.js … ») reste tel quel

// Le nom d'une branche : celui donné à sa tâche, qui ne change plus ; sans lui, le titre de sa PR, sinon les mots de sa consigne.
export const titleOf = (b) => cap(b.tache && b.tache.nommee ? b.tache.titre : b.pr ? parseSubj(b.pr.titre).text : (b.tache && b.tache.titre) || short(b.nom));
export const descOf = (b) => cap((b.pr && b.pr.description) || (b.tache && b.tache.description) || '');
export const accountName = (c) => NOMS[c] || ''; // le nom que l'installation lui donne ; un compte qu'elle n'a pas : rien
export const plural = (n, w) => `${n} ${w}${n > 1 ? 's' : ''}`;
export const virgule = (n) => n.toFixed(1).replace('.', ',');
export const taille = (mo) => (mo == null ? '' : mo >= 1000 ? `${virgule(mo / 1024)} Go` : `${Math.round(mo)} Mo`);
export const poids = (octets) => (octets < 1048576 ? `${Math.max(1, Math.round(octets / 1024))} ko` : `${virgule(octets / 1048576)} Mo`);
export const jetons = (n) => (n >= 1e9 ? `${virgule(n / 1e9)} Md` : n >= 1e8 ? `${Math.round(n / 1e6)} M` : n >= 1e6 ? `${virgule(n / 1e6)} M` : `${Math.round(n / 1e3)} k`);
export const dollars = (n) => `${n >= 10 ? Math.round(n).toLocaleString('fr-FR') : n >= 0.01 ? n.toFixed(2).replace('.', ',') : '< 0,01'}\u00a0$`;

export function age(t) { // « 12 min », « 3 h », « 2 j »
  const s = Math.max(60, Date.now() / 1000 - t);
  return s < 3600 ? `${Math.floor(s / 60)} min` : s < 86400 ? `${Math.floor(s / 3600)} h` : `${Math.floor(s / 86400)} j`;
}

export function duree(s) {
  s = Math.max(0, Math.round(s));
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.floor(s / 60)} min`;
  return s < 86400 ? `${Math.floor(s / 3600)} h ${String(Math.floor((s % 3600) / 60)).padStart(2, '0')}` : `${Math.floor(s / 86400)} j`;
}
