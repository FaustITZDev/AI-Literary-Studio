'use strict';
const outlineStates = new Map(),
  bookFactsCache = new WeakMap();
const norm = (v) => String(v || '').trim();
function bookFacts(p = S.p) {
  if (bookFactsCache.has(p)) return bookFactsCache.get(p);
  const vols = new Map(),
    chapterCount = new Set(),
    book = p.scenes || [],
    counts = {scenes: book.length, words: 0, final: 0, drafts: 0, empty: 0, planned: 0, review: 0};
  for (const s of book) {
    const v = String(s.volume || '1'),
      c = String(s.chapter || '1');
    if (!vols.has(v)) vols.set(v, new Map());
    const group = vols.get(v);
    if (!group.has(c)) group.set(c, []);
    group.get(c).push(s);
    const w = wc(s.text);
    counts.words += w;
    if (w && s.status === 'final') counts.final++;
    if (w && s.status !== 'final') counts.drafts++;
    if (!w) counts.empty++;
    if (norm(s.beats) || s.status === 'outline') counts.planned++;
    if (s.status === 'review') counts.review++;
    chapterCount.add(JSON.stringify([v, c]));
  }
  counts.volumes = vols.size;
  counts.chapters = chapterCount.size;
  const pending = (p.proposals || [])
    .filter((q) => q.status === 'pending')
    .slice()
    .reverse();
  const result = {vols, counts, pending};
  bookFactsCache.set(p, result);
  return result;
}
function rememberWhere(project = S.p?.id, sceneId = S.sid) {
  if (!project || !sceneId) return;
  S.resume = {project_id: project, scene_id: sceneId};
  (S.resumeScenes ||= new Map()).set(project, sceneId);
  const marker = S.resume;
  S.resumeWrite = (S.resumeWrite || Promise.resolve())
    .catch(() => {})
    .then(async () => {
      if (S.resume === marker && S.prefAPI) await api('save_preferences', {resume: marker});
    })
    .catch(() => {});
}
function resumeSceneFor(p) {
  const id = S.resumeScenes?.get(p.id) || (S.resume?.project_id === p.id ? S.resume.scene_id : null);
  return (p.scenes || []).find((s) => s.id === id) || null;
}
function landManuscript(id = null, focus = false, asRead = false, scope = null) {
  const p = S.p;
  if (!p) return;
  const target = scenes().find((x) => x.id === id) || resumeSceneFor(p) || scene();
  if (!target) {
    S.view = 'book';
    draw({restore: false});
    return;
  }
  if (S.sid !== target.id) {
    S.draft = null;
    S.excluded = [];
    S.pinned = [];
  }
  Object.assign(S, {sid: target.id, view: 'write', read: asRead, menu: false, readerLimit: 6});
  if (scope) S.readScope = scope;
  rememberWhere(p.id, target.id);
  draw({restore: false});
  window.scrollTo(0, 0);
  if (focus) $('#manuscript-text')?.focus();
  else $('#workspace')?.focus({preventScroll: true});
}
async function openManuscript(id = null, focus = false, asRead = false, scope = null) {
  const pid = S.p?.id;
  return requestView({
    label: T('Открываю рукопись…', 'Opening manuscript…'),
    commit: () => {
      if (S.p?.id === pid) {
        stopSpeech();
        landManuscript(id, focus, asRead, scope);
      }
    },
  });
}
async function openReader(scope = 'book') {
  return openManuscript(scene()?.id, false, true, scope);
}
function toggleFocusMode(force) {
  const editor = $('#manuscript-text'),
    title = document.activeElement?.classList.contains('title-input'),
    at = editor ? [editor.selectionStart, editor.selectionEnd, editor.scrollTop] : null;
  if (force === undefined) force = !S.focus;
  S.focus = force;
  draw();
  const n = $('#manuscript-text');
  if (title) $('.title-input')?.focus({preventScroll: true});
  else if (n) {
    n.focus({preventScroll: true});
    if (at) {
      n.setSelectionRange(at[0], at[1]);
      n.scrollTop = at[2];
    }
  } else $('#read-toolbar')?.focus({preventScroll: true});
}
function keyboardDlg() {
  const pairs = [
    [
      'Alt + Shift + P',
      T('Быстрые команды: книга, сцена или действие', 'Command palette: book, scene or action'),
    ],
    ['Alt + Shift + J', T('Предложить правку выделения или продолжить сцену', 'Edit the selection or continue a scene')],
    ['Ctrl / ⌘ + S', T('Сохранить текущую сцену', 'Save the current scene')],
    ['Alt + Shift + F', T('Включить или выключить фокус', 'Toggle writing focus')],
    ['Alt + Shift + K', T('Поиск по тексту и канону книги', 'Search manuscript and canon')],
    ['Esc', T('Закрыть диалог или выйти из фокуса', 'Close current dialog or leave focus')],
    [
      'Tab / Shift + Tab',
      T('Перейти к следующему или предыдущему действию', 'Move to the next or previous action'),
    ],
  ];
  return dlg(
    T('Управление с клавиатуры', 'Keyboard controls'),
    div(
      'stack',
      pairs.map(([k, a]) => div('list-row', h('kbd', {class: 'shortcut'}, k), span('list-content', a)))
    )
  );
}
function libraryResumeCard() {
  if (!S.resume) return null;
  const p = S.projects.find((x) => x.id === S.resume.project_id && !x.error);
  if (!p) return null;
  return div(
    'resume-strip',
    span('swatch', icon('history')),
    div(
      'resume-copy',
      span('labelcap', T('Последняя работа', 'Last worked on')),
      h('strong', {}, p.title),
      h(
        'p',
        {},
        [p.author,p.genre,locDate(p.updated_at)].filter(Boolean).join(' · ')
      )
    ),
    S.bookmarks?.[p.id] && btn(T('К закладке','Go to bookmark'),()=>openBook(p.id,{bookmark:true}),{icon:'bookmark'}),
    btn(T('Продолжить рукопись', 'Resume manuscript'), () => openBook(p.id, {resume: true}), {
      icon: 'next',
      class: 'primary',
    })
  );
}
function firstManuscriptButton() {
  const b = btn(T('Открыть рукопись', 'Open manuscript'), () => openManuscript(null, true), {
    icon: 'write',
  });
  b.id = 'write-opening';
  return b;
}
function nextAuthorAction(p, f) {
  const {counts: c, pending} = f,
    hasPremise = !!norm(p.idea),
    hasPlan =
      c.scenes > 1 ||
      c.planned > 0 ||
      p.readiness?.stage === 'review' ||
      p.readiness?.stage === 'release';
  const resume = resumeSceneFor(p);
  if (pending.length) {
    const latest = pending.find((q) => !q.stale) || pending[0];
    return {
      step: 3,
      title: T('Решение за вами', 'A decision is waiting'),
      detail: T(
        'Прочитайте предложение, отметьте нужные изменения. До принятия текст и канон остаются прежними.',
        'Read the pending proposal and select the changes you want. Text and canon stay unchanged until you accept.'
      ),
      label: T('Рассмотреть предложенное', 'Review pending proposal'),
      run: () => reviewProposal(latest),
      icon: 'compare',
    };
  }
  if (!hasPremise)
    return {
      step: 0,
      title: T('Дайте книге отправную точку', 'Give the book a starting point'),
      detail: T(
        'Кто чего хочет и что может потерять? Одного предложения достаточно. Или сразу начните свою сцену.',
        'Who wants something, and what could they lose? One sentence is enough. Or skip straight to writing.'
      ),
      label: T('Записать замысел', 'Record the premise'),
      run: metaBookDlg,
      icon: 'edit',
    };
  if (!hasPlan && !c.words)
    return {
      step: 1,
      title: T('Превратите идею в план', 'Turn your idea into a plan'),
      detail: T(
        'Наметьте несколько сцен. Можно составить план вручную или запросить вариант у настроенной модели.',
        'Sketch a few scenes. Plan them yourself or ask a configured model for a proposal.'
      ),
      label: T('Составить план сцен', 'Plan the scenes'),
      run: () => planChooser(),
      icon: 'board',
    };
  if (c.scenes && c.final === c.scenes)
    return {
      step: 4,
      title: T('Рукопись готова к проверке выпуска', 'Manuscript ready for publication checks'),
      detail: T(
        'Проверьте состав книги и сформируйте файл. Рукопись на диске не изменится.',
        'Check what is included and create a file. The working manuscript stays unchanged.'
      ),
      label: T('Проверить и экспортировать', 'Check and export'),
      run: exportDlg,
      icon: 'export',
    };
  if (c.empty === 0 && c.words > 0) {
    const target =
      scenes().find((s) => s.id === p.readiness?.next_scene_id && s.status !== 'final') ||
      scenes().find((s) => s.status !== 'final');
    return {
      step: 3,
      title: T('Перечитайте книгу как читатель', 'Read the book as a reader'),
      detail: T(
        'Откройте вид чтения, проверьте сцены и отметьте готовые чистовиками.',
        'Open reading view, check each scene and mark finished ones Final.'
      ),
      label: T('Читать рукопись', 'Read manuscript'),
      run: () => {
        S.readScope = 'book';
        return openManuscript(target?.id, false, true);
      },
      icon: 'eye',
    };
  }
  const target =
    resume?.status !== 'final' && resume
      ? resume
      : scenes().find((x) => x.id === p.readiness?.next_scene_id) ||
        scenes().find((x) => !norm(x.text)) ||
        scene();
  return {
    step: 2,
    title: T('Напишите следующую сцену', 'Write the next scene'),
    detail: target
      ? sceneRef(target)
      : T('Добавьте точку входа в историю.', 'Add an opening for the story.'),
    label: target ? T('Продолжить сцену', 'Continue writing') : t('newScene'),
    run: target ? () => openManuscript(target.id, true) : () => sceneDlg(),
    icon: 'write',
  };
}
function bookPage() {
  const p = S.p;
  if (!p) return libraryPage();
  const f = bookFacts(p),
    c = f.counts,
    next = nextAuthorAction(p, f);
  const tasks = [
    [
      T('Замысел', 'Premise'),
      T('О чём эта книга?', 'What is the book about?'),
      !!norm(p.idea),
      metaBookDlg,
      'edit',
    ],
    [
      T('Структура', 'Structure'),
      fmt(c.volumes) + ' ' + T('том.', 'vol.') + ' · ' + fmt(c.chapters) + ' ' + T('гл.', 'ch.'),
      c.scenes > 1 || c.planned > 0,
      () => {
        const target = $('#book-structure');
        target?.scrollIntoView({block: 'start'});
        target?.focus({preventScroll: true});
      },
      'board',
    ],
    [
      T('Рукопись', 'Draft'),
      wordCount(c.words),
      c.scenes > 0 && c.empty === 0,
      () => openManuscript(null, true),
      'write',
    ],
    [
      T('Вычитка', 'Review'),
      fmt(c.final) + ' / ' + fmt(c.scenes) + ' ' + T('чистовиков', 'final'),
      c.scenes > 0 && c.final === c.scenes,
      () => openReader('book'),
      'eye',
    ],
    [T('Экспорт', 'Export'), T('Форматы и проверка', 'Formats and checks'), false, exportDlg, 'export'],
  ];
  const stepGrid = h(
    'ol',
    {class: 'step-strip', 'aria-label': T('Этапы работы над книгой', 'Book workflow')},
    tasks.map(([ttl, description, done, action, ico], i) =>
      h(
        'li',
        {},
        h(
          'button',
          {
            class: 'book-step' + (i === next.step ? ' now' : '') + (done ? ' done' : ''),
            type: 'button',
            'aria-current': i === next.step ? 'step' : null,
            onclick: ui(action),
          },
          span('book-step-index', done ? icon('check') : '0' + (i + 1)),
          div('book-step-content', h('strong', {}, ttl), span('small', description)),
          icon(ico)
        )
      )
    )
  );
  const mainAction = btn(next.label, next.run, {icon: next.icon, class: 'primary'});
  mainAction.id = 'next-author-step';
  return div(
    'book-desk',
    div(
      'book-hero',
      h('img', {src: '/cover.svg', alt: '', class: 'book-art'}),
      div(
        'book-hero-copy',
        eye(T('Рабочий план книги', 'Book workspace')),
        h('h1', {}, p.title),
        p.author && h('p', {class: 'book-author'}, p.author),
        p.idea && h('p', {class: 'book-premise'}, compact(p.idea, 245)),
        div(
          'actions',
          firstManuscriptButton(),
          btn(T('О книге', 'Book details'), metaBookDlg, {icon: 'edit', class: 'book-secondary'}),
          btn(T('Обложка', 'Cover'), () => coverDlg(p), {icon: 'camera', class: 'book-secondary'})
        )
      ),
      div(
        'book-hero-stats',
        span('labelcap', T('Готовность рукописи', 'Manuscript progress')),
        h('strong', {}, fmt(c.final) + ' / ' + fmt(c.scenes)),
        h('progress', {
          value: c.final,
          max: Math.max(1, c.scenes),
          'aria-label': T('Количество сцен со статусом «Чистовик»', 'Scenes marked Final'),
        }),
        span('tiny', wordCount(c.words) + ' · ' + T('томов: ', 'volumes: ') + fmt(c.volumes))
      )
    ),
    stepGrid,
    div(
      'book-work-grid',
      div(
        'stack',
        div(
          'next-card',
          span('swatch', icon(next.icon)),
          div(
            'next-copy',
            span('labelcap', T('Следующий шаг', 'Next step')),
            h('h2', {}, next.title),
            h('p', {}, next.detail)
          ),
          mainAction
        ),
        jobCard(),
        h(
          'section',
          {id: 'book-structure', class: 'panel outline-panel', tabindex: '-1'},
          ph(
            T('Тома, главы и сцены', 'Volumes, chapters and scenes'),
            T(
              'Раскройте том или главу. Названия и порядок можно менять, не перезаписывая рукопись.',
              'Expand a volume or chapter. Rename and reorder sections without rewriting the manuscript.'
            ),
            div(
              'actions',
              btn(
                T('Новый том', 'New volume'),
                () => manualPlanDlg({volume: nextNumber([...f.vols.keys()])}),
                {icon: 'plus'}
              ),
              btn(T('План сцен', 'Scene plan'), () => planChooser(), {icon: 'board', class: 'soft'})
            )
          ),
          structureOutline({manage: true}),
          !c.scenes &&
            guidance(
              T('В книге пока нет активных сцен', 'No active scenes yet'),
              T(
                'Создайте сцену или восстановите её из архива.',
                'Create a scene or restore one from the archive.'
              )
            )
        )
      ),
      h(
        'aside',
        {class: 'desk-side stack', 'aria-label': T('Состояние и файлы книги', 'Book status and files')},
        div(
          'panel',
          ph(T('Состояние книги', 'At a glance')),
          statusLine(T('Чистовики', 'Final scenes'), c.final, 'safe'),
          statusLine(T('Написано, на доработке', 'Written, not final'), c.drafts, 's-draft'),
          statusLine(T('Без текста', 'Still to write'), c.empty, 's-outline'),
          statusLine(T('Предложения к проверке', 'Pending proposals'), f.pending.length, 's-pending'),
          f.pending.length > 0 &&
            btn(
              T('Все предложения', 'All proposals'),
              () => {
                S.studioTab = 'proposals';
                return go(S.mode === 'mentor' ? 'mentor' : 'studio');
              },
              {icon: 'compare', class: 'slim quiet'}
            )
        ),
        recoveryPanel(),
        archivePanel(),
        div(
          'mini-panel white',
          h('h3', {}, T('Файлы книги', 'Book files')),
          h(
            'p',
            {},
            T(
              'Публикация содержит рукопись. Резервная копия также содержит канон, заметки и историю.',
              'A publication contains the manuscript. A backup also contains canon, notes and history.'
            )
          ),
          div(
            'actions',
            btn(T('Экспорт рукописи', 'Export manuscript'), exportDlg, {icon: 'export', class: 'slim'}),
            btn(T('Резервная копия', 'Back up book'), backupDlg, {icon: 'download', class: 'slim'})
          )
        )
      )
    )
  );
}
const statusLine = (label, n, color) =>
  div('desk-status-row', span('', label), span('chip ' + color, fmt(n)));
function nextNumber(labels) {
  const taken = new Set(labels.map(String));
  let n = Math.max(0, ...labels.filter((q) => /^\d{1,5}$/.test(q)).map(Number)) + 1;
  while (taken.has(String(n))) n++;
  return String(n);
}
function outlineKey(...parts) {
  return JSON.stringify([S.p.id, ...parts]);
}
function outlineDetails(id, label, count, current, body) {
  const open = outlineStates.has(id) ? outlineStates.get(id) : current;
  const content = div('outline-children');
  let made = false;
  const enter = () => {
    if (!made) {
      made = true;
      content.append(body());
    }
  };
  const d = h(
    'details',
    {
      class: 'tree-group',
      open: !!open,
      ontoggle: () => {
        outlineStates.set(id, d.open);
        if (d.open) enter();
      },
    },
    h(
      'summary',
      {},
      span('tree-caret', icon('next')),
      span('tree-name', label),
      span('tree-count', count)
    ),
    content
  );
  if (open) enter();
  return d;
}
function structureOutline({manage = false, goScene = null} = {}) {
  const p = S.p,
    active = scene(),
    f = bookFacts(p),
    cb = goScene || ((id) => openManuscript(id, true));
  if (!f.counts.scenes)
    return div(
      'note',
      T('Сцены появятся здесь после добавления.', 'Scenes appear here once they are added.')
    );
  const vols = [...f.vols];
  return div(
    'structure-outline' + (manage ? ' tree-manage' : ''),
    vols.map(([v, ch], vi) =>
      outlineDetails(
        outlineKey('v', v),
        labelPart('volume', v),
        fmt(ch.size) + ' ' + T('гл.', 'ch.'),
        v === String(active?.volume),
        () => {
          const cs = [...ch];
          return div(
            'stack tight',
            manage &&
              div(
                'tree-tools actions',
                btn(
                  T('Новая глава', 'New chapter'),
                  () => manualPlanDlg({volume: v, chapter: nextNumber(cs.map((x) => x[0]))}),
                  {icon: 'plus', class: 'slim'}
                ),
                btn(T('Переименовать том', 'Rename volume'), () => renameSection(v), {
                  icon: 'edit',
                  class: 'slim',
                }),
                btn(T('Том выше', 'Move volume up'), () => bumpSection(v, null, -1), {
                  icon: 'up',
                  class: 'slim',
                  iconOnly: true,
                  disabled: vi === 0,
                }),
                btn(T('Том ниже', 'Move volume down'), () => bumpSection(v, null, 1), {
                  icon: 'bottom',
                  class: 'slim',
                  iconOnly: true,
                  disabled: vi === vols.length - 1,
                })
              ),
            cs.map(([chLabel, rows], ci) =>
              outlineDetails(
                outlineKey('c', v, chLabel),
                labelPart('chapter', chLabel),
                fmt(rows.length) + ' ' + T('сц.', 'sc.'),
                v === String(active?.volume) && chLabel === String(active?.chapter),
                () =>
                  div(
                    'stack tight',
                    manage &&
                      div(
                        'tree-tools actions',
                        btn(t('newScene'), () => sceneDlg(null, {volume: v, chapter: chLabel}), {
                          icon: 'plus',
                          class: 'slim',
                        }),
                        btn(T('Изменить главу', 'Change chapter'), () => renameSection(v, chLabel), {
                          icon: 'edit',
                          class: 'slim',
                        }),
                        btn(T('Глава выше', 'Move chapter up'), () => bumpSection(v, chLabel, -1), {
                          icon: 'up',
                          iconOnly: true,
                          disabled: ci === 0,
                        }),
                        btn(T('Глава ниже', 'Move chapter down'), () => bumpSection(v, chLabel, 1), {
                          icon: 'bottom',
                          iconOnly: true,
                          disabled: ci === cs.length - 1,
                        })
                      ),
                    rows.map((s, i) =>
                      div(
                        'tree-scene ' + (s.id === S.sid ? ' on' : ''),
                        h(
                          'button',
                          {
                            type: 'button',
                            'aria-current': s.id === S.sid ? 'location' : null,
                            onclick: ui(() => cb(s.id)),
                            title: s.title,
                          },
                          span('tree-ordinal', String(i + 1).padStart(2, '0')),
                          icon('file'),
                          span('tree-title', s.title),
                          span('tree-status ' + ('s-' + s.status), stat(s.status))
                        ),
                        manage &&
                          btn(T('Карточка сцены: ', 'Scene details: ') + s.title, () => sceneDlg(s), {
                            icon: 'studio',
                            iconOnly: true,
                          })
                      )
                    )
                  )
              )
            )
          );
        }
      )
    )
  );
}
async function submitStructure(rows) {
  await flush();
  const p = S.p;
  const result = await api('save_structure', {
    project_id: p.id,
    expected_revision: p.revision,
    scenes: rows.map(({id, volume, chapter}) => ({id, volume, chapter})),
  });
  replaceProject(result.project);
  draw();
  note(T('Структура сохранена. Текст сцен не изменён.', 'Structure saved. Scene text is unchanged.'));
}
function renameSection(v, chLabel = null) {
  const p = S.p,
    f = bookFacts(p),
    isVol = chLabel === null,
    where = select(
      [...f.vols.keys()].map((x) => [x, labelPart('volume', x)]),
      v
    ),
    label = inp(isVol ? v : chLabel, {maxlength: 200, required: true, autofocus: true}),
    n = isVol ? [...f.vols.get(v).values()].flat().length : f.vols.get(v).get(chLabel).length;
  return dlg(
    isVol ? T('Переименовать том', 'Rename volume') : T('Изменить главу', 'Change chapter'),
    div(
      'stack',
      notice(
        T('Сцен в разделе: ', 'Scenes in this section: ') +
          fmt(n) +
          T('. Рукопись не изменится.', '. Manuscript text is unchanged.')
      ),
      field(
        isVol
          ? T('Новое имя или номер тома', 'New volume name or number')
          : T('Новое имя или номер главы', 'New chapter name or number'),
        label
      ),
      !isVol && field(T('Переместить в том', 'Move into volume'), where)
    ),
    {
      save: async () => {
        const name = norm(label.value),
          target = isVol ? name : where.value;
        if (!name) throw Error(T('Укажите название или номер.', 'Enter a name or number.'));
        if (
          (isVol && target !== v && f.vols.has(target)) ||
          (!isVol && (target !== v || name !== chLabel) && f.vols.get(target)?.has(name))
        )
          throw Error(
            T(
              'Раздел с таким именем уже есть. Выберите другое, чтобы не объединять разделы случайно.',
              'A section with that name already exists. Use a distinct name to avoid merging sections.'
            )
          );
        let rows = scenes().map((s) =>
          String(s.volume) === v && (isVol || String(s.chapter) === chLabel)
            ? {...s, volume: target, chapter: isVol ? s.chapter : name}
            : s
        );
        if (!isVol && target !== v) {
          const selected = rows.filter((s) => String(s.volume) === target && String(s.chapter) === name);
          rows = rows.filter((s) => !selected.includes(s));
          const i = rows.findLastIndex((s) => String(s.volume) === target);
          rows.splice(i + 1, 0, ...selected);
        }
        outlineStates.set(outlineKey('v', target), true);
        if (!isVol) outlineStates.set(outlineKey('c', target, name), true);
        await submitStructure(rows);
      },
    }
  );
}
async function bumpSection(v, c, move) {
  const f = bookFacts(),
    vs = [...f.vols.entries()],
    i = vs.findIndex(([k]) => k === v),
    swap = (arr, j) => {
      if (j + move >= 0 && j + move < arr.length) [arr[j + move], arr[j]] = [arr[j], arr[j + move]];
    };
  if (c == null) swap(vs, i);
  const rows = vs.flatMap(([k, arr]) => {
    const cs = [...arr];
    if (k === v && c != null)
      swap(
        cs,
        cs.findIndex(([k0]) => k0 === c)
      );
    return cs.flatMap(([, seq]) => seq);
  });
  await submitStructure(rows);
}
function outlineDlg() {
  let d;
  d = dlg(
    T('Оглавление книги', 'Book contents'),
    div(
      'stack',
      structureOutline({
        goScene: async (id) => {
          if (S.view === 'write' && S.read) {
            S.readFinal=false;
            await openManuscript(id,false,true,'scene');
          } else await openManuscript(id,true);
          d.close();
        },
      }),
      btn(
        T('Управлять структурой', 'Manage structure'),
        async () => {
          d.close();
          await go('book');
          $('#book-structure')?.focus();
        },
        {icon: 'board'}
      )
    ),
    {lg: true}
  );
  return d;
}
function planChooser() {
  const p = S.p,
    s = scene();
  let d;
  const hand = () => {
      d.close();
      return manualPlanDlg({volume: s?.volume, chapter: s?.chapter});
    },
    bulk = () => {
      d.close();
      return bulkPlanDlg();
    },
    ai = () => {
      d.close();
      return outlineAIDlg();
    };
  d = dlg(
    T('Как составить план?', 'How would you like to plan?'),
    div(
      'stack',
      feature(
        T('Запланировать свои сцены', 'Plan your own scenes'),
        T(
          'Добавляйте заголовки и сюжетные такты; запись пройдёт через проверку.',
          'Enter titles and beats, then review what will be added.'
        ),
        'board',
        'green',
        hand
      ),
      feature(
        T('Вставить готовый план', 'Paste an existing outline'),
        T(
          'Удобно для нескольких глав или томов сразу.',
          'Useful for several chapters or volumes at once.'
        ),
        'list',
        'ochre',
        bulk
      ),
      feature(
        T('Запросить предложение у модели', 'Ask a model for a proposal'),
        T(
          'Сначала покажем, какие данные получит выбранная модель. Репетиция не использует ИИ.',
          'See what will go to the selected model first. Rehearsal does not use AI.'
        ),
        'mentor',
        '',
        ai
      )
    ),
    {kicker: p.title}
  );
  return d;
}
function manualPlanDlg(base = {}) {
  const p = S.p,
    shared = div('stack'),
    f = bookFacts(),
    rows = [];
  const volumes = h(
    'datalist',
    {id: 'planned-vols'},
    [...f.vols.keys()].map((x) => h('option', {value: x}))
  );
  const chapters = h(
    'datalist',
    {id: 'planned-chaps'},
    [...new Set([...f.vols.values()].flatMap((x) => [...x.keys()]))].map((x) => h('option', {value: x}))
  );
  const add = (defaults = {}, focus = false) => {
    const title = inp('', {
        required: true,
        maxlength: 400,
        placeholder: T('Например: Письмо в переплёте', 'For example: The letter in the binding'),
      }),
      vol = inp(defaults.volume || '1', {required: true, maxlength: 200, list: 'planned-vols'}),
      chap = inp(defaults.chapter || '1', {required: true, maxlength: 200, list: 'planned-chaps'}),
      beats = area('', {
        rows: 2,
        maxlength: 20000,
        placeholder: T('Цель героя, препятствие и поворот', 'The goal, obstacle and turn'),
      });
    const index = span('labelcap'),
      r = {title, vol, chap, beats, index};
    r.box = div(
      'card',
      div(
        'spaced',
        index,
        btn(
          T('Убрать строку', 'Remove row'),
          () => {
            const i = rows.indexOf(r);
            rows.splice(i, 1);
            r.box.remove();
            indexRows();
            if (!rows.length) add(base, true);
          },
          {icon: 'trash', iconOnly: true}
        )
      ),
      div(
        'stack tight',
        field(T('Название сцены', 'Scene title'), title),
        div('field-row', field(t('volume'), vol), field(t('chapter'), chap)),
        field(
          T('Что происходит?', 'What happens?'),
          beats,
          T(
            'Необязательно. Это заметка, не текст рукописи.',
            'Optional. This is a beat, not manuscript prose.'
          )
        )
      )
    );
    rows.push(r);
    shared.append(r.box);
    indexRows();
    if (focus) title.focus();
  };
  const indexRows = () =>
    rows.forEach((r, i) => {
      r.index.textContent = T('Сцена ', 'Scene ') + (i + 1);
    });
  add(base);
  return dlg(
    T('План сцен', 'Plan scenes'),
    div(
      'stack',
      notice(
        T(
          'Новый номер или название создаёт раздел. Совпадающие названия томов и глав используются повторно.',
          'A new number or name creates a section. Existing volume and chapter names are reused.'
        )
      ),
      volumes,
      chapters,
      shared,
      btn(
        T('Ещё сцена', 'Add another scene'),
        () => {
          if (rows.length >= 100) {
            note(
              T(
                'Для большого плана добавляйте не более 100 строк за раз.',
                'Add at most 100 scenes at a time for a large outline.'
              )
            );
            return;
          }
          const r = rows.at(-1);
          add({volume: r?.vol.value, chapter: r?.chap.value}, true);
        },
        {icon: 'plus'}
      )
    ),
    {
      lg: true,
      ok: T('Проверить план', 'Review plan'),
      save: async () =>
        stageRows(
          p.id,
          rows.map((r) => ({
            title: norm(r.title.value),
            volume: norm(r.vol.value),
            chapter: norm(r.chap.value),
            beats: norm(r.beats.value),
          }))
        ),
    }
  );
}
async function stageRows(pid, rows) {
  if (!rows.length || rows.some((r) => !r.title || !r.volume || !r.chapter))
    throw Error(
      T(
        'Для каждой сцены укажите том, главу и название.',
        'For every scene, enter a volume, chapter and title.'
      )
    );
  const r = await api('stage_outline', {project_id: pid, scenes: rows});
  replaceProject(r.project);
  draw();
  await reviewProposal(r.proposal);
}
function bulkPlanDlg() {
  const p = S.p,
    a = area('', {
      required: true,
      rows: 10,
      maxlength: 150000,
      autofocus: true,
      placeholder: T(
        '1 | 1 | Письмо в переплёте | Ирина замечает чужую печать\n1 | 2 | На пристани | Свидетель ставит условие\n2 | 1 | Обратный путь',
        '1 | 1 | The letter in the binding | Irina notices an unfamiliar seal\n1 | 2 | At the pier | A witness sets a condition\n2 | 1 | The return'
      ),
    });
  return dlg(
    T('Вставить план по строкам', 'Paste a line-by-line outline'),
    div(
      'stack',
      notice(
        T(
          'На каждой строке: том | глава | название сцены | такт (необязательно). Можно использовать табуляцию вместо |. До принятия ни одна сцена не будет добавлена.',
          'One row per scene: volume | chapter | scene title | optional beat. Tabs also work. Nothing is added until you accept.'
        )
      ),
      field(T('Строки плана', 'Outline rows'), a)
    ),
    {
      lg: true,
      ok: T('Проверить план', 'Review plan'),
      save: async () => {
        const rows = a.value
          .split(/\r?\n/)
          .map((x) => x.trim())
          .filter(Boolean)
          .map((l, i) => {
            const [volume, chapter, title, ...beats] = l
              .split(l.includes('\t') ? '\t' : '|')
              .map((x) => x.trim());
            if (!title || !chapter || !volume)
              throw Error(T('Не хватает полей в строке ', 'Missing fields on line ') + (i + 1));
            return {volume, chapter, title, beats: beats.join(' | ')};
          });
        await stageRows(p.id, rows);
      },
    }
  );
}
function outlineAIDlg() {
  const p = S.p,
    preferred = p.routes?.outliner || 'demo',
    prov = select(pvChoices(), preferred);
  const n = inp('1', {type: 'number', required: true, min: 1, max: 10}),
    target = inp('8', {type: 'number', required: true, min: 1, max: 80});
  const a = area('', {
    rows: 4,
    maxlength: 12000,
    placeholder: T(
      'Например: семейная тайна без мистики; у каждой главы есть выбор.',
      'For example: a family secret with no supernatural elements; give each chapter a choice.'
    ),
  });
  const dest = div('');
  const update = () => {
    const v = S.providers.find((x) => x.id === prov.value);
    dest.replaceChildren(
      notice(
        v?.kind === 'demo'
          ? T(
              'Репетиция показывает фиксированный учебный план. Поля формы передаются подключённой модели, но не меняют этот образец.',
              'Rehearsal shows a fixed sample outline. The form guides a connected model, but does not change the sample.'
            )
          : T(
              'Адрес, материалы и цена будут показаны до отправки.',
              'See the exact destination, material and cost before sending.'
            )
      )
    );
  };
  prov.addEventListener('change', update);
  update();
  return dlg(
    T('Запрос плана книги', 'Book outline request'),
    div(
      'stack',
      p.idea && div('card', span('labelcap', t('idea')), h('p', {class: 'wrap'}, compact(p.idea, 360))),
      providerField(prov),
      div(
        'field-row',
        field(T('Сколько томов?', 'How many volumes?'), n),
        field(T('Примерное число сцен', 'Approximate scene count'), target)
      ),
      field(T('Дополнительные пожелания', 'Additional direction'), a),
      dest
    ),
    {
      ok: T('Проверить контекст', 'Inspect request'),
      save: async () => {
        const extra =
          p.language === 'en'
            ? 'Propose an outline for ' +
              n.value +
              ' volume(s), around ' +
              target.value +
              ' distinct scenes. Keep existing prose intact and propose only useful additions.\n'
            : 'Предложи план для ' +
              n.value +
              ' томов, около ' +
              target.value +
              ' разных сцен. Предлагай только полезные добавления, существующее повествование не меняй.\n';
        await previewDialog(
          {
            project_id: p.id,
            role: 'outliner',
            mode: 'book_outline',
            provider_id: prov.value,
            language: p.language,
            task: extra + a.value.trim(),
            max_tokens: Math.min(8000, Math.max(1500, Number(target.value) * 140)),
          },
          'outline'
        );
      },
    }
  );
}
function archiveSceneDlg(s) {
  return confirmIt(
    T('Убрать сцену в архив?', 'Archive this scene?'),
    T(
      'Сцена исчезнет из оглавления и экспорта. Её текст останется в книге и доступен для восстановления. ',
      'The scene will leave the outline and exports. Its text stays in the book and can be restored. '
    ) + s.title,
    T('В архив', 'Archive scene'),
    async () => {
      await flush();
      const p = S.p,
        x = scenes().find((x) => x.id === s.id);
      if (!x) return;
      const r = await api('archive_scene', {
        project_id: p.id,
        scene_id: x.id,
        expected_revision: x.revision,
        base_hash: x.hash,
      });
      replaceProject(r.project);
      S.draft = null;
      S.sid = scenes().find((q) => q.id !== s.id)?.id;
      if (!S.sid) S.view = 'book';
      else rememberWhere();
      $$('dialog[open]').forEach((x) => x.close());
      draw();
      note(
        T(
          'Сцена в архиве. Её можно вернуть в плане книги.',
          'Scene archived. Restore it from the book plan.'
        )
      );
    }
  );
}
function archivePanel() {
  const p = S.p,
    all = p.archived_scenes || [];
  if (!all.length) return null;
  return div(
    'mini-panel white',
    details(
      T('Архив сцен', 'Archived scenes') + ' · ' + fmt(all.length),
      h('p', {}, T('Архивные сцены не экспортируются.', 'Archived scenes are excluded from exports.')),
      all.map((x) =>
        div(
          'list-row',
          span('list-content wrap', x.title || x.id),
          btn(
            T('Вернуть', 'Restore'),
            async () => {
              const r = await api('unarchive_scene', {
                project_id: p.id,
                scene_id: x.id || x.scene_id,
                expected_revision: S.p.revision,
              });
              replaceProject(r.project);
              draw();
              note(T('Сцена возвращена в рукопись.', 'Scene returned to the manuscript.'));
            },
            {class: 'slim'}
          )
        )
      )
    )
  );
}
function recoveryPanel() {
  const rows = S.p?.recovery_drafts || [],
    events = S.p?.recovery_events || [];
  if (!rows.length && !events.length) return null;
  return div(
    'mini-panel recovery-panel',
    h('h3', {}, T('Восстановление', 'Recovery')),
    rows.length > 0 &&
      h(
        'p',
        {},
        T(
          'Найдены отдельные рабочие копии. Они не изменили рукопись.',
          'Separate working copies were found. They have not changed the manuscript.'
        )
      ),
    rows.map((x) =>
      div(
        'list-row',
        span('list-content wrap', x.title || x.scene_title || nameFor(x.scene_id) || t('scene')),
        btn(T('Посмотреть', 'Review'), () => reviewRecovery(x.draft_id || x.id), {class: 'slim'})
      )
    ),
    events.length > 0 &&
      details(
        T('Изменения вне студии', 'External changes') + ' · ' + events.length,
        events.map((x) =>
          div(
            'list-row',
            span(
              'list-content wrap',
              locDate(x.created_at) || T('Прерванное сохранение', 'Interrupted write')
            ),
            btn(T('Подробности', 'Details'), () => showRecoveryEvent(x.id), {class: 'slim'})
          )
        )
      )
  );
}
async function showRecoveryEvent(id) {
  const p = S.p.id,
    permitted = overlayTicket(),
    r = await api('get_recovery_event', {project_id: p, recovery_id: id});
  if (!permitted()) return;
  const event = r.event || {},
    box = div(
      'stack',
      notice(
        T(
          'Поздние изменения файлов не были перезаписаны. Студия сохранила отдельные копии из прерванной записи.',
          'Later file edits were not overwritten. The studio kept separate copies from the interrupted write.'
        )
      ),
      h(
        'p',
        {class: 'small'},
        T('Затронуто файлов: ', 'Files involved: ') + fmt((event.affected || []).length)
      )
    );
  if (event.scene_drafts?.length)
    box.append(
      h(
        'p',
        {class: 'note'},
        T(
          'Сохранённые варианты сцен доступны в разделе «Восстановление».',
          'Preserved scene copies are listed in Recovery.'
        )
      )
    );
  if (r.files?.length)
    box.append(
      h('h3', {}, T('Сохранённые версии файлов', 'Preserved file versions')),
      ...r.files.map((file) =>
        div(
          'list-row',
          span('list-content mono wrap', file),
          btn(
            T('Просмотреть файл', 'View file'),
            async () => {
              const valid = overlayTicket(),
                answer = await api('get_recovery_event', {project_id: p, recovery_id: id, file});
              if (!valid()) return;
              dlg(
                answer.file,
                div(
                  'stack',
                  h('pre', {class: 'pre'}, answer.text || ''),
                  btn(
                    T('Скачать копию', 'Download a copy'),
                    () =>
                      blobSave(
                        new Blob([answer.text || ''], {type: 'text/plain;charset=utf-8'}),
                        String(answer.file || 'file')
                          .split('/')
                          .at(-1)
                      ),
                    {icon: 'download'}
                  )
                ),
                {lg: true}
              );
            },
            {class: 'slim'}
          )
        )
      )
    );
  return dlg(T('Прерванное сохранение', 'Interrupted write'), box, {lg: true});
}
async function reviewRecovery(id) {
  const p = S.p,
    r = await api('get_recovery_draft', {project_id: p.id, draft_id: id}),
    raw = r.draft || {},
    sc = r.scene || null;
  let d;
  const save = async (mode) => {
    const x = await api('recover_draft', {project_id: p.id, draft_id: id, mode});
    replaceProject(x.project);
    S.draft = null;
    d.close();
    const target = x.scene?.id || x.scene_id || raw.scene_id;
    await openManuscript(target, true);
    note(T('Рабочий текст сохранён в рукописи.', 'The working text was saved to the manuscript.'));
  };
  d = dlg(
    T('Проверка рабочей копии', 'Review working copy'),
    div(
      'stack',
      notice(
        r.can_replace
          ? T(
              'Сцена на диске не менялась с момента создания копии. Можно восстановить её текст или сохранить отдельную сцену.',
              'The disk scene has not changed since this working copy. You can restore it or keep it as a separate scene.'
            )
          : T(
              'Сцена на диске изменилась или недоступна. Чтобы ничего не затереть, восстановите текст как отдельную сцену.',
              'The disk scene changed or is unavailable. Recover the text as a separate scene to avoid overwriting it.'
            )
      ),
      comparison(sc?.text, raw.text, T('На диске', 'On disk'), T('Рабочая копия', 'Working copy'))
    ),
    {
      lg: true,
      ok: r.can_replace
        ? T('Восстановить в сцену', 'Restore into scene')
        : T('Сохранить отдельной сценой', 'Save as separate scene'),
      save: () => save(r.can_replace ? 'replace' : 'copy'),
      extras: [
        r.can_replace
          ? btn(T('Отдельной сценой', 'As separate scene'), () => save('copy'), {class: 'soft'})
          : null,
        btn(
          T('Удалить копию', 'Discard copy'),
          () =>
            confirmIt(
              T('Удалить только рабочую копию?', 'Discard only this working copy?'),
              T('Рукопись на диске останется без изменений.', 'The manuscript on disk stays unchanged.'),
              T('Удалить копию', 'Discard copy'),
              async () => {
                const x = await api('discard_recovery_draft', {project_id: p.id, draft_id: id});
                if (x.project) replaceProject(x.project);
                else replaceProject((await api('open_project', {id: p.id})).project);
                d.close();
                draw();
              }
            ),
          {class: 'danger'}
        ),
      ].filter(Boolean),
    }
  );
  return d;
}
async function downloadTicket(x) {
  if (!x?.download_url)
    throw Error(T('Студия не вернула ссылку на файл.', 'The studio did not return a download link.'));
  const u = new URL(x.download_url, location.origin);
  if (u.origin !== location.origin || !u.pathname.startsWith('/download/'))
    throw Error(T('Некорректная ссылка на локальный файл.', 'Invalid local download link.'));
  const r = await fetch(u, {headers: {'X-Studio-Session': token()}});
  if (!r.ok)
    throw Error(
      T('Не удалось получить файл. Попробуйте ещё раз.', 'Could not retrieve the file. Try again.')
    );
  blobSave(await r.blob(), x.filename);
  note(T('Передано браузеру на сохранение: ', 'Sent to the browser for saving: ') + x.filename);
}
function backupDlg() {
  return confirmIt(
    T('Резервная копия книги', 'Back up this book'),
    T(
      'ZIP содержит тексты, канон, заметки, проектные навыки и историю. Ключей моделей в копии нет. Храните ZIP в надёжном месте.',
      'The ZIP contains manuscript, canon, notes, project Skills and history, but no model keys. Keep the ZIP in a safe place.'
    ),
    T('Скачать копию', 'Download backup'),
    async () => {
      await flush();
      await downloadTicket(await api('backup_project', {project_id: S.p.id}));
    }
  );
}
function restoreBookDlg() {
  const f = inp('', {
    type: 'file',
    required: true,
    accept: '.zip,application/zip',
    class: 'file-input',
    'aria-label': T('ZIP-файл резервной копии', 'Backup ZIP file'),
  });
  return dlg(
    T('Импорт резервной копии', 'Import a book backup'),
    div(
      'stack',
      notice(
        T(
          'Поддерживается ZIP, созданный командой «Резервная копия». Импорт создаст новую книгу и не заменит текущую.',
          'Use a ZIP created by Back up book. Import creates a new book and never replaces an existing one.'
        )
      ),
      field(T('ZIP-файл резервной копии', 'Backup ZIP file'), f)
    ),
    {
      ok: T('Импортировать как новую книгу', 'Import as a new book'),
      save: async () => {
        const chosen = f.files[0];
        if (!chosen || chosen.size > 48 * 1024 * 1024)
          throw Error(T('Выберите ZIP-файл не более 48 МБ.', 'Choose a ZIP file up to 48 MB.'));
        await flush();
        const response = await fetch('/api/restore_project', {
          method: 'POST',
          headers: {
            'X-Studio-Session': token(),
            'Content-Type': 'application/zip',
            'Accept-Language': S.lang,
          },
          body: chosen,
        });
        const x = await response.json();
        if (!response.ok || x.error)
          throw Error(x.error || T('Книга не импортирована.', 'The book could not be imported.'));
        if (x.projects) S.projects = x.projects;
        enterBook(x.project);
        rememberWhere();
        draw();
        note(T('Резервная копия открыта как новая книга.', 'Backup opened as a new book.'));
      },
    }
  );
}
async function shellTools() {
  const permitted = overlayTicket();
  const s = await api('shell_status', {id:window.studioShell?.id}),
    flags = s.capabilities || {},
    txt = JSON.stringify(s.diagnostics || {}, null, 2);
  if (!permitted()) return null;
  return dlg(
    T('Локальные данные и диагностика', 'Local data and diagnostics'),
    div(
      'stack',
      notice(
        T(
          'В диагностике нет рукописей и ключей. Путь ниже виден только вам; он не копируется туда.',
          'Diagnostics contain no manuscript data or credentials. The local path below is shown only to you and stays out of the copy.'
        )
      ),
      div(
        'card',
        h('strong', {}, 'AI Literary Studio ' + s.version + ' · FaustITZDev'),
        div('small', s.release_channel || ''),
        div('small', s.workspace_mode === 'portable'
          ? T('Отдельная переносная библиотека','Separate portable library')
          : s.workspace_mode === 'custom' ? T('Пользовательская папка библиотеки','Custom library folder')
          : T('Основная библиотека этого компьютера','Main library on this computer')),
        div('mono wrap', s.data_location || '')
      ),
      details(T('Содержимое диагностики', 'Diagnostics contents'), h('pre', {class: 'pre'}, txt)),
      div(
        'actions',
        btn(
          T('Скопировать диагностику', 'Copy diagnostics'),
          async () => {
            try {
              await navigator.clipboard.writeText(txt);
              note(T('Диагностика скопирована.', 'Diagnostics copied.'));
            } catch {
              blobSave(new Blob([txt], {type: 'application/json'}), 'studio-diagnostics.json');
              note(T('Диагностика сохранена как файл.', 'Diagnostics saved as a file.'));
            }
          },
          {icon: 'list'}
        ),
        flags.open_data_folder &&
          btn(T('Открыть папку данных', 'Open data folder'), () => api('shell_open_data', {}), {
            icon: 'library',
          }),
        flags.exit &&
          btn(
            T('Закрыть студию', 'Quit studio'),
            () =>
              confirmIt(
                T('Закрыть локальную студию?', 'Quit the local studio?'),
                T(
                  'Сохраните текст и завершите запросы ИИ во всех окнах этой студии. После остановки снова откройте приложение.',
                  'Save text and finish model requests in all studio windows. After quitting, launch the application again.'
                ),
                T('Закрыть студию', 'Quit studio'),
                async () => {
                  await flush();
                  await api('shell_exit', {id: window.studioShell?.id});
                  $$('dialog[open]').forEach((x) => x.close());
                  $('#app').replaceChildren(
                    div(
                      'boot',
                      span('brand-letter', 'ℓ'),
                      h('h1', {}, T('Студия остановлена', 'Studio stopped')),
                      h(
                        'p',
                        {},
                        T(
                          'Чтобы вернуться к книгам, снова запустите AI Literary Studio.',
                          'Relaunch AI Literary Studio to return to your books.'
                        )
                      )
                    )
                  );
                }
              ),
            {icon: 'stop', class: 'danger'}
          )
      )
    )
  );
}
function releaseMessage(code) {
  return (
    {
      no_scenes: T('В разделе нет сцен.', 'This scope has no scenes.'),
      empty_scenes: T('Есть сцены без текста.', 'Some scenes are empty.'),
      empty: T('Есть сцены без текста.', 'Some scenes are empty.'),
      unfinished: T('Есть сцены, ещё не отмеченные чистовиком.', 'Some scenes are not marked Final.'),
      unapproved_scenes: T(
        'Есть сцены, ещё не отмеченные чистовиком.',
        'Some scenes are not marked Final.'
      ),
      pending_proposals: T('Есть нерассмотренные предложения.', 'Some proposals still need review.'),
      missing_premise: T('Замысел не записан.', 'The premise is not recorded.'),
      continuity_not_checked: T(
        'Проверка связности не проведена для последней редакции.',
        'Continuity has not been checked for the latest revision.'
      ),
      no_current_audit: T(
        'Проверка связности не проведена для последней редакции.',
        'Continuity has not been checked for the latest revision.'
      ),
      changed_after_approval: T('Текст изменился после утверждения.', 'Text changed after approval.'),
      legacy_approval_unverified: T(
        'Есть чистовики без проверки текущей редакции.',
        'Some legacy finals lack revision verification.'
      ),
      outstanding_payoffs: T('Проверьте обещанные развязки.', 'Check plot threads with a payoff due.'),
      open_questions: T('В каноне остаются открытые вопросы.', 'The canon still has open questions.'),
      open_threads: T('Есть открытые сюжетные нити.', 'Some plot threads are still open.'),
      unresolved_threads: T('Есть открытые сюжетные нити.', 'Some plot threads are still open.'),
    }[code] ||
    T('Проверьте состояние книги перед публикацией.', 'Review the book’s status before publishing.')
  );
}
function exportReviewDlg() {
  const p = S.p,
    f = bookFacts(p);
  const name = select(
    [
      ['epub', 'EPUB · ' + T('Электронная книга', 'E-book')],
      ['fb2', 'FB2 · FictionBook'],
      ['docx', 'DOCX · Word'],
      ['pdf', 'PDF · ' + T('Для печати', 'Print')],
      ['md', 'Markdown · .md'],
      ['txt', T('Простой текст · .txt', 'Plain text · .txt')],
      ['bundle', 'ZIP · Markdown + TXT'],
    ],
    S.exportFormat || 'epub'
  );
  const volume = select(
      [['', t('whole')], ...[...f.vols.keys()].map((x) => [x, labelPart('volume', x)])],
      ''
    ),
    approve = tick(
      T('Только сцены со статусом «Чистовик»', 'Only scenes marked Final'),
      f.counts.scenes > 0 && f.counts.final === f.counts.scenes
    );
  const lang = select(
    [
      ['ru', 'Русский'],
      ['en', 'English'],
    ],
    p.language || S.lang
  );
  const hasAssignedCover = !!coverKey(p);
  const coverOption = tick(T('Добавить обложку в файл','Include assigned cover'), true);
  const computed = div('stack tight'),
    report = div('stack tight'),
    modeHint = h('p', {class: 'note', id: 'export-intent'}),
    rowTip = h('p', {class: 'small', role: 'status', 'aria-live': 'polite'});
  let d,
    ready = false,
    seq = 0;
  const calc = () => {
    const all = (p.scenes || []).filter((s) => !volume.value || String(s.volume) === volume.value),
      included = all.filter((s) => !approve.n.checked || s.status === 'final'),
      drafts = included.filter((s) => s.status !== 'final'),
      empty = included.filter((s) => !norm(s.text)),
      words = included.reduce((n, x) => n + wc(x.text), 0);
    return {all, included, drafts, empty, words};
  };
  const changes = () => {
    const {all, included, drafts, empty, words} = calc(),
      cs = new Set(included.map((s) => JSON.stringify([s.volume, s.chapter])));
    ready = !!included.length && words > 0;
    rowTip.textContent =
      T('Будет включено: ', 'Included: ') +
      fmt(included.length) +
      ' / ' +
      fmt(all.length) +
      ' ' +
      T('сц.', 'scenes') +
      ' · ' +
      fmt(cs.size) +
      ' ' +
      T('гл.', 'chapters') +
      ' · ' +
      wordCount(words);
    computed.replaceChildren(
      rowTip,
      ready
        ? drafts.length || empty.length
          ? notice(
              T('Рабочий экспорт: черновиков ', 'Draft export: ') +
                fmt(drafts.length) +
                T(', пустых сцен ', ', empty scenes ') +
                fmt(empty.length) +
                '.'
            )
          : notice(
              T('Экспорт содержит только чистовики.', 'This export contains only Final scenes.'),
              'good'
            )
        : notice(
            approve.n.checked
              ? T(
                  'Нет непустых чистовиков в этом разделе. Снимите отметку или завершите нужные сцены.',
                  'No nonempty finals in this scope. Uncheck the filter or finish the relevant scenes.'
                )
              : T(
                  'Здесь пока нет текста для экспорта. Напишите хотя бы одну сцену или выберите другой том.',
                  'There is no prose in this scope yet. Write a scene or select a different volume.'
                )
          )
    );
    if (d?.ok) d.ok.disabled = !ready;
    const hints = {
      epub: T('Для электронных читалок и публикации.', 'For e-readers and digital publishing.'),
      fb2: T('Для читалок с поддержкой FictionBook.', 'For readers that support FictionBook.'),
      docx: T(
        'Для правки в Word и передачи редактору.',
        'For further editing in Word or sharing with an editor.'
      ),
      pdf: T(
        'Постраничный макет для печати или вычитки.',
        'Paginated layout for print or proofreading.'
      ),
      md: T('Один текстовый файл с заголовками Markdown.', 'One text file with Markdown headings.'),
      txt: T('Обычный текст без форматирования.', 'Plain text without formatting.'),
      bundle: T(
        'Редактируемые Markdown и TXT в одном ZIP. Это не резервная копия книги.',
        'Editable Markdown and TXT in one ZIP. This is not a project backup.'
      ),
    };
    const supportsCover = ['epub','fb2','docx'].includes(name.value);
    coverOption.el.hidden = !hasAssignedCover || !supportsCover;
    modeHint.textContent = (hints[name.value] || '') + (hasAssignedCover && !supportsCover
      ? ' ' + T('В этот формат обложка не добавляется.','This format does not include artwork.') : '');
  };
  const check = async () => {
    const latest = ++seq;
    report.replaceChildren(
      h(
        'p',
        {class: 'tiny', role: 'status'},
        T('Проверяем состав на этом компьютере…', 'Checking the scope locally…')
      )
    );
    try {
      const x = await api('release_check', {
        project_id: p.id,
        ...(volume.value ? {volume: volume.value} : {}),
      });
      if (latest !== seq) return;
      const data = x.readiness || x.report || x,
        alerts = [...(data.blockers || []), ...(data.warnings || [])];
      report.replaceChildren(
        alerts.length
          ? div(
              'stack tight',
              alerts.map((y) =>
                div(
                  'list-row',
                  span('list-content', releaseMessage(y.code)),
                  y.count >= 0 && span('chip', fmt(y.count))
                )
              )
            )
          : notice(
              T(
                'Дополнительных предупреждений для этого раздела нет.',
                'No additional warnings for this scope.'
              ),
              'good'
            )
      );
    } catch {
      if (latest === seq)
        report.replaceChildren(
          h(
            'p',
            {class: 'tiny'},
            T(
              'Подробная проверка не завершилась. Состав экспорта рассчитан по открытой книге.',
              'Detailed check is unavailable. The export scope is calculated from this open book.'
            )
          )
        );
    }
  };
  volume.addEventListener('change', () => {
    changes();
    check();
  });
  approve.n.addEventListener('change', changes);
  name.addEventListener('change', changes);
  d = dlg(
    T('Экспорт рукописи', 'Export manuscript'),
    div(
      'stack',
      div(
        'export-fields',
        field(T('Формат файла', 'File format'), name),
        modeHint,
        div(
          'field-row',
          field(T('Раздел', 'Scope'), volume),
          field(T('Язык заголовков', 'Heading language'), lang)
        ),
        approve.el,
        coverOption.el
      ),
      div(
        'export-preview',
        span('labelcap', T('Что войдёт в файл', 'What goes into the file')),
        computed
      ),
      details(T('Проверка готовности книги', 'Book readiness check'), report),
      h(
        'p',
        {class: 'note'},
        T(
          'Файл создаётся локально и не меняет книгу. Для переноса проекта используйте резервную копию.',
          'The file is created locally without changing the book. Use a backup to transfer the project.'
        )
      )
    ),
    {
      lg: true,
      ok: T('Скачать файл', 'Download file'),
      onidle: changes,
      save: async () => {
        if (!ready) throw Error(T('Нет текста для экспорта.', 'There is no prose to export.'));
        S.exportFormat = name.value;
        await downloadTicket(
          await api('export_project', {
            project_id: p.id,
            format: name.value,
            language: lang.value,
            ...(volume.value ? {volume: volume.value} : {}),
            approved_only: approve.n.checked,
            include_cover: !coverOption.el.hidden && coverOption.n.checked,
          })
        );
      },
    }
  );
  changes();
  check();
  return d;
}

const coverPalettes = [
  ['#24393a','#486765','#e9c790','#fcf0d7'], ['#462836','#804e50','#e4bc88','#fff0df'],
  ['#242c48','#4f5c80','#d5b9a2','#f3e7d6'], ['#47372c','#84684d','#dfbc84','#fff2dd'],
  ['#26343b','#52748a','#c8d3c8','#f2f4e4'], ['#403343','#745674','#deb9b2','#f7eee2'],
  ['#383b29','#707447','#e1cb93','#faf1cb'], ['#3b2927','#8d543c','#efbe8f','#fff0d9'],
];
function coverStyle(p) {
  let n = 0x811c9dc5;
  for (const c of String(p.id || p.title || 'folio'))
    n = Math.imul(n ^ c.codePointAt(0), 0x01000193);
  n >>>= 0;
  const words = [(p.title || ''),(p.idea || '').slice(0,200),p.genre || ''].join(' ').toLocaleLowerCase();
  const theme = /мор[еяю]|пристан|отлив|затон|river|sea\b|coast|tide|harbou?r/u.test(words) ? 0
    : /зв[её]зд|космос|планет|звездол|orbit|stars?\b|cosmos|planet/u.test(words) ? 1
    : /лес\b|сад\b|горы|гор[ауы]|долин|forest|garden|mountain|valley/u.test(words) ? 2
    : /архив|письм|дело |музе|bibliot|letter|archive|mystery|library/u.test(words) ? 3
    : n % 4;
  return {theme, palette: coverPalettes[(n >>> 9) % coverPalettes.length]};
}
function coverMotif(theme) {
  const drawing = [
    [
      'M0 126Q25 103 53 130T108 130T161 129T216 123M0 142Q25 122 53 145T108 145T161 143T216 140M0 160Q25 140 53 162T108 162T161 160T216 157M0 178Q25 158 53 178T108 178T161 178T216 174M0 194Q25 176 53 194T108 194T161 192T216 190',
      'M15 215H200M38 228H178M59 241H157',
      vi('path',{d:'M75 116a33 33 0 0 1 66 0z',fill:'currentColor',opacity:'.76',stroke:'none'})
    ],
    [
      'M38 204C4 158 55 74 119 58c52-14 106 21 86 83-20 61-121 115-167 63Zm18-17c-32-37 11-95 61-111 40-12 81 10 66 49-18 50-94 95-127 62Z',
      'M38 204Q88 219 152 188T194 116M55 94l3-9 3 9 9 3-9 3-3 9-3-9-9-3zM166 201l2-7 2 7 7 2-7 2-2 7-2-7-7-2z',
      vi('circle',{cx:117,cy:134,r:37,fill:'currentColor',opacity:'.69',stroke:'none'})
    ],
    [
      'm0 185 50-73 26 36 42-69 98 106M15 210h186M37 224h142M61 237h91',
      'm21 185 32-49 14 20m9 15 43-73 61 74m-79-20 17-28 25 33',
      vi('circle',{cx:161,cy:91,r:22,fill:'currentColor',opacity:'.75',stroke:'none'})
    ],
    [
      'M42 216V99l66-42 66 42v117z M54 206V107l54-35 54 35v99zM64 196h88M69 183h78M78 170h60',
      'M32 211h152M48 225h120M68 239h80M84 113l24-16 24 16-24 16z M108 129v25',
      vi('circle',{cx:108,cy:142,r:7,fill:'currentColor',opacity:'.72',stroke:'none'})
    ],
  ][theme];
  return vi('svg', {class:'cover-motif',viewBox:'0 0 216 300','aria-hidden':'true',fill:'none',
    stroke:'currentColor','stroke-width':'1.1','stroke-linecap':'round','stroke-linejoin':'round'},
    vi('path',{d:drawing[0],opacity:'.79'}), vi('path',{d:drawing[1],opacity:'.54'}), drawing[2]);
}

const pendingCovers = new Map(), coverCache = new Map(), coverQueue = [];
let coverInFlight = 0, coverLoader;
function trimCoverTargets() {
  for (const target of pendingCovers.keys()) if (!target.isConnected) {
    coverLoader?.unobserve(target);
    pendingCovers.delete(target);
  }
  loadVisibleCovers();
}
function coverKey(p) {
  const c = p.cover;
  if (c?.kind !== 'custom' || !/^image\/(?:png|jpeg)$/.test(c.mime || '')) return '';
  return p.id + ':' + (c.sha256 || c.hash || c.filename || p.updated_at || '');
}
function rasterSource(mime, content) {
  if (!/^image\/(?:png|jpeg)$/.test(mime) || typeof content !== 'string' ||
      content.length > Math.ceil(5 * 1024 * 1024 / 3) * 4 ||
      !/^(?:[A-Za-z0-9+/]+={0,2})$/.test(content)) return '';
  return 'data:' + mime + ';base64,' + content;
}
function useCoverRaster(target, src) {
  if (!src || !target.isConnected) return;
  const image = h('img', {class:'cover-image', alt:'', decoding:'async'});
  image.addEventListener('load', () => {
    if (target.isConnected) {
      target.append(image);
      target.classList.add('has-upload');
    }
  }, {once:true});
  image.src = src;
}
function loadVisibleCovers() {
  if (document.hidden) return;
  while (coverInFlight < 2 && coverQueue.length) {
    const target = coverQueue.shift(), pending = pendingCovers.get(target);
    if (!pending || !target.isConnected) continue;
    const {book, key} = pending;
    const cached = coverCache.get(key);
    if (cached) {
      pendingCovers.delete(target);
      coverCache.delete(key);
      coverCache.set(key,cached);
      useCoverRaster(target,cached);
      continue;
    }
    coverInFlight++;
    api('get_cover',{project_id:book.id}).then((r) => {
      if (!r.cover || coverKey({...book,cover:r.cover}) !== key) return;
      const src = rasterSource(r.mime || r.cover.mime,r.content_b64);
      if (!src) return;
      coverCache.set(key,src);
      let bytes = 0;
      for (const value of coverCache.values()) bytes += value.length;
      while (coverCache.size > 12 || bytes > 11_000_000) {
        const first = coverCache.keys().next().value;
        bytes -= coverCache.get(first).length;
        coverCache.delete(first);
      }
      useCoverRaster(target,src);
    }).catch(() => {
    })
      .finally(() => {
        pendingCovers.delete(target);
        coverInFlight--;
        loadVisibleCovers();
      });
  }
}
function coverFace(book) {
  const {theme,palette} = coverStyle(book),
    title = book.title || T('Без названия','Untitled'),
    target = div('cover-face',
      coverMotif(theme),
      div('cover-imprint',icon('brand'),h('span',{},T('АВТОРСКОЕ ИЗДАНИЕ','AUTHOR’S EDITION'))),
      div('cover-lettering', h('strong',{}, title),
        book.author && span('cover-author', book.author)),
      span('cover-device','✦'));
  target.setAttribute('aria-hidden','true');
  target.style.setProperty('--binding',palette[0]);
  target.style.setProperty('--binding-light',palette[1]);
  target.style.setProperty('--cover-foil',palette[2]);
  target.style.setProperty('--cover-type',palette[3]);
  const key = coverKey(book);
  if (key) {
    pendingCovers.set(target,{book,key});
    if ('IntersectionObserver' in window) {
      coverLoader ||= new IntersectionObserver(async (entries) => {
        for (const e of entries) if(e.isIntersecting) {
          coverLoader.unobserve(e.target);
          coverQueue.push(e.target);
        }
        loadVisibleCovers();
      }, {rootMargin:'110px 0px'});
      coverLoader.observe(target);
    } else coverQueue.push(target);
  }
  return target;
}
document.addEventListener('visibilitychange', loadVisibleCovers);

function shelfBook(book) {
  const edit = btn(T('Обложка: ', 'Cover: ') + book.title, () => coverDlg(book), {
    icon: 'camera', iconOnly: true, class: 'cover-edit',
  });
  edit.dataset.focusKey = 'cover-' + book.id;
  const p = h('button', {class:'bookcard',type:'button','aria-label':book.title,
    'data-focus-key':'book-' + book.id,'data-project-id':book.id,
    onclick:ui(() => openBook(book.id))},
  coverFace(book),
  span('shelf-booktext',
    h('strong',{},book.title),
    book.author && span('shelf-author', book.author),
    span('shelf-meta',
      book.error
        ? T('Требуется восстановление','Recovery needed')
        : T('Сцен: ', 'Scenes: ') + fmt(book.scene_count ?? 0),
      !book.error && book.updated_at && span('shelf-date',locDate(book.updated_at))
    )));
  return h('article',{class:'shelf-item'},p,!book.error && edit);
}

async function coverDlg(book = S.p) {
  if (!book) return;
  const current = overlayTicket();
  if (book.id === S.p?.id) await flush();
  if (!current()) return;
  const p = (await api('open_project',{id:book.id})).project;
  if (!current()) return;
  const choose = inp('',{type:'file',accept:'image/png,image/jpeg,.png,.jpg,.jpeg',required:true,class:'file-input'}),
    chosen = h('p',{class:'small',role:'status'}),
    openHere = S.p?.id === p.id;
  choose.addEventListener('change',() => {
    const f = choose.files[0];
    chosen.textContent = f ? f.name + ' · ' + fmt(Math.ceil(f.size/1024)) + T(' КБ',' KB') : '';
  });
  const sync = (r) => {
    if (openHere && S.p?.id === p.id) replaceProject(r.project);
    else upList(r.project);
    draw();
  };
  let d;
  d = dlg(T('Обложка книги', 'Book cover'), div('cover-editor',
    coverFace(p),
    div('stack',
      h('strong',{},p.title),
      notice(T(
        'Обложка используется на книжной полке этого компьютера. Без файла студия оформит её автоматически.',
        'This cover appears on the bookshelf on this computer. Without a file, the studio designs it automatically.')),
      field(T('Файл обложки','Cover image file'),choose,
        T('PNG или JPEG, до 5 МБ и 16 мегапикселей. Лучше выбрать вертикальное изображение.',
          'PNG or JPEG, up to 5 MB and 16 megapixels. A portrait image works best.')),
      chosen
    )), {
    ok:T('Загрузить обложку','Upload cover'),
    extras:coverKey(p) ? [btn(
      T('Вернуть стандартную','Restore generated cover'),
      () => confirmIt(T('Убрать свою обложку?', 'Remove your custom cover?'),
        T('Изображение на полке сменится стандартным. Исходный файл и рукопись не изменятся.',
          'The shelf returns to a generated design. Neither the source file nor the manuscript changes.'),
        T('Убрать обложку','Remove cover'), async () => {
          sync(await api('remove_cover',{project_id:p.id,expected_revision:p.revision}));
          d.close();
        }), {icon:'refresh'})] : [],
    save: async () => {
      const file = choose.files[0];
      if (!file || file.size > 5 * 1024 * 1024) throw Error(T(
        'Выберите изображение не больше 5 МБ.', 'Choose an image no larger than 5 MB.'));
      const bytes = new Uint8Array(await file.slice(0,8).arrayBuffer());
      const mime = bytes.length===8 && [137,80,78,71,13,10,26,10].every((v,i)=>bytes[i]===v)
        ? 'image/png' : bytes.length>=3&&bytes[0]===255&&bytes[1]===216&&bytes[2]===255
          ? 'image/jpeg' : '';
      if (!mime) throw Error(T('Поддерживаются только файлы PNG и JPEG.', 'Only PNG and JPEG files are supported.'));
      const b64 = await new Promise((resolve,reject) => {
        const loader = new FileReader();
        loader.onload = () => resolve(String(loader.result).split(',')[1] || '');
        loader.onerror = () => reject(Error(T('Не удалось прочитать файл.','Could not read the file.')));
        loader.readAsDataURL(file);
      });
      sync(await api('save_cover',{project_id:p.id,filename:file.name,mime,
        content_b64:b64,expected_revision:p.revision}));
      note(T('Обложка обновлена.','Cover updated.'));
    },
  });
  return d;
}
