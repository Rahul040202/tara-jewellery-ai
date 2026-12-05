// Text, price, image and gem formatting

import { API_URL } from './state.js';
import { el } from './dom.js';

export const titleCase = s => (s ? s.charAt(0).toUpperCase() + s.slice(1) : '');
export const clean = s => String(s || '').replace(/\s+/g, ' ').trim();
export const productKey = p => String(p.product_id ?? p.name ?? '');
const metalColours = p => (p.metal_colours || []).map(titleCase).join(' & ');
export const metalLine = p => [p.metal_purity, metalColours(p), p.metal].filter(Boolean).join(' ') || titleCase(p.category) || 'Fine jewellery';

export function formatPrice(price) {
  return price == null ? null : `₹${Number(price).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;
}

export function imageFor(product) {
  const category = (product.category || '').toLowerCase();
  const imageId = product.image_id || product.product_id;
  const url = imageId && category
    ? `${API_URL}/images/${encodeURIComponent(category)}/${encodeURIComponent(imageId)}.jpg`
    : product.image_url || '';
  return url ? url.replace('http://localhost:8000', API_URL) : '';
}

const GEM_COLOURS = {
  sapphire: '#1F3F9E', ruby: '#B3122A', emerald: '#0E7A3E', diamond: '#BFD3E6',
  amethyst: '#7B4BB0', pearl: '#E6DFCF', topaz: '#E3A72F', garnet: '#7F1020',
  opal: '#B9D8E8', turquoise: '#3BB5A9', aquamarine: '#7FD1D6', tanzanite: '#4B4FB3',
};
function gemColour(name) {
  const n = String(name).toLowerCase();
  const hit = Object.keys(GEM_COLOURS).find(key => n.includes(key));
  return hit ? GEM_COLOURS[hit] : '#C29B2E';
}

export function gemTag(name) {
  const tag = el('span', 'tag');
  const dot = el('i', 'gem-dot');
  dot.style.setProperty('--gem', gemColour(name));
  tag.append(dot, document.createTextNode(titleCase(String(name))));
  return tag;
}
/* ---------- Light, safe formatting for assistant text ---------- */

function inline(parent, text) {
  text.split(/(\*\*[^*]+\*\*|\*[^*\s][^*]*\*)/g).forEach(part => {
    if (!part) return;
    if (part.length > 4 && part.startsWith('**') && part.endsWith('**')) parent.append(el('strong', '', part.slice(2, -2)));
    else if (part.length > 2 && part.startsWith('*') && part.endsWith('*')) parent.append(el('em', '', part.slice(1, -1)));
    else parent.append(document.createTextNode(part));
  });
}

export function renderRich(target, text) {
  const frag = document.createDocumentFragment();
  text.replace(/\r/g, '').trim().split(/\n{2,}/).forEach(block => {
    const lines = block.split('\n').filter(l => l.trim());
    if (!lines.length) return;
    const bullet = /^\s*[-*•]\s+/;
    const numbered = /^\s*\d+[.)]\s+/;
    if (lines.every(l => bullet.test(l))) {
      const ul = el('ul');
      lines.forEach(l => { const li = el('li'); inline(li, l.replace(bullet, '')); ul.append(li); });
      frag.append(ul);
    } else if (lines.every(l => numbered.test(l))) {
      const ol = el('ol');
      lines.forEach(l => { const li = el('li'); inline(li, l.replace(numbered, '')); ol.append(li); });
      frag.append(ol);
    } else {
      const p = el('p');
      lines.forEach((l, i) => { if (i) p.append(document.createElement('br')); inline(p, l.replace(/^#{1,6}\s+/, '')); });
      frag.append(p);
    }
  });
  target.replaceChildren(frag);
}
