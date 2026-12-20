'use strict';
const viewClock = {serial: 0, overlay: 0, active: null};
function paintNavigation() {
  const node = document.getElementById('navigation-pulse');
  if (!node) return;
  node.hidden = !viewClock.active;
  node.textContent = viewClock.active?.label || '';
}
function resetNavigation() {
  viewClock.serial++;
  viewClock.active = null;
  paintNavigation();
}
async function requestView({label, load, commit}) {
  const entry = {id: ++viewClock.serial, label: label || T('Открываю…', 'Opening…')};
  const current = () => viewClock.serial === entry.id;
  viewClock.active = entry;
  paintNavigation();
  try {
    await flush();
    if (!current()) return false;
    const data = load ? await load() : undefined;
    if (!current()) return false;
    if (load) await flush();
    if (!current()) return false;
    commit(data);
    return true;
  } catch (error) {
    if (current()) throw error;
    return false;
  } finally {
    if (current()) {
      viewClock.active = null;
      paintNavigation();
    }
  }
}
function overlayTicket() {
  const seq = ++viewClock.overlay,
    nav = viewClock.serial,
    book = S.p?.id,
    view = S.view;
  const surface = [...document.querySelectorAll('dialog[open]')].at(-1) || null;
  return () =>
    seq === viewClock.overlay &&
    nav === viewClock.serial &&
    book === S.p?.id &&
    view === S.view &&
    surface === ([...document.querySelectorAll('dialog[open]')].at(-1) || null);
}
function whenDialogOpened() {
  viewClock.overlay++;
  if (viewClock.active) resetNavigation();
}

function focusSnapshot(element = document.activeElement) {
  const scope = document.getElementById('app');
  if (!element || !scope?.contains(element)) return null;
  const doc = document.querySelector('#workspace');
  const snap = {
    node: element,
    view: S.view,
    book: S.p?.id,
    scene: S.sid,
    local: scope.dataset?.surface,
    id: element.id || null,
    key: element.dataset?.focusKey || null,
    viewport: window.scrollY,
    scroll: element.scrollTop,
    selection:
      typeof element.selectionStart === 'number'
        ? [element.selectionStart, element.selectionEnd, element.selectionDirection]
        : null,
  };
  if (!snap.id && !snap.key && doc?.contains(element)) {
    const label = element.getAttribute('aria-label');
    if (label) snap.label = label;
  }
  return snap;
}
function restoreFocus(snap, {fallback = false} = {}) {
  if (!snap || document.querySelector('dialog[open]')) return false;
  if (snap.view !== S.view || snap.book !== S.p?.id || snap.scene !== S.sid) {
    if (fallback) document.getElementById('workspace')?.focus({preventScroll: true});
    return false;
  }
  let node = snap.node?.isConnected ? snap.node : snap.id && document.getElementById(snap.id);
  if (!node && snap.key)
    node = [...document.querySelectorAll('[data-focus-key]')].find(
      (x) => x.dataset.focusKey === snap.key
    );
  if (!node && snap.label)
    node = [...document.querySelectorAll('#workspace [aria-label]')].find(
      (x) => x.getAttribute('aria-label') === snap.label
    );
  if (node && !node.disabled && node.getClientRects().length) {
    node.focus({preventScroll: true});
    if (snap.selection && typeof node.setSelectionRange === 'function') {
      try {
        node.setSelectionRange(...snap.selection);
      } catch {}
    }
    if (typeof snap.scroll === 'number') node.scrollTop = snap.scroll;
    return true;
  }
  if (fallback) document.getElementById('workspace')?.focus({preventScroll: true});
  return false;
}

function editorSnapshot() {
  const t = document.getElementById('manuscript-text');
  if (!t) return null;
  return {
    key: t.dataset.sceneKey,
    scroll: t.scrollTop,
    selection: [t.selectionStart, t.selectionEnd, t.selectionDirection],
  };
}
function restoreEditor(memo) {
  const t = document.getElementById('manuscript-text');
  if (!t || !memo?.key || t.dataset.sceneKey !== memo.key) return;
  t.setSelectionRange(...memo.selection);
  t.scrollTop = memo.scroll;
}
