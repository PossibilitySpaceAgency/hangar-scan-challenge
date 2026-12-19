// Shared context handed to panels: state, data, and standard-part helpers.
import { state, set, on, emit } from './state.js';
import { D } from './data.js';
import { tip } from './chrome/tip.js';

// Add a native control binding with a tooltip. opts.exp marks experimental; opts.off disables with a reason.
function bind(folder, obj, key, opts = {}, onChange) {
  const { label, tip: t, exp, off, ...params } = opts;
  const b = folder.addBinding(obj, key, { label: exp ? `${label ?? key} (exp)` : label ?? key, ...params });
  if (exp) { b.element.dataset.exp = '1'; b.hidden = !state.exp; }
  if (off) b.disabled = true;
  tip(b.element.querySelector('.control-label') ?? b.element, (t ?? '') + (off ? ` Not wired in pass 1: ${off}.` : ''));
  if (onChange) b.on('change', ev => onChange(ev.value));
  return b;
}
function button(folder, title, t, fn, off) {
  const b = folder.addButton({ title });
  if (off) b.disabled = true; else b.on('click', fn);
  tip(b.element, (t ?? '') + (off ? ` Not wired in pass 1: ${off}.` : ''));
  return b;
}
function monitor(folder, label, t, get) { // read-only text row
  const o = { v: String(get()) };
  const b = folder.addBinding(o, 'v', { label, readonly: true });
  tip(b.element.querySelector('.control-label') ?? b.element, t);
  return b;
}
export const ctx = { state, D, set, on, emit, tip, bind, button, monitor };
