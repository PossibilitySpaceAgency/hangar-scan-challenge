// Drilldown for sidebar sections (sidebar audit 12/18): the headline stays visible, the detail a
// reader needs only to check or explore a number sits one click away. Open state survives redraws.
import { esc } from './kit.js';

const opened = new Set();
export const drill = (key, label, html) => html ? `<details class="drill" data-drill="${esc(key)}" ${opened.has(key) ? 'open' : ''}><summary>${esc(label)}</summary><div class="dbody">${html}</div></details>` : '';
document.addEventListener('toggle', e => { const k = e.target.dataset?.drill; if (k) (e.target.open ? opened.add(k) : opened.delete(k)); }, true);
