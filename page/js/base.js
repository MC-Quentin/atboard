// Les petites aides de tous les sujets : chercher, échapper, dire, attendre.

export const $ = (s, el = document) => el.querySelector(s);
export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
export const num = (n) => (Number.isFinite(Number(n)) ? Number(n) : 0);

export function toast(text, action) { // `action` : le geste qui l'annule, [data-act, texte du bouton]
  const t = $('#toast');
  t.innerHTML = esc(text) + (action ? `<button data-act="${action[0]}">${esc(action[1])}</button>` : '');
  t.classList.add('show');
  clearTimeout(toast.t);
  toast.t = setTimeout(() => t.classList.remove('show'), action ? 7000 : 3400);
}

export function fail(text, action) { // `action` : ce qui débloque, [data-act, texte du bouton]
  if ($('#sheet-root').hidden || !$('#sheet-root').classList.contains('open')) return toast(text);
  $('#sheet-err').innerHTML = `<span>${esc(text)}</span><button data-act="err" aria-label="Fermer">×</button>${action ? `<button class="btn" data-act="${action[0]}">${esc(action[1])}</button>` : ''}`;
  $('#sheet-err').hidden = false;
}
export const unfail = () => { $('#sheet-err').hidden = true; };

// Un bouton qui attend le service : son texte dit ce qui se passe, il ne repart pas deux fois.
export async function busy(btn, label, work) {
  const before = btn.innerHTML;
  unfail();
  btn.disabled = true;
  btn.innerHTML = `<span class="tourne"></span>${label}`;
  try { return await work(); } finally { if (btn.isConnected) { btn.disabled = false; btn.innerHTML = before; } }
}
export const go = (url) => { location.href = url; };
