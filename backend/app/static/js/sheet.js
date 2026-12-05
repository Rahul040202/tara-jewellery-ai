// Side panel: piece details and saved pieces

import { API_URL, state } from './state.js';
import { $, el, icon, iconButton, sheet, sheetBack, sheetBody, sheetTitle } from './dom.js';
import { clean, formatPrice, metalLine, productKey } from './format.js';
import { saved, toggleSaved } from './saved.js';
import { buildPhoto, buildPrice } from './cards.js';
import { sendMessage } from './chat.js';
import { showSimilar } from './similar.js';
import { showMatchingSet } from './matching-set.js';

function openSheet(next) {
  state.sheetState = next;
  renderSheet();
  if (!sheet.open) sheet.showModal();
  sheetBody.scrollTop = 0;
}

function renderSheet() {
  if (state.sheetState.type === 'saved') renderSaved();
  else renderDetail(state.sheetState.product, state.sheetState.back, state.sheetState);
}

export async function openDetail(product, back = false) {
  const productId = product.product_id;
  if (productId) state.chatContext.focus_id = String(productId);
  const detail = { type: 'detail', product, back, loading: Boolean(productId), error: null };
  openSheet(detail);
  if (!productId) return;

  try {
    const response = await fetch(`${API_URL}/api/products/${encodeURIComponent(productId)}`);
    if (!response.ok) throw new Error(response.status === 404 ? 'This piece is no longer in the catalogue.' : 'Could not load full product details.');
    const details = await response.json();
    if (state.sheetState === detail) {
      detail.product = details;
      detail.loading = false;
      renderSheet();
    }
  } catch (error) {
    if (state.sheetState === detail) {
      detail.loading = false;
      detail.error = error.message;
      renderSheet();
    }
  }
}

function specRow(label, value) {
  const row = el('div', 'spec-row');
  const dd = el('dd');
  if (typeof value === 'string') dd.textContent = value; else dd.append(...value);
  row.append(el('dt', '', label), dd);
  return row;
}

function renderDetail(product, back, detail = {}) {
  sheetTitle.textContent = 'Piece details';
  sheetBack.hidden = !back;

  const name = product.name || 'this piece';
  const frag = document.createDocumentFragment();
  frag.append(buildPhoto(product, 'detail-photo'));

  const text = el('div', 'detail-text');
  text.append(el('p', 'metal', metalLine(product)));
  text.append(el('h3', 'detail-name', product.name || 'A timeless piece'));
  text.append(buildPrice(product, 'detail-price'));
  if (product.description) text.append(el('p', 'detail-desc', clean(product.description)));

  const specs = el('dl', 'specs');
  const omitted = new Set(['_id', 'product_id', 'name', 'price', 'description', 'image_url', 'attribute_sources']);
  Object.entries(product).forEach(([key, value]) => {
    if (omitted.has(key) || value == null || value === '' || (Array.isArray(value) && !value.length)) return;
    const label = key.replace(/_/g, ' ').replace(/\b\w/g, char => char.toUpperCase());
    const formatted = Array.isArray(value)
      ? value.map(item => typeof item === 'object' ? JSON.stringify(item) : String(item)).join(', ')
      : typeof value === 'object' ? JSON.stringify(value) : String(value);
    specs.append(specRow(label, formatted));
  });
  if (specs.children.length) text.append(specs);
  frag.append(text);
  if (detail.loading) frag.append(el('p', 'detail-status', 'Loading full product details…'));
  else if (detail.error) frag.append(el('p', 'detail-status', detail.error));

  const actions = el('div', 'sheet-actions');
  const ask = iconButton('btn btn-primary', 'i-chat', 'Ask Tara about this');
  ask.addEventListener('click', () => { sheet.close(); sendMessage(`Tell me more about the ${name}.`, { interrupt: true }); });

  const save = el('button', 'btn');
  save.type = 'button';
  save.dataset.saveKey = productKey(product);
  save.setAttribute('aria-pressed', String(saved.has(productKey(product))));
  save.append(icon('i-heart', 'icon i-off'), icon('i-heart-fill', 'icon i-on'), el('span', 'save-label', saved.has(productKey(product)) ? 'Saved' : 'Save'));
  save.addEventListener('click', () => toggleSaved(product));

  const similar = iconButton('btn', 'i-similar', 'Similar');
  similar.addEventListener('click', () => { sheet.close(); showSimilar(product); });

  const completeSet = iconButton('btn set', 'i-set', 'Matching set');
  completeSet.addEventListener('click', () => { sheet.close(); showMatchingSet(product); });

  actions.append(ask, save, similar, completeSet);
  frag.append(actions);
  sheetBody.replaceChildren(frag);
}

export function renderSaved() {
  sheetTitle.textContent = 'Saved pieces';
  sheetBack.hidden = true;

  if (!saved.size) {
    const empty = el('div', 'empty');
    empty.append(icon('i-gem', 'icon'), el('h3', '', 'Nothing saved yet'), el('p', '', 'Tap the heart on any piece to keep it here while you keep looking.'));
    sheetBody.replaceChildren(empty);
    return;
  }

  const list = el('ul', 'saved-list');
  [...saved.values()].reverse().forEach(product => {
    const li = el('li', 'saved-item');
    li.append(buildPhoto(product));

    const meta = el('div', 'saved-meta');
    const open = el('button', 'open-btn');
    open.type = 'button';
    open.append(el('strong', '', product.name || 'A timeless piece'));
    meta.append(open, el('span', '', [metalLine(product), formatPrice(product.price)].filter(Boolean).join(', ')));
    li.append(meta);

    const remove = el('button', 'icon-btn remove-btn');
    remove.type = 'button';
    remove.setAttribute('aria-label', `Remove ${product.name || 'this piece'} from saved`);
    remove.append(icon('i-heart-fill'));
    remove.addEventListener('click', event => { event.stopPropagation(); toggleSaved(product); });
    li.append(remove);

    li.addEventListener('click', () => openDetail(product, true));
    list.append(li);
  });
  sheetBody.replaceChildren(list);
}

sheet.addEventListener('click', event => { if (event.target === sheet) sheet.close(); });
$('#sheet-close').addEventListener('click', () => sheet.close());
sheetBack.addEventListener('click', () => openSheet({ type: 'saved' }));
$('#open-saved').addEventListener('click', () => openSheet({ type: 'saved' }));
