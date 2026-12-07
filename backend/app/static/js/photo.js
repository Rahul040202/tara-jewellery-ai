// Search by photo

import { API_URL, remember, state } from './state.js';
import { $, el, icon, iconButton, imageInput, welcome } from './dom.js';
import { titleCase } from './format.js';
import { addMessage, buildThinking, scrollToBottom, scrollToMessage, setBusy, showError } from './messages.js';
import { showProducts } from './cards.js';
import { showMatchingSetFromImage } from './matching-set.js';

const MAX_IMAGE_BYTES = 8 * 1024 * 1024;
const MAX_IMAGE_SIDE = 1024;
const CATEGORIES = ['rings', 'earrings', 'necklaces', 'pendants', 'bangles', 'bracelets'];
const CATEGORY_PHRASE = {
  rings: 'a ring', earrings: 'a pair of earrings', necklaces: 'a necklace',
  pendants: 'a pendant', bangles: 'a bangle', bracelets: 'a bracelet',
};

const isImageFile = file => file && (file.type.startsWith('image/') || /\.(heic|heif)$/i.test(file.name));

/* Re-encode as a downscaled JPEG so HEIC, AVIF and large phone photos upload reliably. */
export async function prepareImage(file) {
  if (!isImageFile(file)) throw new Error('That file isn’t a photo. Choose a JPG, PNG, HEIC or WebP image.');
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
    const scale = Math.min(1, MAX_IMAGE_SIDE / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close();
    const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', 0.9));
    if (blob) return new File([blob], 'photo.jpg', { type: 'image/jpeg' });
  } catch {
    // The browser can't decode it (e.g. HEIC in Chrome); the server will try
  }
  if (file.size > MAX_IMAGE_BYTES) throw new Error('That photo is larger than 8 MB. Try a smaller one.');
  return file;
}

export function buildImageBubble(row, label = 'Find similar') {
  const bubble = $('.user-bubble', row.content);
  bubble.classList.add('image-bubble');
  const frame = el('div', 'image-placeholder');
  frame.append(icon('i-image'));
  const caption = el('span', 'image-caption');
  caption.append(icon('i-camera'), document.createTextNode(label));
  bubble.append(frame, caption);
  return src => {
    const thumb = document.createElement('img');
    thumb.alt = 'Your photo';
    thumb.addEventListener('load', () => { URL.revokeObjectURL(thumb.src); frame.replaceWith(thumb); }, { once: true });
    thumb.src = URL.createObjectURL(src);
  };
}

function describeLook(attributes = {}) {
  const look = (attributes.look || [])[0];
  const metal = (attributes.metal_colours || [])[0];
  const stones = (attributes.stone_colours || [])[0];
  const words = [look, metal && `${metal}-gold`].filter(Boolean).join(' ');
  return { words, stones: stones ? ` with ${stones} stones` : '' };
}

function imageSummary(applied, detected, attributes, chosen) {
  const { words, stones } = describeLook(attributes);
  const piece = detected ? CATEGORY_PHRASE[detected].replace(/^an? /, '') : 'piece';
  const seen = words || stones ? `Looks like a ${words ? `${words} ` : ''}${piece}${stones} to me. ` : detected ? `Looks like ${CATEGORY_PHRASE[detected]} to me. ` : '';
  if (chosen && applied) return `${seen}Showing only ${applied} that look like your photo.`;
  if (applied) return `${seen}Here are the closest ${applied} in the collection.`;
  return `${seen}Here are the closest pieces in the collection.`;
}

async function searchByImage(file, category = null) {
  if (!file) return;
  if (state.busy) state.controller?.abort();
  document.querySelectorAll('.followups').forEach(n => n.remove());
  document.body.classList.add('has-chat');
  welcome.hidden = true;

  const userRow = addMessage('user');
  const showThumb = buildImageBubble(userRow);
  const reply = addMessage('assistant');
  const results = el('div', 'image-results');
  reply.content.append(results);
  state.pinned = true;
  scrollToMessage(userRow);

  let upload;
  try {
    upload = await prepareImage(file);
  } catch (error) {
    showError(reply, userRow, error, {
      retryWith: () => pickPhoto('similar'),
      title: 'I couldn’t open that photo.',
      retryLabel: 'Choose another photo',
    });
    return;
  }
  showThumb(upload);
  await runImageSearch(upload, { userRow, reply, results }, category);
}

function buildCategoryFilter(file, view, applied, detected) {
  const active = applied || 'all';
  const row = el('div', 'image-filters');
  row.setAttribute('role', 'group');
  row.setAttribute('aria-label', 'Show only one type of piece');
  row.append(el('span', 'followups-label', 'Show only'));

  const addChip = (label, category, suggested = false) => {
    const chip = el('button', `chip chip-sm${category === active ? ' active' : ''}${suggested ? ' suggested' : ''}`);
    chip.type = 'button';
    chip.setAttribute('aria-pressed', String(category === active));
    if (suggested) {
      chip.title = `Your photo looks like ${label.toLowerCase()}`;
      chip.append(el('span', 'dot'));
    }
    chip.append(document.createTextNode(label));
    chip.addEventListener('click', () => { if (category !== active) runImageSearch(file, view, category); });
    row.append(chip);
  };

  addChip('All types', 'all');
  const ordered = detected ? [detected, ...CATEGORIES.filter(c => c !== detected)] : CATEGORIES;
  ordered.forEach(category => addChip(titleCase(category), category, category === detected));
  return row;
}

async function runImageSearch(file, view, category = null) {
  if (state.busy) state.controller?.abort();
  const id = ++state.requestId;
  state.controller = new AbortController();
  const thinking = buildThinking(category ? `Looking for ${category} like your photo…` : 'Looking for pieces like your photo…');
  view.results.replaceChildren(thinking);
  setBusy(true);

  try {
    const body = new FormData();
    body.append('image', file);
    if (category) body.append('category', category);
    const response = await fetch(`${API_URL}/api/search/image`, { method: 'POST', body, signal: state.controller.signal });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `Image search failed (${response.status}).`);
    if (id !== state.requestId) return;

    thinking.remove();
    if (data.is_jewellery === false) {
      view.results.append(el('div', 'assistant-copy', 'That doesn’t look like jewellery to me. Try a close photo of a ring, necklace, earrings, pendant, bangle or bracelet.'));
      return;
    }
    const applied = data.applied_category;
    view.results.append(
      el('div', 'assistant-copy image-summary', imageSummary(applied, data.detected_category, data.attributes, Boolean(category))),
      buildCategoryFilter(file, view, applied, data.detected_category),
    );
    const title = applied ? `like yours in ${applied}` : 'like yours';
    remember(data.products || []);
    if (!showProducts({ content: view.results }, data.products || [], {}, null, { title, allowMore: false })) {
      const message = applied
        ? `I couldn’t find any ${applied} that look like this. Try another type above.`
        : 'I couldn’t find anything in the collection that looks like this. Try a clearer, closer photo of the piece.';
      view.results.append(el('div', 'assistant-copy', message));
    }
    (data.groups || []).forEach(group => {
      showProducts({ content: view.results }, group.products, {}, null, { title: `${group.category} to match`, allowMore: false });
    });
    if (data.is_jewellery !== false && (data.products || []).length > 0) {
      const ctaWrap = el('div', 'image-set-cta');
      const ctaBtn = iconButton('btn btn-set-cta', 'i-set', 'Find a matching set');
      ctaBtn.addEventListener('click', () => showMatchingSetFromImage(file));
      ctaWrap.append(ctaBtn);
      view.results.append(ctaWrap);
      scrollToMessage(view.userRow);
    }
  } catch (error) {
    if (error.name === 'AbortError' || id !== state.requestId) return;
    showError({ ...view.reply, content: view.results }, view.userRow, error, {
      retryWith: () => searchByImage(file, category),
      title: 'The photo search didn’t finish.',
    });
  } finally {
    thinking.remove();
    if (id === state.requestId) { state.controller = null; setBusy(false); }
  }
}

// The same file input serves "Find similar" and "Matching set"
let photoMode = 'similar';
export function pickPhoto(mode) {
  photoMode = mode;
  imageInput.click();
}
// The composer camera always means "Find similar", even after a cancelled "Matching set" pick
$('.photo-btn').addEventListener('click', () => { photoMode = 'similar'; });

imageInput.addEventListener('change', () => {
  const file = imageInput.files[0];
  imageInput.value = '';  // picking the same photo again still fires change
  const mode = photoMode;
  photoMode = 'similar';
  if (mode === 'set') showMatchingSetFromImage(file);
  else searchByImage(file);
});
