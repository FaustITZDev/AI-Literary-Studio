'use strict';
const S = {
  lang: 'ru',
  mode: 'mentor',
  view: 'library',
  p: null,
  projects: [],
  roles: [],
  providers: [],
  presets: [],
  skills: [],
  globalSkills: [],
  sid: null,
  read: false,
  readScope: 'scene',
  readFinal: false,
  focus: false,
  menu: false,
  drawer: 'canon',
  boardTab: 'board',
  studioTab: 'compose',
  jobs: new Map(),
  draft: null,
  savePromise: null,
  timer: null,
  prefAPI: false,
  task: '',
  role: 'mentor',
  pid: '',
  excluded: [],
  pinned: [],
  temperature: 0.7,
  top_p: 0.95,
  max_tokens: 1200,
  libraryFilter: '',
  hist: null,
};
const $ = (q) => document.querySelector(q),
  $$ = (q) => Array.from(document.querySelectorAll(q));
const svgNS = 'http://www.w3.org/2000/svg';
const glyphs = {
  guide: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18M9 9a3 3 0 1 1 4 2.8c-1 .4-1 1-1 2M12 17v.1',
  split: 'M3 4h18v16H3z M9 4v16',
  moon: 'M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10Z',
  sun: 'M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5',
  keyboard: 'M2 6h20v13H2zM5 10h.2M9 10h.2M13 10h.2M17 10h.2M5 13h.2M9 13h.2M13 13h.2M17 13h.2M8 16h8',
  appearance: 'M12 21a9 9 0 1 1 0-18 9 9 0 0 1 0 18M12 3v18M15 5v14m3-12v10',
  jobs: 'M4 5h16M4 12h8M4 19h6M14 17l2.5 2.5L22 13',
  bookmark: 'M6 4q0-1 1-1h10q1 0 1 1v17l-6-4-6 4Z',
  grid: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  orbit: 'M14 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0M4 20C-2 14 14-2 20 4S10 26 4 20ZM4 4c6-6 22 10 16 16S-2 10 4 4Z',
  upload: 'M12 15V3M7 8l5-5 5 5M3 15v4q0 2 2 2h14q2 0 2-2v-4',
  brand: 'M4 20c4-3 8-8 12-15 2-2 4-2 5-2 0 3-2 7-5 10l-5 1-3 4-4 2z M8 18l7-9 M4 22h15',
  library: 'M3 4h4v16H3z M9 4h4v16H9z M15 5l4-1 3 15-4 1z',
  write: 'M4 5h10 M4 10h6 M4 15h4 M4 20h15 M11 17l1-5 7-7 3 3-7 7z',
  board: 'M3 4h5v15H3z M10 4h5v10h-5z M17 4h4v13h-4z',
  bible: 'M3 5c3-2 7-1 9 1 3-2 6-3 9-1v14c-3-1-6-1-9 1-3-2-6-2-9-1z M12 6v14',
  mentor: 'M4 4h16v12h-9l-5 4v-4H4z M8 8h8 M8 11h5',
  studio: 'M4 6h16 M4 12h16 M4 18h16 M8 3v6 M16 9v6 M10 15v6',
  settings: 'M8 3v4 M16 3v4 M6 7h12v5a6 6 0 0 1-12 0z M12 18v4',
  skills:
    'm12 2 2.5 6.5L21 11l-6.5 2.5L12 20l-2.5-6.5L3 11l6.5-2.5z M19 16l1 2.5 2.5 1L20 20.5 19 23l-1-2.5-2.5-1 2.5-1z',
  history: 'M3 11a9 9 0 1 1 2 7 M3 4v7h7 M12 7v5l4 2',
  export: 'M12 15V3 M8 7l4-4 4 4 M4 14v6h16v-6',
  plus: 'M12 5v14 M5 12h14',
  arrow: 'M4 12h15 M14 7l5 5-5 5',
  next: 'm9 6 6 6-6 6',
  prev: 'm15 6-6 6 6 6',
  search: 'M16.5 16.5l4 4 M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0',
  close: 'M5 5l14 14 M19 5 5 19',
  book: 'M5 4h14v16H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2 M5 16h14 M8 4v12',
  file: 'M5 3h9l5 5v13H5z M14 3v6h5 M8 13h8 M8 16h6',
  safe: 'm12 3 8 3v6c0 4-4 7-8 9-4-2-8-5-8-9V6z M8 12l3 3 5-6',
  menu: 'M3 6h18 M3 12h18 M3 18h18',
  info: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 11v5 M12 8h.1',
  check: 'm4 12 5 5L20 6',
  edit: 'm4 15 11-11 5 5L9 20l-6 1z M12 7l5 5',
  eye: 'M2 12c3-5 7-7 10-7s7 2 10 7c-3 5-7 7-10 7S5 17 2 12z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
  focus: 'M3 9V3h6 M15 3h6v6 M21 15v6h-6 M9 21H3v-6',
  spark: 'm12 2 2.3 7.7L22 12l-7.7 2.3L12 22l-2.3-7.7L2 12l7.7-2.3z',
  cloud: 'M6 17a4 4 0 0 1-1-8 7 7 0 0 1 13-1 4.5 4.5 0 0 1 0 9H6z',
  chip: 'M6 6h12v12H6z M9 3v3 M15 3v3 M9 18v3 M15 18v3 M3 9h3 M3 15h3 M18 9h3 M18 15h3',
  sound: 'M3 9h4l5-5v16l-5-5H3z M16 8c2 2 2 6 0 8 M19 5c4 4 4 10 0 14',
  branch:
    'M6 5v13 M6 15c2-3 10-2 10-8 M8 4a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M18 5a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M8 20a2 2 0 1 1-4 0 2 2 0 0 1 4 0',
  trash: 'M3 6h18 M6 6l1 15h10l1-15 M9 6V3h6v3 M10 10v7 M14 10v7',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 6v6l4 2',
  list: 'M8 6h13 M8 12h13 M8 18h13 M3 6h1 M3 12h1 M3 18h1',
  graph:
    'M6 6l10 4 M8 17l8-5 M5 7l2 9 M7 5a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M20 11a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M10 19a2 2 0 1 1-4 0 2 2 0 0 1 4 0',
  download: 'M12 3v12 M7 10l5 5 5-5 M4 17v4h16v-4',
  up: 'M12 20V4 M6 10l6-6 6 6',
  bottom: 'M12 4v16 M6 14l6 6 6-6',
  camera: 'M3 7h5l2-3h4l2 3h5v13H3z M16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
  chart: 'M3 3v18h18 M6 16l4-5 3 2 6-8',
  play: 'm7 4 13 8-13 8z',
  stop: 'M5 5h14v14H5z',
  compare: 'M3 5h8v14H3z M14 5h7v14h-7z',
  refresh: 'M20 5v6h-6 M20 11A8 8 0 1 0 18 18',
};
function vi(tag, attrs = {}, ...children) {
  const n = document.createElementNS(svgNS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, String(v));
  children
    .flat(Infinity)
    .filter((x) => x != null)
    .forEach((x) => n.append(x instanceof Node ? x : document.createTextNode(String(x))));
  return n;
}
function icon(name) {
  return vi(
    'svg',
    {
      viewBox: '0 0 24 24',
      fill: 'none',
      stroke: 'currentColor',
      'stroke-width': 1.65,
      'stroke-linecap': 'round',
      'stroke-linejoin': 'round',
      class: 'ico',
      'aria-hidden': 'true',
    },
    vi('path', {d: glyphs[name] || glyphs.file})
  );
}
function h(tag, attrs = {}, ...children) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') n.className = v;
    else if (k.startsWith('on') && typeof v === 'function') n.addEventListener(k.slice(2), v);
    else if (['checked', 'disabled', 'selected', 'required', 'open'].includes(k)) n[k] = !!v;
    else if (k === 'value') n.value = String(v);
    else n.setAttribute(k, String(v));
  }
  children
    .flat(Infinity)
    .filter((x) => x !== null && x !== false && x !== undefined)
    .forEach((x) => n.append(x instanceof Node ? x : document.createTextNode(String(x))));
  return n;
}
const div = (cls, ...c) => h('div', {class: cls}, ...c),
  span = (cls, ...c) => h('span', {class: cls}, ...c);
function ui(fn) {
  return async (e) => {
    try {
      await fn(e);
    } catch (err) {
      note(err.message || String(err), true);
    }
  };
}
function btn(label, fn, opts = {}) {
  return h(
    'button',
    {
      type: 'button',
      class: (opts.iconOnly ? 'icon-btn ' : 'btn ') + (opts.class || ''),
      title: opts.title || (opts.iconOnly ? label : null),
      'aria-label': opts.iconOnly ? label : null,
      disabled: opts.disabled,
      onclick: ui(fn),
    },
    opts.icon && icon(opts.icon),
    !opts.iconOnly && label
  );
}
let fieldSeq = 0;
function field(label, n, hint) {
  if (!n.hasAttribute('aria-label')) n.setAttribute('aria-label', label);
  let help = null;
  if (hint) {
    const id = 'field-help-' + ++fieldSeq;
    n.setAttribute('aria-describedby', id);
    help = h('small', {id}, hint);
  }
  return h('label', {class: 'field'}, span('', label), n, help);
}
const inp = (value = '', attrs = {}) => h('input', {class: 'input', type: 'text', value, ...attrs}),
  area = (value = '', attrs = {}) => h('textarea', {class: 'area', value, ...attrs});
function select(opts, value, change, attrs = {}) {
  const n = h(
    'select',
    {class: 'select', ...attrs},
    opts.map((x) =>
      h(
        'option',
        {
          value: Array.isArray(x) ? x[0] : x,
          selected: String(Array.isArray(x) ? x[0] : x) === String(value),
        },
        Array.isArray(x) ? x[1] : x
      )
    )
  );
  if (change)
    n.addEventListener(
      'change',
      ui(() => change(n.value))
    );
  return n;
}
function tick(label, state, onChange) {
  const n = h('input', {type: 'checkbox', checked: state});
  if (onChange)
    n.addEventListener(
      'change',
      ui(() => onChange(n.checked))
    );
  return {n, el: h('label', {class: 'check'}, n, span('', label))};
}
const badge = (v, label) => span('chip s-' + String(v).replace(/[^a-z_-]/g, ''), label || stat(v));
const notice = (text, kind = 'info') =>
  div('notice ' + kind, icon(kind === 'good' ? 'safe' : 'info'), span('', text));
const eye = (label) => div('eyebrow', span('line'), label);
const head = (k, title, sub, act) =>
  div('page-head', div('', eye(k), h('h1', {}, title), sub && h('p', {}, sub)), act);
const ph = (title, desc, act) =>
  div('panel-head', div('', h('h2', {}, title), desc && h('p', {class: 'small'}, desc)), act);
const guidance = (title, body, act) =>
  div('empty-box', div('', h('h3', {}, title), h('p', {}, body)), act);
const details = (title, ...x) => h('details', {class: 'details'}, h('summary', {}, title), ...x);
const fmt = (v) => (Number(v) || 0).toLocaleString(S.lang);
const wc = (s) => (String(s || '').match(/[\p{L}\p{N}]+(?:[-’'][\p{L}\p{N}]+)*/gu) || []).length;
function wordCount(v) {
  const c = new Intl.PluralRules(S.lang).select(v);
  return (
    fmt(v) +
    ' ' +
    (S.lang === 'en'
      ? c === 'one'
        ? 'word'
        : 'words'
      : {one: 'слово', few: 'слова', many: 'слов'}[c] || 'слова')
  );
}
function compact(x, n = 130) {
  const v = String(x || '')
    .replace(/\s+/g, ' ')
    .trim();
  return v.length > n ? v.slice(0, n - 1) + '…' : v;
}
function locDate(s) {
  const d = new Date(s);
  return s && !isNaN(d.getTime())
    ? d.toLocaleDateString(S.lang, {day: 'numeric', month: 'short', year: 'numeric'})
    : '';
}
const labelPart = (k, v) => (/^\d+$/.test(String(v || '')) ? t(k) + ' ' + v : String(v || t(k)));
const sceneRef = (s) =>
  [labelPart('volume', s.volume), labelPart('chapter', s.chapter), s.title].join(' · ');
const scenes = () => S.p?.scenes || [],
  scene = () => scenes().find((x) => x.id === S.sid) || scenes()[0] || null;
const sOptions = (empty = '') => [
  ...(empty ? [['', empty]] : []),
  ...scenes().map((s) => [s.id, sceneRef(s)]),
];
function roleOpts() {
  const m = new Map();
  [...S.roles, ...(S.p?.custom_roles || [])].forEach((r) => m.set(r.id || r, roleName(r.id || r)));
  return [...m];
}
const token = () => document.querySelector('meta[name=studio-session]').content;
async function api(action, payload = {}) {
  let r;
  try {
    r = await fetch('/api/' + action, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Accept-Language': S.lang,
        'X-Studio-Session': token(),
      },
      body: JSON.stringify(payload),
      cache: 'no-store',
    });
  } catch {
    throw Error(
      T(
        'Нет связи с локальной студией. Не закрывайте окно с несохранённым текстом.',
        'Cannot reach the local studio. Keep this window open if you have unsaved text.'
      )
    );
  }
  let x;
  try {
    x = await r.json();
  } catch {
    throw Error(
      T(
        'Не удалось прочитать ответ локальной студии.',
        'The local studio returned an unreadable response.'
      )
    );
  }
  if (!r.ok || x.error) {
    const err = Error(
      typeof x.error === 'string' ? x.error : T('Операция не выполнена.', 'Operation failed.')
    );
    err.code = x.code || r.status;
    throw err;
  }
  return x;
}
let toastTimer;
function note(msg, bad = false) {
  const n = $('#notices');
  n.replaceChildren(div('toast' + (bad ? ' error' : ''), msg));
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => n.replaceChildren(), bad ? 8000 : 3300);
}
function dlg(title, body, options = {}) {
  const old = document.activeElement,
    snapshot = focusSnapshot(old),
    root = h('dialog', {
      class: 'dialog ' + (options.lg ? 'lg' : '') + (options.class ? ' ' + options.class : ''),
    });
  const err = div('form-error');
  err.setAttribute('role', 'alert');
  const footer = div('dialog-foot');
  const close = (e) => {
    if (!e || !loading) root.close();
  };
  let loading = false;
  const submit = async () => {
    if (ok.disabled || loading || !form.reportValidity()) return;
    err.textContent = '';
    loading = true;
    ok.disabled = true;
    root.setAttribute('aria-busy', 'true');
    const original = ok.textContent;
    ok.textContent = t('working');
    try {
      const result = await options.save?.();
      if (result !== false && root.open) close();
    } catch (e) {
      err.textContent = e.message || String(e);
      err.scrollIntoView({block: 'nearest'});
    } finally {
      loading = false;
      root.removeAttribute('aria-busy');
      ok.disabled = false;
      ok.textContent = original;
      options.onidle?.();
    }
  };
  const ok = options.save ? btn(options.ok || t('save'), submit, {class: 'primary'}) : null;
  const form = h(
    'form',
    {
      onsubmit: (e) => {
        e.preventDefault();
        if (ok) submit();
      },
    },
    div(
      'dialog-head',
      div(
        '',
        eye(options.kicker || 'AI Literary Studio'),
        h('h2', {}, title),
        options.sub && h('p', {class:'dialog-sub-wide'}, options.sub)
      ),
      btn(t('close'), close, {icon: 'close', iconOnly: true})
    ),
    div('dialog-body', options.sub && h('p',{class:'dialog-sub-short small'},options.sub), body, err),
    footer
  );
  footer.append(
    ...(options.extras || []),
    btn(options.cancelTitle || (options.save ? t('cancel') : t('close')), close),
    ...(ok ? [ok] : [])
  );
  root.append(form);
  root.setAttribute('aria-label', title);
  root.addEventListener('cancel', (e) => {
    if (loading) e.preventDefault();
  });
  root.addEventListener(
    'close',
    () => {
      root.remove();
      const parent = $$('dialog[open]').at(-1),
        active = document.activeElement;
      if (parent && parent.contains(old) && (!active || active === document.body))
        old.focus({preventScroll: true});
      else if (!parent && (!active || active === document.body || !active.isConnected || active === old))
        restoreFocus(snapshot, {fallback: true});
      options.onclose?.();
    },
    {once: true}
  );
  whenDialogOpened();
  $('#dialogs').append(root);
  root.showModal();
  const f = body.querySelector?.('[autofocus]');
  if (f) f.focus();
  return {root, close, err, ok};
}
const confirmIt = (title, message, okText, fn) => dlg(title, notice(message), {ok: okText, save: fn});
function blobSave(content, name) {
  const url = URL.createObjectURL(content),
    a = h('a', {href: url, download: name});
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 40000);
}
function safePref(k, val) {
  try {
    if (val === undefined) return localStorage.getItem('als.' + k);
    localStorage.setItem('als.' + k, val);
  } catch {}
  return null;
}
async function setPref(key, v) {
  const changedView =
    key === 'mode' &&
    ((v === 'mentor' && ['studio', 'history'].includes(S.view)) ||
      (v === 'studio' && S.view === 'mentor'));
  if (changedView) {
    await requestView({
      label: T('Смена режима…', 'Switching workspace…'),
      commit: () => {
        S[key] = v;
        S.view = S.p ? (v === 'studio' ? 'studio' : 'mentor') : 'library';
        draw({restore: false});
        $('#workspace')?.focus({preventScroll: true});
      },
    });
    if (S[key] !== v) return;
  } else {
    S[key] = v;
    if (key === 'lang') {
      viewClock.overlay++;
      clearTimeout(toastTimer);
      $('#notices')?.replaceChildren();
    }
    draw();
  }
  safePref(key, v);
  const field = key === 'lang' ? 'language' : 'mode',
    next = (S.preferenceWrite || Promise.resolve())
      .catch(() => {})
      .then(async () => {
        if (S.prefAPI) await api('save_preferences', {[field]: v});
      });
  S.preferenceWrite = next;
  await next;
}
function useBootstrap(b) {
  S.projects = b.projects || [];
  S.providers = b.providers || [];
  S.roles = b.roles || [];
  S.presets = b.provider_presets || [];
  S.globalSkills = b.skills || [];
  if (!S.p) installSkillCatalog({skills:S.globalSkills, warnings:b.skill_warnings,
    presets:b.skill_presets});
  S.secureVault = b.secure_key_storage === true;
  try {
    S.appearance = normalAppearance(
      b.preferences?.appearance || JSON.parse(safePref('appearance') || '{}')
    );
  } catch {
    S.appearance = normalAppearance();
  }
  if (b.preferences) {
    S.prefAPI = true;
    S.bookmarks = b.preferences.bookmarks || {};
    if (['ru', 'en'].includes(b.preferences.language)) S.lang = b.preferences.language;
    if (['mentor', 'studio'].includes(b.preferences.mode)) S.mode = b.preferences.mode;
    if (b.preferences.resume?.project_id && b.preferences.resume?.scene_id)
      S.resume = b.preferences.resume;
  }
}
async function openBook(id, options = {}) {
  return requestView({
    label: T('Открываю книгу…', 'Opening book…'),
    load: () => api('open_project', {id}),
    commit: (x) => {
      enterBook(x.project);
      syncJobLedger(x.project.id).catch(() => {});
      if (options.bookmark && S.bookmarks?.[id]) {
        const mark = S.bookmarks[id];
        if (scenes().some(s=>s.id===mark.scene_id)) {
          landManuscript(mark.scene_id,false,true,'scene');
          revealBookmark(mark);
          return;
        }
        note(T('Сцена с закладкой больше не доступна.','The bookmarked scene is no longer available.'));
      }
      if (options.resume) {
        landManuscript(S.sid, true, false);
        return;
      }
      rememberWhere();
      draw({restore: false});
      window.scrollTo(0, 0);
      $('#workspace')?.focus({preventScroll: true});
    },
  });
}
function enterBook(p) {
  resetNavigation();
  Object.assign(S, {
    p,
    sid: resumeSceneFor(p)?.id || p.scenes?.[0]?.id,
    draft: null,
    view: 'book',
    focus: false,
    menu: false,
    read: false,
    readFinal: false,
    readScope: 'scene',
    task: '',
    role: 'mentor',
    pid: '',
    pinned: [],
    excluded: [],
    hist: null,
    drawer: 'canon',
    studioTab: 'compose',
    aiMode: '',
    includeNextPlan: false,
    arenaIds: [],
    useSampling: false,
    temperature: p.settings?.temperature ?? 0.7,
    top_p: p.settings?.top_p ?? 0.95,
    max_tokens: p.settings?.max_tokens ?? 1200,
    skills: p.skills || S.globalSkills,
  });
  upList(p);
}
function upList(p) {
  if (!p) return;
  S.projects = [
    {
      id: p.id, title: p.title, idea: p.idea, author: p.author, genre:p.genre, language: p.language,
      cover: p.cover, scene_count: p.scenes?.length, updated_at: p.updated_at,
    },
    ...S.projects.filter((a) => a.id !== p.id),
  ];
}
function replaceProject(p) {
  if (
    p &&
    S.p?.id === p.id &&
    (p.revision == null || S.p.revision == null || p.revision >= S.p.revision)
  ) {
    S.p = p;
    upList(p);
  }
}
async function saveMeta(part, rev) {
  await flush();
  const x = await api('save_project', {project: {id: S.p.id, revision: rev ?? S.p.revision, ...part}});
  replaceProject(x.project);
  return x;
}
function stopSpeech() {
  window.speechSynthesis?.cancel();
}
async function go(view, opts = {}) {
  if (view === 'write' && S.p) return openManuscript(null, false);
  const pid = S.p?.id;
  const loader =
    view === 'skills'
      ? () => api('list_skills', pid ? {project_id: pid} : {})
      : view === 'history' && pid
        ? () => api('list_snapshots', {project_id: pid})
        : view === 'jobs' && pid
          ? () => api('list_jobs', {project_id: pid})
          : null;
  return requestView({
    label: T('Открываю раздел…', 'Opening workspace…'),
    load: loader,
    commit: (data) => {
      if (view === 'skills') installSkillCatalog(data);
      if (view === 'history') S.hist = data?.snapshots || data?.history || [];
      if (view === 'jobs') acceptJobList(pid, data?.jobs || []);
      stopSpeech();
      opts.commit?.();
      S.menu = false;
      S.focus = false;
      S.view = view;
      draw({restore: false});
      window.scrollTo(0, 0);
      $('#workspace')?.focus({preventScroll: true});
    },
  });
}
function draftFor(s) {
  if (!S.draft || S.draft.sid !== s.id || S.draft.pid !== S.p.id)
    S.draft = {
      pid: S.p.id,
      sid: s.id,
      rev: s.revision,
      hash: s.hash,
      id: window.crypto.randomUUID(),
      title: s.title,
      text: s.text || '',
      status: s.status,
      seq: 0,
      saved: 0,
      error: null,
    };
  return S.draft;
}
function touch(k, v) {
  const d = S.draft;
  if (!d) return;
  d[k] = v;
  d.seq++;
  d.error = null;
  clearTimeout(S.timer);
  saveBadge();
  clearTimeout(S.countTimer);
  S.countTimer = setTimeout(() => {
    const w = $('#live-words');
    if (w && d === S.draft) {
      const count = wc(d.text);
      w.textContent = wordCount(count);
      const time = $('#live-time');
      if (time) time.textContent = readingTime(count);
    }
  }, 180);
  clearTimeout(S.stashTimer);
  S.stashTimer = setTimeout(() => stashWorkingCopy(d).catch(() => {}), 300);
  S.timer = setTimeout(
    () =>
      flush().catch((e) => {
        d.error = e;
        saveBadge();
      }),
    750
  );
}
function saveBadge() {
  const b = $('#save-badge');
  if (!b) return;
  const d = S.draft,
    c = d?.error
      ? ['info', T('Не сохранено · подробности', 'Not saved · details')]
      : d?.drain
        ? ['clock', T('Сохранение…', 'Saving…')]
        : d && d.seq !== d.saved
          ? ['edit', T('Есть изменения', 'Unsaved changes')]
          : ['check', T('На диске', 'Saved locally')];
  if (b.textContent !== c[1]) b.replaceChildren(icon(c[0]), c[1]);
  b.title = d?.error?.message || T('Сохранить сейчас (Ctrl+S)', 'Save now (Ctrl+S)');
  b.className = 'btn slim save-indicator ' + (d?.error ? 'danger-text' : 'save-' + c[0]);
}
function draftPayload(d) {
  return {
    project_id: d.pid,
    scene_id: d.sid,
    draft_id: d.id,
    seq: d.seq,
    title: d.title,
    text: d.text,
    status: d.status,
    expected_revision: d.rev,
    base_hash: d.hash,
  };
}
function stashWorkingCopy(d, body = null) {
  if (!d) return Promise.resolve(false);
  const buffer = body || draftPayload(d),
    seq = buffer.seq;
  if (seq <= d.saved) return Promise.resolve(false);
  const work = (d.stashing || Promise.resolve())
    .catch(() => {})
    .then(async () => {
      if (d.saved >= seq || d.stashed >= seq) return true;
      await api('stash_draft', buffer);
      d.stashed = seq;
      return true;
    });
  d.stashing = work;
  return work;
}
function flush() {
  clearTimeout(S.timer);
  clearTimeout(S.stashTimer);
  const d = S.draft;
  if (!d || d.seq === d.saved) return Promise.resolve();
  if (d.drain) return d.drain;
  const work = Promise.resolve()
    .then(async () => {
      while (d.seq !== d.saved) {
        const original = draftPayload(d),
          seq = original.seq,
          auto = !!d.autoSummary,
          approve = !!d.approveRevision;
        try {
          await stashWorkingCopy(d, original);
        } catch {}
        if (!original.title.trim()) {
          if (d.seq !== seq) continue;
          throw Error(
            T('Дайте сцене название, чтобы сохранить её.', 'Give the scene a title before saving.')
          );
        }
        const r = await api('save_scene', {
          ...original,
          draft_seq: seq,
          auto_summary: auto,
          approve_revision: approve,
        });
        const sc = r.scene || r.project.scenes.find((x) => x.id === d.sid);
        if (!sc)
          throw Error(T('Сцена изменилась вне редактора.', 'The scene changed outside this editor.'));
        d.rev = sc.revision;
        d.hash = sc.hash;
        d.saved = seq;
        d.error = null;
        if (d.status === original.status) d.status = sc.status;
        if (approve) d.approveRevision = false;
        if (auto) d.autoSummary = false;
        replaceProject(r.project);
        if (d === S.draft) {
          const pick = $('#editor-scene-status');
          if (pick) pick.value = d.status;
          if (original.status === 'final' && sc.status === 'review')
            note(
              T(
                'Чистовик изменён; сцена возвращена на проверку.',
                'Final prose changed; the scene returned to Review.'
              )
            );
          if (r.proposal)
            note(
              T('Краткая сводка ожидает проверки.', 'A local summary is waiting in the review tray.')
            );
        }
      }
    })
    .catch((e) => {
      d.error = e;
      throw e;
    });
  let done;
  done = work.finally(() => {
    if (d.drain === done) d.drain = null;
    if (S.savePromise === done) S.savePromise = null;
    saveBadge();
  });
  d.drain = done;
  S.savePromise = done;
  saveBadge();
  return done;
}
async function chooseScene(id) {
  if (!id || !scenes().some((s) => s.id === id)) return;
  stopSpeech();
  await openManuscript(id, true);
}
function saveInfo() {
  const d = S.draft;
  if (!d?.error) return flush();
  let dbox;
  const keep = async () => {
    await stashWorkingCopy(d);
    const r = await api('open_project', {id: d.pid});
    replaceProject(r.project);
    S.draft = null;
    dbox.close();
    await go('book');
    note(
      T('Рабочая копия доступна в разделе восстановления.', 'Working copy is available in Recovery.')
    );
  };
  const onerr = T(
    'Оставьте это окно открытым, пока не сохраните отдельную копию. При конфликте запись поверх свежей сцены не выполняется.',
    'Keep this window open until you have a separate copy. Conflicts never overwrite the newer scene.'
  );
  dbox = dlg(
    T('Рабочий текст ещё не сохранён', 'Working text is not saved'),
    div(
      'stack',
      notice(d.error.message),
      h('p', {class: 'note'}, onerr),
      div(
        'actions',
        btn(
          T('Скачать рабочий текст', 'Download working text'),
          () =>
            blobSave(new Blob([d.text], {type: 'text/plain;charset=utf-8'}), 'scene-working-copy.txt'),
          {icon: 'download'}
        ),
        btn(T('Оставить как рабочую копию', 'Keep as a recovery copy'), keep, {icon: 'history'})
      )
    ),
    {
      ok: T('Попробовать сохранить', 'Retry save'),
      save: async () => {
        d.error = null;
        await flush();
        draw();
      },
    }
  );
  return dbox;
}
function navButton(k, act, name) {
  return h(
    'button',
    {
      type: 'button',
      class: 'navbutton ' + (S.view === k ? 'active' : ''),
      'aria-current': S.view === k ? 'page' : null,
      'data-focus-key': 'nav-' + k,
      title: name || t(k),
      'aria-label': name || t(k),
      onclick: ui(act || (() => go(k))),
    },
    icon(k),
    span('', name || t(k))
  );
}
const group = (title, ...els) => div('nav-group', div('navlabel', title), ...els);
function modeBox() {
  return div(
    'mode-box',
    div('mode-caption', icon('studio'), T('Режим мастерской', 'Workspace mode')),
    div(
      'seg',
      ['mentor', 'studio'].map((m) =>
        h(
          'button',
          {
            type: 'button',
            class: S.mode === m ? 'on' : '',
            'aria-pressed': String(S.mode === m),
            onclick: ui(() => setPref('mode', m)),
          },
          m === 'mentor' ? T('Наставник', 'Mentor') : T('Студия', 'Studio')
        )
      )
    )
  );
}
function setWorkspaceMenu(open, focus = true) {
  const compact = window.matchMedia('(max-width:720px)').matches;
  S.menu = !!open && compact && !S.focus;
  const frame = $('.shell'), toggle = $('.mobile-nav');
  frame?.classList.toggle('menu-open',S.menu);
  const main = $('#workspace'), bar = $('.topbar');
  syncRail();
  if(main) main.inert = S.menu;
  if(bar) bar.inert = S.menu;
  toggle?.setAttribute('aria-expanded',String(S.menu));
  if (focus)
    (S.menu ? $('.sidebar .navbutton') : compact ? toggle : main)?.focus({preventScroll:true});
}
function shell() {
  const name = t(S.view);
  const nav = h(
    'aside',
    {class: 'sidebar', id: 'studio-nav', 'aria-label': T('Навигация', 'Navigation')},
    h(
      'button',
      {class: 'brand', onclick: ui(() => go('library'))},
      h('img', {src: '/quill.svg', class: 'brandmark', alt: ''}),
      span(
        'brand-name',
        'Literary Studio',
        h('small', {}, T('Мастерская с ИИ · 1.4', 'AI workspace · 1.4'))
      )
    ),
    group(T('Мастерская', 'Workspace'), navButton('library'),
      !S.p && navButton('guide', guideDlg, T('Руководство', 'Guide')) ),
    S.p &&
      group(
        T('Текущая книга', 'Current book'),
        navButton('book'),
        navButton('write'),
        navButton('board'),
        navButton('bible'),
        navButton(S.mode === 'mentor' ? 'mentor' : 'studio'),
        navButton('jobs', null, T('Запросы ИИ', 'AI jobs'))
      ),
    group(
      T('Инструменты', 'Tools'),
      navButton('skills'),
      S.mode === 'studio' && S.p && navButton('history'),
      navButton('settings'),
      navButton('appearance', appearanceDlg, T('Вид мастерской', 'Appearance')),
      navButton('keyboard', keyboardDlg, T('Клавиатура', 'Keyboard')),
      S.p && navButton('export', exportDlg)
    ),
    div(
      'side-foot',
      modeBox(),
      authorSignature()
    )
  );
  return div(
    'shell' + (S.focus ? ' focus-view' : '') + (S.menu ? ' menu-open' : ''),
    nav,
    h('button', {
      class: 'scrim',
      'aria-label': t('close'),
      tabindex: '-1',
      onclick: () => setWorkspaceMenu(false),
    }),
    div(
      'topbar',
      div(
        'crumb',
        btn(
          T('Меню', 'Menu'),
          () => setWorkspaceMenu(!S.menu),
          {icon: 'menu', iconOnly: true, class: 'mobile-nav'}
        ),
        btn(T('Свернуть или развернуть меню', 'Toggle sidebar'), toggleRail,
          {icon: 'split', iconOnly: true, class: 'rail-switch'}),
        projectCrumb(),
        span('home-crumb', icon('next')),
        h('strong', {class: 'ellipsis'}, name)
      ),
      div(
        'top-tools',
        h('span', {id: 'navigation-pulse', class: 'nav-pulse', role: 'status', hidden: true}),
        commandLauncher(),
        openJobsBadge(),
        S.p &&
          btn(T('Поиск по тексту', 'Search text'), searchDlg, {
            icon: 'search',
            iconOnly: true,
            class: 'top-search',
            title: 'Alt + Shift + K',
          }),
        h('button', {class:'pill safe', type:'button', onclick:ui(shellTools),
          title:T('Локальные данные и диагностика','Local data and diagnostics')},
          span('dot'), span('storage-label', T('На этом ПК', 'Local storage'))),
        btn(appearance().theme === 'ink' ? T('Светлая тема','Light theme') : T('Тёмная тема','Dark theme'),
          () => setAppearance({theme:appearance().theme === 'ink' ? 'paper' : 'ink'}),
          {icon: appearance().theme === 'ink' ? 'sun' : 'moon', iconOnly:true, class:'theme-toggle'}),
        div(
          'locale',
          ...['ru', 'en'].map((l) =>
            h(
              'button',
              {
                type: 'button',
                class: S.lang === l ? 'on' : '',
                id:'language-'+l,
                lang: l,
                'aria-label': l === 'en' ? 'English' : 'Русский',
                'aria-pressed': String(S.lang === l),
                onclick: ui(() => setPref('lang', l)),
              },
              l.toUpperCase()
            )
          )
        )
      )
    ),
    h('main', {class: 'page', id: 'workspace', tabindex: '-1'})
  );
}
function draw(options = {}) {
  const focused = options.restore === false ? null : focusSnapshot(),
    editing = options.restore === false ? null : editorSnapshot();
  applyAppearance();
  document.documentElement.lang = S.lang;
  $('#skip').textContent = T('К содержанию', 'Skip to content');
  document.title = (S.p && S.view !== 'library' ? S.p.title + ' · ' : '') + 'AI Literary Studio';
  const root = shell(),
    m = root.querySelector('main'),
    v =
      {
        library: libraryPage,
        book: bookPage,
        write: writePage,
        board: boardPage,
        bible: biblePage,
        mentor: studioPage,
        studio: studioPage,
        skills: skillsPage,
        history: historyPage,
        jobs: jobsPage,
        settings: settingsPage,
      }[S.view] || libraryPage;
  const currentSurface = [S.view, S.p?.id, S.view === 'write' && S.sid, S.view === 'write' && S.read].join('/');
  const app = $('#app');
  if (app.dataset.surface !== currentSurface) m.classList.add('enter-page');
  app.dataset.surface = currentSurface;
  root.classList.toggle('rail-small', !!appearance().compact_nav);
  m.append(v());
  const narrow = window.matchMedia('(max-width:720px)').matches,
    open = narrow && S.menu;
  const toggle = root.querySelector('.mobile-nav');
  if (toggle) {
    toggle.setAttribute('aria-controls', 'studio-nav');
    toggle.setAttribute('aria-expanded', String(open));
  }
  if (open) {
    root.querySelector('main').inert = true;
    root.querySelector('.topbar').inert = true;
  }
  const previousRail = $('.sidebar')?.scrollTop || 0;
  app.replaceChildren(root);
  $('.sidebar').scrollTop = previousRail;
  syncRail();
  updateReaderProgress();
  editorJobStatus();
  trimCoverTargets();
  refreshJobPolling();
  paintNavigation();
  saveBadge();
  restoreEditor(editing);
  restoreFocus(focused);
}
function guideDlg() {
  const steps = [
    [
      T('Наметьте замысел', 'Find the premise'),
      T(
        'Кто чего хочет и какое решение не может отложить? Двух фраз достаточно.',
        'Who wants what, and what decision can no longer wait? Two sentences are enough.'
      ),
    ],
    [
      T('Разбейте книгу на сцены', 'Map the scenes'),
      T(
        'Дайте первой сцене цель и препятствие. Том и главу можно указать отдельно.',
        'Give the opening scene a goal and an obstacle. Volumes and chapters are independent.'
      ),
    ],
    [
      T('Напишите и сравните', 'Write and compare'),
      T(
        'Наставник готовит предложения, которые не меняют текст без вашего согласия.',
        'A mentor’s proposal never changes your text without approval.'
      ),
    ],
    [
      T('Прочитайте как книгу', 'Read it as a book'),
      T(
        'Откройте вид чтения, утвердите сцены и экспортируйте весь текст или отдельный том.',
        'Switch to reading view, approve your scenes, then export a volume or the full book.'
      ),
    ],
  ];
  return dlg(
    T('От идеи к книге', 'From idea to book'),
    div(
      'stack',
      steps.map(([a, b], i) =>
        div(
          'row plan-step',
          span('knum', i + 1),
          div('', h('strong', {}, a), h('p', {class: 'small'}, b))
        )
      )
    )
  );
}
function privacyDlg() {
  return dlg(
    T('Границы приватности', 'Privacy boundaries'),
    div(
      'stack',
      notice(
        T(
          'Рукописи, навыки и история версий хранятся на вашем компьютере. Студии не нужны аккаунт и подписка.',
          'Manuscripts, skills and version history live on your computer. No studio account or subscription is required.'
        ),
        'good'
      ),
      h(
        'p',
        {class: 'no-margin'},
        T(
          'Репетиция использует сценарий без нейросети. Локальная модель работает через запущенный вами сервер на этом компьютере. Облачный API получает только тот контекст, который вы просмотрели и явно отправили.',
          'Rehearsal uses a script, not a neural model. A local model runs through a server you start on this computer. A cloud API receives the context that you explicitly review and send.'
        )
      ),
      h(
        'p',
        {class: 'note'},
        T(
          'Ключ обрабатывает локальный процесс. На Windows используется защита учётной записи пользователя.',
          'Keys are handled by the local process. Windows uses protection tied to your user account.'
        )
      )
    )
  );
}
async function metaBookDlg() {
  await flush();
  const p = S.p,
    title = inp(p.title, {required: true, maxlength: 400, autofocus: true}),
    author = inp(p.author || '', {maxlength: 400}),
    idea = area(p.idea || '', {rows: 4, maxlength: 50000}),
    genre = inp(p.genre || '', {maxlength: 400}),
    lang = select(
      [
        ['ru', 'Русский'],
        ['en', 'English'],
      ],
      p.language
    );
  return dlg(
    T('Паспорт книги', 'Book details'),
    div(
      'stack',
      field(t('title'), title),
      div('field-row', field(T('Автор', 'Author'), author), field(T('Жанр', 'Genre'), genre)),
      field(t('idea'), idea),
      field(T('Язык рукописи', 'Manuscript language'), lang)
    ),
    {
      save: async () => {
        await saveMeta(
          {
            title: title.value.trim(),
            author: author.value,
            genre: genre.value,
            idea: idea.value,
            language: lang.value,
          },
          p.revision
        );
        draw();
      },
    }
  );
}
async function exportDlg() {
  if (!S.p) return;
  await flush();
  return exportReviewDlg();
}
async function boot() {
  S.lang = ['ru', 'en'].includes(safePref('lang')) ? safePref('lang') : 'ru';
  S.mode = safePref('mode') === 'studio' ? 'studio' : 'mentor';
  try {
    useBootstrap(await api('bootstrap'));
    draw();
  } catch (e) {
    $('#app').replaceChildren(
      div(
        'boot',
        span('brand-letter', 'ℓ'),
        h('h1', {}, 'AI Literary Studio'),
        h('p', {}, e.message),
        btn(T('Попробовать снова', 'Try again'), boot, {icon: 'refresh', class: 'primary'})
      )
    );
  }
}
document.addEventListener('DOMContentLoaded', boot);
document.addEventListener('keydown', (e) => {
  if (e.isComposing) return;
  if (!document.querySelector('dialog[open]') && !S.menu && (((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey) || (e.altKey && e.shiftKey)) &&
      e.code === 'KeyJ' && $('#manuscript-text')) {
    e.preventDefault();
    ui(writingHelp)();
    return;
  }
  if (
    e.key === 'Tab' &&
    S.menu &&
    window.matchMedia('(max-width:720px)').matches &&
    !document.querySelector('dialog[open]')
  ) {
    const controls = $$('.sidebar button:not(:disabled), .sidebar a[href]').filter(
      (x) => x.getClientRects().length
    );
    if (controls.length) {
      const i = controls.indexOf(document.activeElement);
      if (i < 0 || (e.shiftKey && i === 0) || (!e.shiftKey && i === controls.length - 1)) {
        e.preventDefault();
        controls[e.shiftKey ? controls.length - 1 : 0].focus();
        return;
      }
    }
  }

  if (
    !document.querySelector('dialog[open]') &&
    (((e.ctrlKey || e.metaKey) && !e.altKey && e.code === 'KeyK') ||
      (e.altKey && e.shiftKey && e.code === 'KeyP'))
  ) {
    e.preventDefault();
    ui(commandPalette)();
    return;
  }

  if (
    !document.querySelector('dialog[open]') &&
    e.altKey &&
    e.shiftKey &&
    e.code === 'KeyF' &&
    S.view === 'write'
  ) {
    e.preventDefault();
    toggleFocusMode();
    return;
  }
  if (!document.querySelector('dialog[open]') && e.altKey && e.shiftKey && e.code === 'KeyK' && S.p) {
    e.preventDefault();
    ui(searchDlg)();
    return;
  }
  if (
    (e.ctrlKey || e.metaKey) &&
    (e.code === 'KeyS' || e.key.toLowerCase() === 's') &&
    !e.shiftKey && !e.altKey &&
    !document.querySelector('dialog[open]')
  ) {
    e.preventDefault();
    ui(saveInfo)();
  }
  if (e.key === 'Escape' && !document.querySelector('dialog[open]') && (S.focus || S.menu)) {
    if (S.focus) {
      toggleFocusMode(false);
      return;
    }
    setWorkspaceMenu(false);
  }
});
window.addEventListener('beforeunload', (e) => {
  if (S.draft && S.draft.seq !== S.draft.saved) {
    e.preventDefault();
    e.returnValue = '';
  }
});
window.addEventListener('pagehide', stopSpeech);

document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'hidden') stashWorkingCopy(S.draft).catch(() => {});
});

window.matchMedia('(max-width:720px)').addEventListener('change', (event) => {
  if (S.menu) setWorkspaceMenu(false, false);
  if(event.matches && $('.sidebar')?.contains(document.activeElement))
    $('.mobile-nav')?.focus({preventScroll:true});
  syncRail();
});
