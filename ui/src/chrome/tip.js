// Tooltips go through the one shell tooltip (shell/hint.js): no second, grey tooltip style.
// tip() keeps the old call sites working by turning their plain text into a data-hint.
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

export function tip(el, text) {
  if (!el || !text) return el;
  el.dataset.hint = esc(text);
  el.dataset.tip = '1';
  return el;
}

// Explanations on static table headings are also keyboard accessible.
export function explain(cell, text) {
  cell.tabIndex = 0;
  cell.classList.add('explained');
  tip(cell, text);
}
