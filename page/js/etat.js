// Ce que plusieurs sujets lisent ET changent : les données du projet (D), l'aperçu (AP), les demandes en route.
//
// Un module lit ce qu'un autre exporte, mais ne peut pas le réaffecter : on passe par `poser…`.

export let D = null, AP = null;
export let asked = 0, askedMin = 0; // une réponse demandée avant « Voir » ne dit rien de cette préparation

export const poserD = (x) => (D = x);
export const poserAP = (x) => (AP = x);
export const poserAsked = (x) => (asked = x);
export const poserAskedMin = (x) => (askedMin = x);
