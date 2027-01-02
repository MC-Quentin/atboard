// Le worker de la page témoin : 100 ms à lui, puis 400 dans une fonction qu'il appelle.
'use strict';
const perdre = (ms) => { const fin = performance.now() + ms; let n = 0; while (performance.now() < fin) n++; return n; };
function calcul_du_worker() { return perdre(400); }
function tache_du_worker() { return perdre(100) + calcul_du_worker(); }

const debut = performance.now();
tache_du_worker();
const duree = performance.now() - debut;
performance.measure('temoin:worker', { start: debut, end: debut + duree });
setTimeout(() => postMessage(duree), 100); // le temps que ses derniers échantillons partent
