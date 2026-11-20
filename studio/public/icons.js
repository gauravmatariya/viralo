const paths = {
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.6"/><rect x="14" y="3" width="7" height="7" rx="1.6"/><rect x="3" y="14" width="7" height="7" rx="1.6"/><rect x="14" y="14" width="7" height="7" rx="1.6"/>',
  folder:
    '<path d="M3 7V5a1 1 0 0 1 1-1h6l2 3h8a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V7z"/>',
  film: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 4v16m10-16v16M3 8h4m10 0h4M3 16h4m10 0h4M7 12h10"/>',
  settings:
    '<path d="m9 4 1-2h4l1 2 3 2 2 .4 2 3-1.5 2v2l1 2-2 3-2-.1-3 2L14 22h-4l-1-2-3-2-2 .1-2-3 1-2v-2l-1-2 2-3L6 6z"/><circle cx="12" cy="12" r="3"/>',
  sliders:
    '<path d="M4 6h5m4 0h7M4 12h9m4 0h3M4 18h2m4 0h10"/><circle cx="11" cy="6" r="2"/><circle cx="15" cy="12" r="2"/><circle cx="8" cy="18" r="2"/>',
  layers: '<path d="m12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 3.8 2.2Q12 12 12 14m0 3h.01"/>',
  book: '<path d="M3 4q5-1 9 2 4-3 9-2v14q-5-1-9 2-4-3-9-2zm9 2v14"/>',
  panel: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/>',
  menu: '<path d="M3 6h18M3 12h18M3 18h18"/>',
  spark:
    '<path d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5zM20 2v4m-2-2h4"/>',
  wand: '<path d="m3 18 12-12 3 3L6 21zM11 10l3 3M4 3v4M2 5h4m14 9v5m-2.5-2.5h5"/>',
  link: '<path d="m10 13 4-4m-4 7-2 2a4 4 0 0 1-6-6l4-4a4 4 0 0 1 6 0m0 8a4 4 0 0 0 6 0l4-4a4 4 0 0 0-6-6l-2 2" transform="translate(1 -1) scale(.94)"/>',
  upload:
    '<path d="M12 16V3m-5 5 5-5 5 5M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4"/>',
  youtube:
    '<rect x="2" y="5" width="20" height="14" rx="4" fill="currentColor" stroke="none"/><path d="m10 9 5 3-5 3z" fill="#271b24" stroke="none"/>',
  instagram:
    '<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.5" r=".8"/>',
  chevron: '<path d="m9 6 6 6-6 6"/>',
  captions:
    '<rect x="2" y="5" width="20" height="14" rx="3"/><path d="M10 10a2.7 2.7 0 1 0 0 4m8-4a2.7 2.7 0 1 0 0 4"/>',
  crop: '<path d="M7 3v14h14M3 7h14v14"/>',
  music:
    '<path d="M9 17V5l12-2v12M9 9l12-2"/><ellipse cx="6" cy="18" rx="3" ry="2.5"/><ellipse cx="18" cy="16" rx="3" ry="2.5"/>',
  x: '<path d="m6 6 12 12M18 6 6 18"/>',
  play: '<path d="m7 4 13 8-13 8z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
  scissors:
    '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="m8 8 13 13M8 16 21 3"/>',
};
export const icon = (k) =>
  '<svg aria-hidden="true" class="ico" viewBox="0 0 24 24">' +
  (paths[k] || "") +
  "</svg>";
export function attach(root = document) {
  root.querySelectorAll("[data-icon]").forEach((el) => {
    el.insertAdjacentHTML("afterbegin", icon(el.dataset.icon));
    el.removeAttribute("data-icon");
  });
}
