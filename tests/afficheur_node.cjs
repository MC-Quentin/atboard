// L'import de l'afficheur, tel qu'il est dans son archive, sur une trace : ce que chaque fil dit de chaque fonction. Lancé par test_traces.py.
//   node tests/afficheur_node.cjs <import-node.cjs> <trace.json>
'use strict';
const fs = require('fs'), { attemptToConvertChromeProfile } = require(process.argv[2]);
attemptToConvertChromeProfile(JSON.parse(fs.readFileSync(process.argv[3], 'utf8'))).then((p) => {
  const s = p.shared, { stackTable: piles, frameTable: cadres, funcTable: fonctions } = s;
  const appelant = (k) => (piles.prefixOffset ? (piles.prefixOffset[k] ? k - piles.prefixOffset[k] : null) : piles.prefix[k]);
  const fils = p.threads.filter((t) => t.samples.length).map((t) => {
    const total = {}, { time, stack, weight } = t.samples;
    for (let i = 0; i < t.samples.length; i++) {
      const vus = new Set(), ms = weight ? weight[i] : 0;
      for (let k = stack[i]; k !== null && k !== undefined; k = appelant(k)) vus.add(s.stringArray[fonctions.name[cadres.func[piles.frame[k]]]]);
      for (const nom of vus) total[nom] = (total[nom] || 0) + ms;
    }
    const marques = t.markers.data.map((d, k) => [s.stringArray[t.markers.name[k]], d, t.markers.startTime[k], t.markers.endTime[k]]);
    return { nom: t.name, echantillons: t.samples.length, unite: t.samples.weightType, croissant: time.every((x, k) => !k || x >= time[k - 1]), total,
      reseau: marques.filter(([, d]) => d && d.type === 'Network').map(([, d]) => [d.status, d.URI, d.endTime - d.startTime]),
      temoins: marques.filter(([nom]) => nom.startsWith('temoin:')).map(([nom, , d, f]) => [nom, f - d]) };
  });
  console.log(JSON.stringify({ pas: p.meta.interval, fils }));
}).catch((e) => { console.error(e); process.exit(1); });
