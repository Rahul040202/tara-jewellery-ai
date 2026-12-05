// Saved pieces, kept in this browser

import { state } from './state.js';
import { el, icon, savedCount, sheet } from './dom.js';
import { productKey } from './format.js';
import { renderSaved } from './sheet.js';

const STORE_KEY = 'tara.saved.v1';

const SNAPSHOT_FIELDS = ['product_id', 'name', 'category', 'metal', 'metal_purity', 'metal_colours', 'price', 'gemstones', 'stone_types', 'styles', 'description', 'image_url'];
function snapshot(product) {
  const out = {};
  SNAPSHOT_FIELDS.forEach(f => { if (product[f] != null) out[f] = product[f]; });
  return out;
}

function loadSaved() {
  try {
    const list = JSON.parse(localStorage.getItem(STORE_KEY) || '[]');
    return new Map(list.map(p => [productKey(p), p]));
  } catch { return new Map(); }
}
function persistSaved() {
  try { localStorage.setItem(STORE_KEY, JSON.stringify([...saved.values()])); } catch { /* storage unavailable */ }
}

export function toggleSaved(product) {
  const key = productKey(product);
  if (saved.has(key)) saved.delete(key); else saved.set(key, snapshot(product));
  persistSaved();
  syncSaved();
}

export function syncSaved() {
  savedCount.textContent = saved.size;
  savedCount.hidden = saved.size === 0;
  document.querySelectorAll('[data-save-key]').forEach(btn => {
    const on = saved.has(btn.dataset.saveKey);
    btn.setAttribute('aria-pressed', String(on));
    const label = btn.querySelector('.save-label');
    if (label) label.textContent = on ? 'Saved' : 'Save';
  });
  if (sheet.open && state.sheetState?.type === 'saved') renderSaved();
}

export function buildSaveButton(product) {
  const btn = el('button', 'save-btn');
  btn.type = 'button';
  btn.dataset.saveKey = productKey(product);
  btn.setAttribute('aria-pressed', String(saved.has(productKey(product))));
  btn.setAttribute('aria-label', `Save ${product.name || 'this piece'}`);
  btn.append(icon('i-heart', 'icon i-off'), icon('i-heart-fill', 'icon i-on'));
  btn.addEventListener('click', event => {
    event.stopPropagation();
    toggleSaved(product);
    btn.classList.remove('pop'); void btn.offsetWidth; btn.classList.add('pop');
  });
  return btn;
}

export const saved = loadSaved();
