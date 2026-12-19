// Hover cards: rich, pointer-reachable detail for an element with data-card="<kind>:<key>". Unlike
import './hovercard.css';
// data-hint (one line of help), a card holds a record: justification, price basis, source link. It
// opens after a short dwell, stays while the pointer is on the element or the card, and links in it
// are clickable. Renderers register per kind: registerCard('bom', key => html).
const kinds = new Map();
let card, target = null, openT = 0, closeT = 0;

export const registerCard = (kind, render) => kinds.set(kind, render);

function place(el) {
  const b = el.getBoundingClientRect(), w = card.offsetWidth, h = card.offsetHeight;
  const x = Math.min(innerWidth - w - 12, Math.max(12, b.left + 24));
  let y = b.bottom + 6; if (y + h > innerHeight - 12) y = Math.max(12, b.top - h - 6);
  card.style.left = x + 'px'; card.style.top = y + 'px';
}
function show(el) {
  // A native modal sits above every stacking context in the document.
  const host = el.closest('dialog[open]') ?? document.body;
  if (card.parentNode !== host) host.append(card);
  const [kind, ...rest] = el.dataset.card.split(':'), render = kinds.get(kind);
  const html = render?.(rest.join(':'), el);
  if (!html) return;
  target = el; card.innerHTML = html; card.classList.add('on'); place(el);
}
function hide() { target = null; card.classList.remove('on'); }

export function mountHovercards() {
  card = document.createElement('div'); card.className = 'hcard'; card.setAttribute('role', 'tooltip');
  document.body.append(card);
  document.addEventListener('pointerover', e => {
    if (card.contains(e.target)) { clearTimeout(closeT); return; }
    const el = e.target.closest?.('[data-card]');
    clearTimeout(openT);
    if (el === target) { clearTimeout(closeT); return; }
    if (el) openT = setTimeout(() => show(el), target ? 60 : 320);
    else if (target) { clearTimeout(closeT); closeT = setTimeout(hide, 180); }
  });
  // Keyboard: a focused element with a card opens it at once; leaving it closes it (review T-gap).
  document.addEventListener('focusin', e => { const el = e.target.closest?.('[data-card]'); if (el && e.target.matches(':focus-visible')) { clearTimeout(openT); show(el); } });
  document.addEventListener('focusout', e => { if (target && !card.contains(e.relatedTarget)) hide(); });
  document.addEventListener('pointerdown', e => { if (!card.contains(e.target)) { clearTimeout(openT); hide(); } });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && target) hide(); });
  document.addEventListener('close', e => {
    if (e.target.contains(card)) hide();
  }, true);
  new MutationObserver(() => { if (target && !target.isConnected) hide(); }).observe(document.body, { childList: true, subtree: true });
}
