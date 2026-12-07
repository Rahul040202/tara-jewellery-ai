// State shared by every module

export const API_URL = window.TARA_API_URL || window.location.origin;
export const HISTORY_LIMIT = 6;

export function emptyContext() {
  return { shown_ids: [], filters: {}, query: null, focus_id: null };
}

// Imported bindings can't be reassigned, so modules change fields of this object
export const state = {
  busy: false,
  controller: null,
  requestId: 0,
  pinned: true,               // is the reader at the bottom of the conversation?
  anchored: false,            // holding a question at the top while its results are read
  // What the chat shows, sent with each message so "the second one" or "show more" make sense
  chatContext: emptyContext(),
  conversation: [],           // customer messages sent in this chat, oldest first
  sheetState: null,           // { type: 'saved' } | { type: 'detail', product, back }
};

/* Remember the pieces on screen: a new result set, or more appended to the last one. */
export function remember(products, { filters = {}, query = null, append = false } = {}) {
  const ids = products.map(product => String(product.product_id ?? '')).filter(Boolean);
  if (append) {
    state.chatContext.shown_ids = [...new Set([...state.chatContext.shown_ids, ...ids])];
  } else {
    state.chatContext = { ...state.chatContext, shown_ids: ids, filters, query };
  }
}
