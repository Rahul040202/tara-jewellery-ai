// Page elements and small DOM builders

export const $ = (selector, root = document) => root.querySelector(selector);

export const stage = $('#stage');
export const messagesEl = $('#messages');
export const welcome = $('#welcome');
export const form = $('#composer');
export const input = $('#prompt');
export const sendButton = $('#send');
export const imageInput = $('#image-input');
export const sheet = $('#sheet');
export const sheetTitle = $('#sheet-title');
export const sheetBody = $('#sheet-body');
export const sheetBack = $('#sheet-back');
export const savedCount = $('#saved-count');
export const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

export function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

const SVG_NS = 'http://www.w3.org/2000/svg';
export function icon(name, className = 'icon') {
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('class', className);
  svg.setAttribute('aria-hidden', 'true');
  const use = document.createElementNS(SVG_NS, 'use');
  use.setAttribute('href', `#${name}`);
  svg.append(use);
  return svg;
}

export function iconButton(className, iconName, label) {
  const btn = el('button', className);
  btn.type = 'button';
  btn.append(icon(iconName), el('span', '', label));
  return btn;
}
