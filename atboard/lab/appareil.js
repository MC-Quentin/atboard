// Sur quoi l'on mesure : ce que la sonde joint à un relevé, à un profil et à une session. Chargé quand il y en a un à rendre.
const APPAREIL = 'atboard-lab-appareil';

function numero(f) {
  try {
    const deja = f.localStorage.getItem(APPAREIL);
    if (/^[0-9a-f]{16}$/.test(deja ?? '')) return deja;
  } catch { /* pas de mémoire : un appareil neuf à chaque fois, qui ne se compare à aucun autre */ }
  const neuf = [...f.crypto.getRandomValues(new Uint8Array(8))].map(x => x.toString(16).padStart(2, '0')).join('');
  try { f.localStorage.setItem(APPAREIL, neuf); } catch { /* de même */ }
  return neuf;
}

// `f` : la fenêtre de l'app.
export function conditions(f) {
  const ua = f.navigator.userAgent, version = motif => Number(ua.match(motif)?.[1]);
  const systeme = /iPhone/.test(ua) ? 'iphone' : /iPad/.test(ua) || /Macintosh/.test(ua) && f.navigator.maxTouchPoints > 1 ? 'ipad' : /Android/.test(ua) ? 'android'
    : /CrOS/.test(ua) ? 'chromeos' : /Macintosh/.test(ua) ? 'mac' : /Windows/.test(ua) ? 'windows' : /Linux/.test(ua) ? 'linux' : 'autre';
  const vus = [['edge', /Edg(?:A|iOS)?\/(\d+)/], ['opera', /OPR\/(\d+)/], ['samsung', /SamsungBrowser\/(\d+)/], ['firefox', /(?:Firefox|FxiOS)\/(\d+)/], ['chrome', /(?:Chrome|CriOS)\/(\d+)/], ['safari', /Version\/(\d+).*Safari/]];
  const [navigateur, motif] = vus.find(([, m]) => m.test(ua)) ?? ['autre', /$^/];
  return {appareil: numero(f), systeme, navigateur, version: version(motif) || null, largeur: f.innerWidth, hauteur: f.innerHeight, densite: f.devicePixelRatio, coeurs: f.navigator.hardwareConcurrency ?? null,
    page: f.location.pathname};
}
