// Le rendu des messages (page/js/markdown.js), sans la page. Trois épreuves, rendues en JSON à test_page_modules.py :
//   ecarts    chaque texte de CAS et le HTML attendu, sujet par sujet : ceux qui diffèrent ;
//   hostiles  des textes tirés au sort (toujours les mêmes) de morceaux faits pour percer : le rendu n'écrit que SES balises ;
//   longs     des lignes faites pour coûter cher : le rendu reste borné (le temps passé est rendu avec).
const path = require('path'), { pathToFileURL } = require('url');
globalThis.document = { querySelector() {}, addEventListener() {} }; // base.js ne s'en sert qu'à l'usage
const lien = (adresse, texte = adresse) => `<a href="${adresse}" target="_blank" rel="noopener">${texte}</a>`;
const CAS = {
  accents: [
    ['Un *mot* et _un autre_, **gras**, ~~barré~~, `code *brut*`.', '<p>Un <em>mot</em> et <em>un autre</em>, <strong>gras</strong>, <del>barré</del>, <code>code *brut*</code>.</p>'],
    ['***les deux*** puis **gras et *italique* dedans** et *italique et **gras** dedans*', '<p><strong><em>les deux</em></strong> puis <strong>gras et <em>italique</em> dedans</strong> et <em>italique et <strong>gras</strong> dedans</em></p>'],
    ['# Titre *penché*\n> cité ~~barré~~\n> suite\n\n| a | b |\n|---|---|\n| *x* | <y> |',
      '<div class="h">Titre <em>penché</em></div><blockquote>cité <del>barré</del><br>suite</blockquote><div class="tab"><table><tr><th>a</th><th>b</th></tr><tr><td><em>x</em></td><td>&lt;y&gt;</td></tr></table></div>'],
    ['_souligné_bizarre_ (*entre parenthèses*) et « _guillemets_ »', '<p><em>souligné_bizarre</em> (<em>entre parenthèses</em>) et « <em>guillemets</em> »</p>']
  ],
  // Un nom de fichier, un calcul, une forme jamais fermée, du code : pas un caractère ne change.
  intacts: [
    ['nom_de_fichier.py, 2*3*4, __init__, a * b * c, ~seul~, **pas fermé, *non plus', '<p>nom_de_fichier.py, 2*3*4, __init__, a * b * c, ~seul~, **pas fermé, *non plus</p>'],
    ['snake_case_ici et test_page_modules.py', '<p>snake_case_ici et test_page_modules.py</p>'],
    ['```\n*pas* <b>touché</b>\n```\naprès', '<pre>*pas* &lt;b&gt;touché&lt;/b&gt;</pre><p>après</p>'],
    ['ligne un\nligne deux\r\n\r\nautre paragraphe', '<p>ligne un<br>ligne deux</p><p>autre paragraphe</p>']
  ],
  listes: [
    ['- un\n- deux\n  - deux a\n  - deux b\n    1. premier\n    2. second\n- trois', '<ul><li>un</li><li>deux<ul><li>deux a</li><li>deux b<ol start="1"><li>premier</li><li>second</li></ol></li></ul></li><li>trois</li></ul>'],
    ['3. trois\n4. quatre\n   suite de quatre\n\n- puce\n1. numéro', '<ol start="3"><li>trois</li><li>quatre suite de quatre</li></ol><ul><li>puce</li></ul><ol start="1"><li>numéro</li></ol>'],
    ['1) un\n2) deux\n* étoile\n• puce ronde', '<ol start="1"><li>un</li><li>deux</li></ol><ul><li>étoile</li><li>puce ronde</li></ul>'],
    ['Avant\n- *un*\n- ~~deux~~\nAprès', '<p>Avant</p><ul><li><em>un</em></li><li><del>deux</del></li></ul><p>Après</p>'],
    ['100000000000. un nombre, pas un numéro\n123456789. un numéro', '<p>100000000000. un nombre, pas un numéro</p><ol start="123456789"><li>un numéro</li></ol>']
  ],
  // Aucune balise du message n'est interprétée, où qu'elle soit ; un caractère nul ne passe pas.
  balises: [
    ['<script>alert(1)</script> <img src=x onerror=alert(1)> <b>*x*</b>', '<p>&lt;script&gt;alert(1)&lt;/script&gt; &lt;img src=x onerror=alert(1)&gt; &lt;b&gt;<em>x</em>&lt;/b&gt;</p>'],
    ['- <b>x</b> *y*\n  1. `<i>`\n', '<ul><li>&lt;b&gt;x&lt;/b&gt; <em>y</em><ol start="1"><li><code>&lt;i&gt;</code></li></ol></li></ul>'],
    ['# <h1>\n> <a href="x">\n\n| <td> |', '<div class="h">&lt;h1&gt;</div><blockquote>&lt;a href=&quot;x&quot;&gt;</blockquote><div class="tab"><table><tr><th>&lt;td&gt;</th></tr></table></div>'],
    ['*<em onclick="x">* ~~</del><script>~~ autre\0 texte \x000\x00', '<p><em>&lt;em onclick=&quot;x&quot;&gt;</em> <del>&lt;/del&gt;&lt;script&gt;</del> autre texte 0</p>']
  ],
  // Un lien ne mène qu'à une adresse http(s), qui garde ses `_` et ses `*` et s'arrête avant ce qui la ferme dans la phrase.
  liens: [
    ['[lien](https://example.org/a_b_c) [piège](javascript:alert(1)) [ftp](ftp://example.org) https://example.org/x_y*z. (http://localhost:5173/a)',
      `<p>${lien('https://example.org/a_b_c', 'lien')} [piège](javascript:alert(1)) [ftp](ftp://example.org) ${lien('https://example.org/x_y*z')}. (${lien('http://localhost:5173/a')})</p>`],
    ['[*titre*](https://example.org/?a=1&b="2") <https://example.org/chemin> "https://example.org/q"',
      `<p>${lien('https://example.org/?a=1&amp;b=&quot;2&quot;', '<em>titre</em>')} &lt;${lien('https://example.org/chemin')}&gt; &quot;${lien('https://example.org/q')}&quot;</p>`],
    ['[x](https://example.org/"onmouseover="alert(1)) [y](data:text/html,<script>) JAVASCRIPT:alert(1)',
      `<p>${lien('https://example.org/&quot;onmouseover=&quot;alert(1', 'x')}) [y](data:text/html,&lt;script&gt;) JAVASCRIPT:alert(1)</p>`],
    ["https://example.org/?a=1&b=2& et https://example.org/?c&. 'https://example.org/d'; <https://example.org/e>!",
      `<p>${lien('https://example.org/?a=1&amp;b=2&amp;')} et ${lien('https://example.org/?c&amp;')}. &#39;${lien('https://example.org/d')}&#39;; &lt;${lien('https://example.org/e')}&gt;!</p>`]
  ]
};

// Ce que le rendu a le droit d'écrire : ces balises, sous cette forme exacte, bien emboîtées ; un lien vers http(s) seulement ;
// hors des balises, ni chevron, ni guillemet, ni esperluette nus. Rend ce qui y manque.
const OUVRE = /^<(p|em|strong|del|code|pre|ul|li|blockquote|table|tr|th|td)>$|^<(ol) start="\d{1,9}">$|^<(div) class="(?:h|tab)">$|^<(a) href="https?:\/\/[^"<>\s]*" target="_blank" rel="noopener">$/;
const FERME = /^<\/(p|em|strong|del|code|pre|ul|ol|li|blockquote|div|table|tr|th|td|a)>$/;
function fautes(html) {
  const pile = [], dit = [];
  html.split(/(<[^<>]*>)/).forEach((x, i) => {
    if (i % 2 === 0) { if (/[<>"'\0]|&(?!(?:amp|lt|gt|quot|#39);)/.test(x)) dit.push(`texte nu : ${x.slice(0, 60)}`); return; }
    const o = OUVRE.exec(x), f = FERME.exec(x);
    if (o) pile.push(o.slice(1).find(Boolean));
    else if (x !== '<br>' && (!f || pile.pop() !== f[1])) dit.push(`balise : ${x.slice(0, 80)}`);
  });
  return pile.length ? [...dit, `jamais fermé : ${pile.join(' ')}`] : dit;
}
// Ce contrôle voit-il ce qu'il cherche ? Chacun de ces HTML est fautif, d'une faute différente.
const TEMOINS = ['<p><script>x</script></p>', '<p><em>a</p></em>', '<p><a href="javascript:x" target="_blank" rel="noopener">x</a></p>', '<p>a < b</p>', '<p>"</p>', '<p>&x;</p>', '<p>a', '<ol start="1e+23"><li>x</li></ol>',
  '<p><a href="https://example.org/" onclick="x" target="_blank" rel="noopener">x</a></p>', '<p onclick="x">a</p>', '<p>\0' + '1\0</p>', '<img src="https://example.org/x">'];

const MORCEAUX = ['*', '**', '***', '_', '__', '~~', '~', '`', '``', '[', ']', '(', ')', '](', '<', '>', '"', "'", '&', '&lt;', '&#39;', '\0', '\r', '\n', '\n\n', ' ', '  ', '\t', '- ', '* ', '1. ', '2) ', '100000000000. ',
  '# ', '> ', '|', '| a | b |', '|---|', '```', 'https://example.org/a_b', 'http://example.org/?q="x"&r=<y>', 'javascript:alert(1)', 'data:text/html,<script>', '<script>alert(1)</script>', '<img src=x onerror=alert(1)>',
  '</p>', '<a href="x">', '</a>', 'mot', 'été', 'a_b', '2*3', '.', ',', '!', '0', '\\'];
function hostiles(n) { // toujours les mêmes : un tirage que l'on peut rejouer
  let graine = 20240229;
  const tirer = (max) => { graine = (Math.imul(graine, 1664525) + 1013904223) >>> 0; return Math.floor(graine / 4294967296 * max); };
  return Array.from({ length: n }, () => Array.from({ length: 1 + tirer(40) }, () => MORCEAUX[tirer(MORCEAUX.length)]).join(''));
}
// Sans le compte des pas (markdown.js : `pas`), les quatre premières coûteraient une minute et plus chacune ; sans la borne du
// libellé d'un lien, la cinquième aussi. Les suivantes : une adresse suivie de points, des signes sans fin, des listes emboîtées.
const LONGS = ['*a **b '.repeat(1500), '_a '.repeat(30000), '~~a '.repeat(30000), '*a '.repeat(30000), '['.repeat(300000), `https://example.org/${'.'.repeat(150000)}`, '**'.repeat(75000),
  Array.from({ length: 300 }, (_, k) => `${' '.repeat(2 * k)}${k % 2 ? '-' : '1.'} *x* _y_ ~~z~~`).join('\n')];

import(pathToFileURL(path.resolve(process.argv[2], 'js/markdown.js'))).then(({ md }) => {
  const ecarts = [], relever = (textes) => textes.flatMap((texte) => fautes(md(texte)).map((faute) => ({ texte: texte.slice(0, 200), faute })));
  for (const [sujet, cas] of Object.entries(CAS)) for (const [texte, attendu] of cas) { const rendu = md(texte); if (rendu !== attendu || fautes(rendu).length) ecarts.push({ sujet, texte, attendu, rendu, fautes: fautes(rendu) }); }
  const tires = hostiles(600), debut = Date.now(), longs = relever(LONGS), ms = Date.now() - debut;
  console.log(JSON.stringify({ sujets: Object.fromEntries(Object.entries(CAS).map(([sujet, cas]) => [sujet, cas.length])), ecarts, temoins: TEMOINS.filter((html) => !fautes(html).length),
    hostiles: { textes: tires.length, fautes: relever(tires).slice(0, 20) }, longs: { textes: LONGS.length, fautes: longs.slice(0, 20), ms } }));
}).catch((e) => { console.error(e); process.exit(1); });
