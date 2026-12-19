// Small dropdown used by the toolbar and the Sim dock. The menu lives in <body> with fixed
// position, so viewport and footer overflow never clip the menu.
import { tip } from './tip.js';

const all = new Set();
const closeAll = except => all.forEach(d => { if (d !== except) d.close(); });

document.addEventListener('pointerdown', e => {
  if (e.target.closest('.menu') || e.target.closest('.mb')) return;
  closeAll();
}, true);
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeAll(); });
window.addEventListener('resize', () => closeAll());

export function dropdown(label, tipText, { up = false, pane = false } = {}) {
  const mb = document.createElement('div'); mb.className = 'mb';
  const vb = document.createElement('button'); vb.type = 'button'; vb.setAttribute('aria-expanded', 'false'); vb.className = 'vb'; vb.innerHTML = `${label}<span class="v"></span>`;
  const menu = document.createElement('div'); menu.className = `menu${pane ? ' pane' : ''}`;
  mb.append(vb); document.body.append(menu);
  const d = {
    mb, vb, menu,
    value: t => { vb.querySelector('.v').textContent = t; },
    close: () => { menu.classList.remove('show'); mb.classList.remove('open'); vb.setAttribute('aria-expanded', 'false'); },
    open: () => {
      closeAll(d);
      const r = vb.getBoundingClientRect();
      menu.classList.add('show'); mb.classList.add('open'); vb.setAttribute('aria-expanded', 'true');
      const w = menu.offsetWidth, h = menu.offsetHeight;
      menu.style.left = Math.max(4, Math.min(r.left, innerWidth - w - 4)) + 'px';
      const roomBelow = innerHeight - r.bottom, goUp = up ? r.top > h + 10 || r.top > roomBelow : roomBelow < h + 10 && r.top > roomBelow;
      menu.style.top = (goUp ? Math.max(4, r.top - h - 6) : r.bottom + 4) + 'px';
    },
  };
  vb.addEventListener('click', () => (menu.classList.contains('show') ? d.close() : d.open()));
  all.add(d);
  tip(vb, tipText, up ? 'top' : 'bottom');
  return d;
}
