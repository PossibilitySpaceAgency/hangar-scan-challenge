// The only tooltip in the app: any element with data-hint (HTML) shows it below itself on hover or
// keyboard focus. data-help (plain text, legacy panels) and native title attributes are shown the
// same way, so the browser's grey tooltip never appears.
let box, current = null;
const SEL = '[data-hint],[data-help],[title]';
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
function text(el) {
  if (el.hasAttribute('title')) {
    const t = el.getAttribute('title');
    el.removeAttribute('title');
    if (!el.dataset.hint && t && !el.matches('iframe')) el.dataset.hint = esc(t);
  }
  return el.dataset.hint ?? (el.dataset.help ? esc(el.dataset.help) : '');
}
function show(el) {
  const html = text(el);
  if (!html) return hide();
  // A native modal sits above every stacking context in the document.
  const host = el.closest('dialog[open]') ?? document.body;
  if (box.parentNode !== host) host.append(box);
  current = el; box.innerHTML = html; box.classList.add('on');
  const b = el.getBoundingClientRect(), w = box.offsetWidth, h = box.offsetHeight;
  const x = Math.min(innerWidth - w - 8, Math.max(8, b.left + b.width / 2 - w / 2));
  let y = b.bottom + 6; if (y + h > innerHeight - 8) y = Math.max(8, b.top - h - 6);
  box.style.left = x + 'px'; box.style.top = y + 'px';
}
function hide() { current = null; box.classList.remove('on'); }
export { hide as hideHint };
// A hint that follows the pointer along a wide element (the run timeline), placed above it.
export function floatHint(el, html, x) {
  if (!html) return hide();
  if (box.parentNode !== document.body) document.body.append(box);
  current = el; box.innerHTML = html; box.classList.add('on');
  const b = el.getBoundingClientRect(), w = box.offsetWidth, h = box.offsetHeight;
  box.style.left = Math.min(innerWidth - w - 8, Math.max(8, x - w / 2)) + 'px';
  box.style.top = Math.max(8, b.top - h - 8) + 'px';
}
export function mountHints() {
  box = document.createElement('div'); box.className = 'hint'; box.setAttribute('role', 'tooltip');
  document.body.append(box);
  // After a click the hint stays hidden until the pointer moves to another element, so a re-rendered
  // control under a still pointer doesn't pop its hint back over the panels.
  let quiet = null;
  document.addEventListener('pointerover', e => {
    const el = e.target.closest?.(SEL);
    if (quiet && el && (el === quiet || el.dataset.hint === quiet.dataset.hint)) return;
    quiet = null;
    if (el && el !== current) show(el); else if (!el && current) hide();
  });
  document.addEventListener('pointerdown', e => { quiet = e.target.closest?.(SEL) ?? null; hide(); });
  document.documentElement.addEventListener('pointerleave', hide);
  document.addEventListener('focusin', e => { const el = e.target.closest?.(SEL); if (el && e.target.matches(':focus-visible')) show(el); });
  document.addEventListener('focusout', hide);
  document.addEventListener('scroll', hide, true);
  document.addEventListener('close', e => {
    if (e.target.contains(box)) hide();
  }, true);
  new MutationObserver(() => { if (current && !current.isConnected) hide(); }).observe(document.body, { childList: true, subtree: true });
  // A modal opening (or closing) under a still pointer clears the hint of the button that opened it.
  new MutationObserver(() => { if (current && !box.closest('dialog[open]')) hide(); }).observe(document.body, { attributes: true, attributeFilter: ['open'], subtree: true });
}
