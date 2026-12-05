// Product cards and result grids

import { API_URL, remember, state } from './state.js';
import { el, icon, iconButton } from './dom.js';
import { clean, formatPrice, gemTag, imageFor, metalLine, titleCase } from './format.js';
import { buildSaveButton } from './saved.js';
import { scrollToBottom } from './messages.js';
import { openDetail } from './sheet.js';
import { showSimilar } from './similar.js';
import { showMatchingSet } from './matching-set.js';

export function buildPhoto(product, extraClass = '') {
  const photo = el('div', `product-photo ${extraClass}`.trim());
  const fallback = el('div', 'photo-fallback');
  fallback.append(icon('i-gem', 'fallback-gem'));
  photo.append(fallback);
  const src = imageFor(product);
  if (src) {
    const img = document.createElement('img');
    img.alt = '';
    img.loading = 'lazy';
    img.decoding = 'async';
    img.addEventListener('load', () => photo.classList.add('loaded'));
    img.addEventListener('error', () => img.remove());
    img.src = src;
    photo.append(img);
  }
  return photo;
}

export function buildPrice(product, className) {
  const price = formatPrice(product.price);
  const node = el('span', `${className}${price ? '' : ' request'}`, price || 'Price on request');
  return node;
}

export function renderProduct(product, { featured = false, badge = false, index = 0 } = {}) {
  const card = el('article', `product-card${featured ? ' featured' : ''}`);
  card.dataset.productId = String(product.product_id ?? '');
  card.style.setProperty('--i', index);

  const photo = buildPhoto(product);
  if (badge) {
    const b = el('span', 'badge');
    b.append(icon('i-spark'), document.createTextNode('Best match'));
    photo.append(b);
  }
  photo.append(buildSaveButton(product));

  const info = el('div', 'product-info');
  info.append(el('p', 'metal', metalLine(product)));
  info.append(el('h3', '', product.name || 'A timeless piece'));
  if (featured && product.description) info.append(el('p', 'product-description', clean(product.description)));

  const tags = el('div', 'tag-row');
  const stones = product.stone_types?.length ? product.stone_types : product.gemstones || [];
  stones.slice(0, 2).forEach(g => tags.append(gemTag(g)));
  (product.styles || []).slice(0, 1).forEach(s => tags.append(el('span', 'tag', titleCase(String(s)))));
  if (tags.children.length) info.append(tags);

  const foot = el('div', 'product-foot');
  const name = product.name || 'this piece';
  const similar = iconButton('card-btn', 'i-similar', 'Similar');
  similar.setAttribute('aria-label', `Show pieces that look like ${name}`);
  similar.addEventListener('click', event => { event.stopPropagation(); showSimilar(product); });
  const setBtn = iconButton('card-btn set', 'i-set', 'Matching set');
  setBtn.setAttribute('aria-label', `Show a matching set for ${name}`);
  setBtn.addEventListener('click', event => { event.stopPropagation(); showMatchingSet(product); });
  // Details opens through the card's own click handler
  const details = iconButton('card-btn details', 'i-eye', 'Details');
  details.setAttribute('aria-label', `View details for ${name}`);
  const buttons = el('div', 'card-actions');
  buttons.append(similar, setBtn, details);
  foot.append(buildPrice(product, 'product-price'), buttons);
  info.append(foot);

  card.append(photo, info);
  card.addEventListener('click', () => openDetail(product));
  return card;
}

export function showProducts(reply, products, filters = {}, before = null, { title = 'for you', allowMore = true, query = null } = {}) {
  if (!products.length) return 0;
  const block = el('section', 'recommendation-block');
  block.setAttribute('aria-label', 'Recommended pieces');

  const heading = el('div', 'results-heading');
  heading.append(el('p', 'results-title', `${products.length} ${products.length === 1 ? 'piece' : 'pieces'} ${title}`), el('span', 'rule'));

  const grid = el('div', 'product-grid');
  products.forEach((product, index) => grid.append(renderProduct(product, {
    featured: index === 0,
    badge: index === 0 && products.length > 1,
    index,
  })));

  block.append(heading, grid);
  if (allowMore && query && products.length >= 10) {
    const moreWrap = el('div', 'load-more-wrap');
    const more = el('button', 'load-more-btn', 'Load more pieces');
    more.type = 'button';
    const page = { filters, query };
    more.addEventListener('click', () => loadMoreProducts(more, grid, heading, page));
    moreWrap.append(more);
    block.append(moreWrap);
  }
  // Photos first: the cards sit above the reply text that streams in below them.
  if (before) reply.content.insertBefore(block, before);
  else reply.content.append(block);
  scrollToBottom();
  return products.length;
}

async function loadMoreProducts(button, grid, heading, page) {
  const currentCount = grid.children.length;
  const limit = 9;
  const onScreen = [...grid.children].map(card => card.dataset.productId).filter(Boolean);
  // The latest results may have grown through "show more" in the chat too
  const latest = page.query === state.chatContext.query;
  const exclude = [...new Set([...onScreen, ...(latest ? state.chatContext.shown_ids : [])])];
  button.disabled = true;
  button.textContent = 'Finding more pieces…';
  try {
    const response = await fetch(`${API_URL}/api/search/products`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ query: page.query, filters: page.filters || {}, exclude_ids: exclude, limit }),
    });
    if (!response.ok) throw new Error('Could not show more pieces. Please try again.');
    const payload = await response.json();
    const next = (payload.products || []).filter(product => !exclude.includes(String(product.product_id)));
    next.forEach((product, index) => grid.append(renderProduct(product, { index: currentCount + index })));
    if (latest) remember(next, { append: true });
    heading.querySelector('.results-title').textContent = `${grid.children.length} ${grid.children.length === 1 ? 'piece' : 'pieces'} for you`;
    if (next.length < limit || grid.children.length >= 200) {
      button.closest('.load-more-wrap').remove();
    } else {
      button.disabled = false;
      button.textContent = 'Load more pieces';
    }
    scrollToBottom();
  } catch (error) {
    button.disabled = false;
    button.textContent = error.message || 'Try loading more';
  }
}
