// Showcase modals (project lead 12/18 09:28 PT: "a modal for each modality/platform (cameras, ground robot,
// drone) that rotates an animated model and has images/specs/copy"). One <dialog>: a turntable on the
// left, the platform's copy, specs and BOM lines on the right, tabs to step between platforms.
// openProduct(id) opens the same dialog on one catalogue product, with its full card.
// Any element with data-showcase="cameras|ground|drone" or data-product-modal="<id>" opens it.
import './showcase.css';
import { mountStage, recordClip } from './stage.js';
import { KINDS, title, hero, why, specs, parts, product, modelNote, mainProducts } from './content.js';
import { photos } from './photos.js';
import { known } from '../../viewport/models/index.js';
import { renderProduct } from '../../panels/shared/product/index.js';
import { esc } from '../sec/kit.js';

let dlg, stage = null;

const X = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.6"/></svg>';
function shell() {
  if (dlg) return dlg;
  dlg = document.createElement('dialog');
  dlg.className = 'sc';
  dlg.setAttribute('aria-label', 'Platform showcase');
  dlg.innerHTML = `<header><nav class="sc-tabs" role="tablist">${Object.entries(KINDS).map(([k, v]) => `<button role="tab" data-kind="${k}">${esc(v.tab)}</button>`).join('')}</nav><span class="grow"></span><button class="ib sc-x" aria-label="Close" data-hint="Close (Esc)">${X}</button></header>`
    + '<div class="sc-body"><div class="sc-stage"><div class="sc-cv"></div><div class="sc-acts"><button class="sc-pause" data-hint="Pause or resume the turntable">Pause</button><button class="sc-clip" data-hint="Record 8 s of the turntable as a WebM video">Save clip</button></div></div><article class="sc-text"></article></div>';
  document.body.append(dlg);
  dlg.addEventListener('click', e => {
    if (e.target === dlg) return dlg.close(); // backdrop
    const b = e.target.closest('button'); if (!b) return;
    if (b.classList.contains('sc-x')) dlg.close();
    else if (b.dataset.kind) showPlatform(b.dataset.kind);
    else if (b.dataset.product) showProduct(b.dataset.product);
    else if (b.classList.contains('sc-pause')) b.textContent = stage?.toggle() ? 'Pause' : 'Turn';
    else if (b.classList.contains('sc-clip')) clip(b);
  });
  dlg.addEventListener('close', () => { stage?.dispose(); stage = null; });
  return dlg;
}

function clip(b) {
  if (!stage || b.disabled) return;
  b.disabled = true; b.textContent = 'Recording…';
  recordClip(stage.canvas, dlg.dataset.clip || 'hsc-model').catch(e => { b.dataset.hint = e.message.replace(/[<>&]/g, ''); }).finally(() => { b.disabled = false; b.textContent = 'Save clip'; });
}

function restage(opts) {
  dlg.querySelector('.sc-text').scrollTop = 0;
  dlg.querySelector('.sc-pause').textContent = 'Pause';
  stage?.dispose();
  const host = dlg.querySelector('.sc-cv');
  stage = opts ? mountStage(host, opts) : null;
  dlg.querySelector('.sc-stage').hidden = !opts;
}
function tabs(kind) { for (const b of dlg.querySelectorAll('.sc-tabs [data-kind]')) b.setAttribute('aria-selected', String(b.dataset.kind === kind)); }

function showPlatform(kind) {
  const k = KINDS[kind];
  tabs(kind); dlg.dataset.clip = k.clip;
  dlg.querySelector('.sc-text').innerHTML = `<p class="sc-eyebrow">${esc(k.eyebrow)}</p><h2>${esc(title(kind))}</h2><p class="sc-lede">${esc(k.what)}</p>`
    + photos(mainProducts(kind).map(p => p.id)) + hero(kind) + why(kind) + specs(kind) + parts(kind) + modelNote;
  restage({ kind });
}

function showProduct(id) {
  const p = product(id);
  tabs(null); dlg.dataset.clip = 'hsc-' + id;
  const text = dlg.querySelector('.sc-text');
  text.innerHTML = '';
  if (!p) { text.innerHTML = `<p class="fn">No catalogue product ${esc(id)}.</p>`; restage(null); return; }
  const card = document.createElement('div'); card.className = 'sc-card';
  text.insertAdjacentHTML('beforeend', photos([id]));
  text.append(card);
  renderProduct(card, p);
  restage(known(id) ? { productId: id } : null);
}

function open(fn, arg) {
  shell();
  if (!dlg.open) dlg.showModal();
  fn(arg);
}
export const openShowcase = (kind = 'ground') => open(showPlatform, KINDS[kind] ? kind : 'ground');
export const openProduct = id => open(showProduct, id);

// Delegated: buttons anywhere in the shell open a platform or a product.
export function mountShowcase() {
  document.addEventListener('click', e => {
    const t = e.target.closest('[data-showcase],[data-product-modal]');
    if (!t || t.closest('dialog.sc')) return;
    e.preventDefault(); e.stopPropagation();
    if (t.dataset.showcase) openShowcase(t.dataset.showcase); else openProduct(t.dataset.productModal);
  }, true);
}

// Small trigger for a section: an expand icon plus label.
export const showcaseButton = kind => `<button class="sc-open" data-showcase="${kind}" data-hint="Open the ${esc(KINDS[kind].tab.toLowerCase())} showcase: model, specs, BOM">Showcase ⤢</button>`;
