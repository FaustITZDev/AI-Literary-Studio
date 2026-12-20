'use strict';
function tabs(items, key, active, apply) {
  return div(
    'tabbar',
    items.map(([id, label], i) =>
      h(
        'button',
        {
          type: 'button',
          'data-workspace-tab': key + '-' + id,
          class: active === id ? 'on' : '',
          'aria-pressed': String(active === id),
          onclick: ui(async () => {
            if (apply) await apply(id);
            else {
              S[key] = id;
              draw();
            }
            document
              .querySelector('[data-workspace-tab="' + key + '-' + id + '"]')
              ?.focus({preventScroll: true});
          }),
          onkeydown: (e) => {
            const delta = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
            if (delta) {
              e.preventDefault();
              const k = (i + delta + items.length) % items.length;
              e.currentTarget.parentElement.children[k]?.focus();
            }
          },
        },
        label
      )
    )
  );
}
const metric = (label, v) => div('card', span('labelcap', label), div('stats', v));
async function moveScene(id, status, before = null, approved = false) {
  await flush();
  const p = S.p,
    s = scenes().find((x) => x.id === id);
  if (!s || !keysStatus.includes(status)) return;
  if (status === 'final' && s.status !== 'final' && !approved) {
    if (!wc(s.text))
      throw Error(
        T('Пустую сцену нельзя отметить чистовиком.', 'An empty scene cannot be marked Final.')
      );
    return confirmIt(
      T('Отметить сцену чистовиком?', 'Mark this scene final?'),
      T(
        'Эта редакция войдёт в экспорт чистовиков. ',
        'This revision will be included in final-only exports. '
      ) + s.title,
      T('Отметить чистовиком', 'Mark final'),
      () => moveScene(id, status, before, true)
    );
  }
  if (s.status !== status) {
    const r = await api('save_scene', {
      project_id: p.id,
      scene_id: id,
      title: s.title,
      text: s.text,
      expected_revision: s.revision,
      base_hash: s.hash,
      status,
      ...(approved ? {approve_revision: true} : {}),
    });
    replaceProject(r.project);
  }
  if (
    before &&
    before !== id &&
    scenes().some((x) => x.id === before && x.volume === s.volume && x.chapter === s.chapter)
  ) {
    const order = scenes()
        .map((x) => x.id)
        .filter((k) => k !== id),
      to = order.indexOf(before);
    if (to >= 0) {
      order.splice(to, 0, id);
      const r = await api('reorder_scenes', {project_id: p.id, order, expected_revision: S.p.revision});
      replaceProject(r.project);
    }
  }
  S.draft = null;
  draw();
}
function boardPage() {
  const p = S.p;
  if (!p) return libraryPage();
  const controls = tabs(
    [
      ['board', T('Карточки', 'Cards')],
      ['pacing', T('Ритм книги', 'Pacing')],
      ['sequence', T('Порядок', 'Sequence')],
    ],
    'boardTab',
    S.boardTab
  );
  const makeCard = (s) =>
    h(
      'article',
      {
        class: 'boardcard',
        draggable: true,
        'data-color': s.color,
        ondragstart: (e) => {
          e.dataTransfer.effectAllowed = 'move';
          e.dataTransfer.setData('application/x-studio-scene', s.id);
        },
        ondragover: (e) => {
          if (e.dataTransfer.types.includes('application/x-studio-scene')) e.preventDefault();
        },
        ondrop: ui(async (e) => {
          const id = e.dataTransfer.getData('application/x-studio-scene');
          if (!id) return;
          e.preventDefault();
          e.stopPropagation();
          e.currentTarget.closest('.lane')?.classList.remove('over');
          await moveScene(id, s.status, s.id);
        }),
      },
      span('tiny', labelPart('volume', s.volume) + ' · ' + labelPart('chapter', s.chapter)),
      h('h3', {}, h('button', {class: 'textbutton', onclick: ui(() => chooseScene(s.id))}, s.title)),
      s.plotline && span('tag', s.plotline),
      div(
        'spaced',
        span('tiny', wordCount(wc(s.text))),
        btn(T('Изменить карточку', 'Edit card'), () => sceneDlg(s), {icon: 'edit', iconOnly: true})
      ),
      select(
        keysStatus.map((v) => [v, stat(v)]),
        s.status,
        (v) => moveScene(s.id, v),
        {'aria-label': T('Переместить: ', 'Move: ') + s.title}
      )
    );
  const lanes = () =>
    div(
      'board',
      keysStatus.map((k) =>
        h(
          'section',
          {
            class: 'lane',
            ondragover: (e) => {
              if (e.dataTransfer.types.includes('application/x-studio-scene')) {
                e.preventDefault();
                e.currentTarget.classList.add('over');
              }
            },
            ondragleave: (e) => {
              if (!e.currentTarget.contains(e.relatedTarget)) e.currentTarget.classList.remove('over');
            },
            ondrop: ui(async (e) => {
              const id = e.dataTransfer.getData('application/x-studio-scene');
              if (!id) return;
              e.preventDefault();
              e.currentTarget.classList.remove('over');
              await moveScene(id, k);
            }),
          },
          div(
            'lane-head',
            badge(k),
            span('tiny', String(scenes().filter((s) => s.status === k).length))
          ),
          scenes()
            .filter((s) => s.status === k)
            .map(makeCard)
        )
      )
    );
  return div(
    '',
    head(
      T('Архитектура книги', 'Book architecture'),
      t('board'),
      T(
        'Расставьте сцены и проследите, как меняется рукопись.',
        'Arrange scenes and see how your manuscript takes shape.'
      ),
      btn(t('newScene'), () => sceneDlg(), {icon: 'plus', class: 'primary'})
    ),
    controls,
    S.boardTab === 'pacing'
      ? pacingView()
      : S.boardTab === 'sequence'
        ? sequenceView()
        : div(
            'stack',
            lanes(),
            h(
              'p',
              {class: 'note'},
              T(
                'Перетащите карточку в другую колонку, чтобы сменить статус, или на сцену той же главы, чтобы изменить порядок. Клавиатурой: список статусов, вкладка «Порядок» или план книги.',
                'Drop in another column to change status, or on another scene in the same chapter to reorder. For keyboard access, use the card status menu, Sequence tab or Book Plan.'
              )
            )
          )
  );
}
function sequenceView() {
  const all = scenes();
  const same = (a, b) => a && b && a.volume === b.volume && a.chapter === b.chapter;
  const bump = async (i, n) => {
    let a = all.map((x) => x.id);
    [a[i], a[i + n]] = [a[i + n], a[i]];
    const r = await api('reorder_scenes', {
      project_id: S.p.id,
      order: a,
      expected_revision: S.p.revision,
    });
    replaceProject(r.project);
    draw();
  };
  return div(
    'panel',
    ph(
      T('Порядок сцен в рукописи', 'Manuscript order'),
      T(
        'Меняйте порядок внутри главы. Для перестановки самих глав или томов откройте план книги.',
        'Reorder scenes within a chapter. To reorder chapters or volumes, open the book plan.'
      )
    ),
    all.map((s, i) =>
      div(
        'list-row',
        span('knum', i + 1),
        div(
          'list-content',
          h('strong', {}, s.title),
          div('tiny', labelPart('volume', s.volume) + ' · ' + labelPart('chapter', s.chapter))
        ),
        btn(T('Выше', 'Move up'), () => bump(i, -1), {
          icon: 'up',
          iconOnly: true,
          disabled: !same(s, all[i - 1]),
        }),
        btn(T('Ниже', 'Move down'), () => bump(i, 1), {
          icon: 'bottom',
          iconOnly: true,
          disabled: !same(s, all[i + 1]),
        })
      )
    )
  );
}
function pacingView() {
  const all = scenes(),
    data = new Map();
  let total = 0;
  for (const s of all) {
    const key = labelPart('volume', s.volume) + ' · ' + labelPart('chapter', s.chapter);
    if (!data.has(key)) data.set(key, {name: key, w: 0, d: 0, ten: 0, n: 0});
    let x = data.get(key),
      n = wc(s.text);
    x.w += n;
    total += n;
    x.d += String(s.text || '')
      .split('\n')
      .filter((l) => /^\s*[—–«"“]/.test(l))
      .reduce((a, l) => a + wc(l), 0);
    x.ten += Number(s.tension) || 0;
    x.n++;
  }
  const a = [...data.values()];
  const grp = vi('svg', {
    viewBox: '0 0 760 178',
    class: 'plot',
    role: 'img',
    'aria-label': T(
      'Кривая среднего напряжения по главам. Точные значения в таблице ниже.',
      'Average chapter tension curve. Exact values are in the table below.'
    ),
  });
  for (const v of [0, 5, 10]) {
    const y = 144 - v * 11;
    grp.append(
      vi('line', {x1: 42, y1: y, x2: 726, y2: y, stroke: '#d7cec4', 'stroke-dasharray': '4 5'}),
      vi('text', {x: 32, y: y + 4, 'text-anchor': 'end', fill: '#635d58', 'font-size': 11}, String(v))
    );
  }
  const pts = a.map((x, i) => [
    a.length === 1 ? 384 : 44 + (i * 677) / (a.length - 1),
    144 - (x.ten / x.n) * 11,
  ]);
  if (pts.length > 1)
    grp.append(
      vi('polyline', {
        points: pts.map((p) => p.join(',')).join(' '),
        fill: 'none',
        stroke: '#783b55',
        'stroke-width': 3,
      })
    );
  pts.forEach(([x, y], i) =>
    grp.append(vi('circle', {cx: x, cy: y, r: 3.5, fill: '#783b55'}, vi('title', {}, a[i].name)))
  );
  return div(
    'stack',
    div(
      'stats-grid',
      metric(T('Всего слов', 'Words'), fmt(total)),
      metric(T('Томов', 'Volumes'), new Set(all.map((s) => s.volume)).size),
      metric(T('Глав', 'Chapters'), a.length),
      metric(T('Чистовиков', 'Final scenes'), all.filter((s) => s.status === 'final').length)
    ),
    div(
      'panel',
      ph(
        T('Кривая напряжения', 'Tension curve'),
        T(
          'Среднее авторских оценок 0–10 в каждой главе. Укажите оценку в карточке сцены.',
          'Average author ratings, 0–10 per chapter. Set tension in each scene’s details.'
        )
      ),
      grp,
      div(
        'tablewrap',
        h(
          'table',
          {},
          h(
            'thead',
            {},
            h(
              'tr',
              {},
              [t('chapter'), t('words'), T('Диалог¹', 'Dialogue¹'), T('Напряжение', 'Tension')].map(
                (v) => h('th', {}, v)
              )
            )
          ),
          h(
            'tbody',
            {},
            a.map((x) =>
              h(
                'tr',
                {},
                h('td', {}, x.name),
                h('td', {}, fmt(x.w)),
                h('td', {}, Math.round((100 * x.d) / (x.w || 1)) + '%'),
                h('td', {}, (x.ten / x.n).toFixed(1))
              )
            )
          )
        )
      ),
      h(
        'p',
        {class: 'note'},
        T(
          '¹ Доля слов в строках, начинающихся со знака диалога. Это ориентир, а не оценка качества.',
          '¹ Share of words on lines beginning with a dialogue mark; a guide, not a quality score.'
        )
      )
    )
  );
}
const docTabs = () => [
  ['canon', t('canon')],
  ['knowledge', T('Кто что знает', 'Knowledge')],
  ['threads', T('Нити сюжета', 'Plot threads')],
  ['glossary', T('Словарь', 'Glossary')],
  ['relationships', T('Связи', 'Relationships')],
  ['notes', t('notes')],
  ['worldnotes', T('Описание мира', 'World notes')],
  ['voice', T('Голос автора', 'Voice profile')],
];
const canonType = () => [
  ['fact', T('Факт', 'Fact')],
  ['character', T('Персонаж', 'Character')],
  ['place', T('Место', 'Place')],
  ['event', T('Событие', 'Event')],
  ['world', T('Правило мира', 'World rule')],
];
const threadTypes = () => [
  ['open', T('Открыта', 'Open')],
  ['resolved', T('Завершена', 'Resolved')],
  ['abandoned', T('Оставлена', 'Shelved')],
];
const nameFor = (id) => scenes().find((x) => x.id === id)?.title || '';
function recordDesc(key, r) {
  switch (key) {
    case 'canon':
      return {
        title: r.title,
        body: r.body,
        detail: new Map(canonType()).get(r.kind) || r.kind,
        state: r.status,
      };
    case 'knowledge':
      return {
        title: r.character || r.title,
        body: r.fact || r.body,
        detail: [
          r.scene_id ? T('С: ', 'From: ') + nameFor(r.scene_id) : '',
          r.until_scene_id ? T('До: ', 'Until: ') + nameFor(r.until_scene_id) : '',
        ]
          .filter(Boolean)
          .join(' · '),
      };
    case 'threads':
      return {
        title: r.title,
        body: r.body || r.setup,
        detail: [
          r.scene_id ? T('Завязка: ', 'Setup: ') + nameFor(r.scene_id) : '',
          r.due_scene_id ? T('Срок: ', 'Due: ') + nameFor(r.due_scene_id) : '',
          r.payoff_scene_id ? T('Развязка: ', 'Payoff: ') + nameFor(r.payoff_scene_id) : '',
        ]
          .filter(Boolean)
          .join(' · '),
        state: new Map(threadTypes()).get(r.status) || r.status,
      };
    case 'glossary':
      return {
        title: r.term || r.title,
        body: r.definition || r.body,
        detail: Array.isArray(r.forms) ? r.forms.join(', ') : r.forms,
      };
    case 'relationships':
      return {
        title: (r.source || r.from) + ' → ' + (r.target || r.to),
        body: r.relation || r.label,
        detail: nameFor(r.scene_id),
      };
    default:
      return {title: '', body: ''};
  }
}
function recordForm(key, r = {}) {
  const base = S.p,
    rev = base.revision,
    fields = {},
    body = div('stack');
  const simple = (k, label, value = '', mult = false, req = false) => {
    const n = mult
      ? area(r[k] ?? value, {rows: 4, required: req, maxlength: 40000})
      : inp(r[k] ?? value, {required: req, maxlength: 400});
    fields[k] = n;
    return field(label, n);
  };
  const sel = (k, label, opt, def) => {
    const n = select(opt, r[k] ?? def);
    fields[k] = n;
    return field(label, n);
  };
  const selScene = (k, label) => sel(k, label, sOptions(T('Не указана', 'Not set')), '');
  if (key === 'canon')
    body.append(
      simple('title', t('title'), '', false, true),
      div(
        'field-row',
        sel('kind', T('Тип карточки', 'Card type'), canonType(), 'fact'),
        sel(
          'status',
          t('status'),
          keysCanon.map((x) => [x, stat(x)]),
          'draft'
        )
      ),
      simple('body', T('Что верно в мире книги?', 'What is true in this world?'), '', true, true)
    );
  if (key === 'knowledge')
    body.append(
      simple('character', T('Персонаж', 'Character'), '', false, true),
      simple('fact', T('Что знает этот персонаж?', 'What does this character know?'), '', true, true),
      div(
        'field-row',
        selScene('scene_id', T('Узнаёт в сцене', 'Learns in scene')),
        selScene('until_scene_id', T('До сцены (необязательно)', 'Until scene (optional)'))
      )
    );
  if (key === 'threads')
    body.append(
      simple('title', t('title'), '', false, true),
      simple('body', T('Обещание читателю / развязка', 'Promise to the reader / payoff'), '', true),
      sel('status', t('status'), threadTypes(), 'open'),
      selScene('scene_id', T('Сцена завязки', 'Setup scene')),
      div(
        'field-row',
        selScene('due_scene_id', T('Ожидаемая развязка', 'Payoff due by')),
        selScene('payoff_scene_id', T('Фактическая развязка', 'Actual payoff'))
      )
    );
  if (key === 'glossary')
    body.append(
      simple('term', T('Термин', 'Term'), '', false, true),
      simple('definition', T('Значение / употребление', 'Definition / usage'), '', true, true),
      field(
        T('Формы через запятую', 'Forms, comma-separated'),
        (fields.forms = inp(Array.isArray(r.forms) ? r.forms.join(', ') : r.forms || ''))
      )
    );
  if (key === 'relationships')
    body.append(
      div(
        'field-row',
        simple('source', T('От кого / чего', 'From'), '', false, true),
        simple('target', T('К кому / чему', 'To'), '', false, true)
      ),
      simple('relation', T('Характер связи', 'Relationship'), '', false, true),
      selScene('scene_id', T('Установлена в сцене', 'Established in scene'))
    );
  const title = new Map(docTabs()).get(key);
  let d;
  d = dlg((r.id ? t('edit') : t('add')) + ' · ' + title, body, {
    save: async () => {
      const v = {...r};
      for (const [k, n] of Object.entries(fields))
        v[k] =
          k === 'forms'
            ? n.value
                .split(',')
                .map((s) => s.trim())
                .filter(Boolean)
            : n.value.trim();
      if (key === 'knowledge' && v.scene_id && v.until_scene_id) {
        const from = scenes().findIndex((s) => s.id === v.scene_id),
          to = scenes().findIndex((s) => s.id === v.until_scene_id);
        if (to < from)
          throw Error(
            T(
              'Конечная сцена не может предшествовать начальной.',
              'The end scene cannot precede the beginning.'
            )
          );
      }
      const data = r.id
        ? (base[key] || []).map((x) => (x.id === r.id ? v : x))
        : [...(base[key] || []), v];
      await saveMeta({[key]: data}, rev);
      draw();
    },
    extras: r.id
      ? [
          btn(
            t('remove'),
            () =>
              confirmIt(
                T('Удалить запись?', 'Delete record?'),
                T(
                  'Запись удалится из текущей версии книги.',
                  'This record will be removed from this version of the book.'
                ),
                t('remove'),
                async () => {
                  await saveMeta({[key]: (base[key] || []).filter((x) => x.id !== r.id)}, rev);
                  d.close();
                  draw();
                }
              ),
            {icon: 'trash', class: 'danger'}
          ),
        ]
      : [],
  });
  return d;
}
function graphView(rs) {
  const links = rs.map((r) => [r.source || r.from, r.target || r.to, r]).filter((x) => x[0] && x[1]),
    names = [...new Set(links.flatMap((x) => x.slice(0, 2)))].slice(0, 36);
  if (!names.length) return null;
  const p = new Map(
    names.map((x, i) => {
      const a = (i * 2 * Math.PI) / names.length - Math.PI / 2;
      return [x, [360 + 246 * Math.cos(a), 147 + 100 * Math.sin(a)]];
    })
  );
  let svg = vi('svg', {
    viewBox: '0 0 720 300',
    class: 'plot',
    role: 'group',
    'aria-label': T(
      'Карта связей. Те же записи доступны ниже.',
      'Relationship map. The same records are listed below.'
    ),
  });
  links.forEach(([a, b, r]) => {
    if (!p.has(a) || !p.has(b)) return;
    const [x, y] = p.get(a),
      [x2, y2] = p.get(b);
    svg.append(
      vi(
        'line',
        {x1: x, y1: y, x2: x2, y2, stroke: '#bea5ad', 'stroke-width': 1.8},
        vi('title', {}, r.relation || r.label || '')
      )
    );
  });
  names.forEach((name, i) => {
    const [x, y] = p.get(name),
      g = vi(
        'g',
        {class: 'graphbtn', role: 'button', tabindex: '0', 'aria-label': name},
        vi('circle', {
          cx: x,
          cy: y,
          r: 9,
          fill: ['#78445b', '#537263', '#8d744f', '#616784'][i % 4],
          stroke: '#fff8eb',
          'stroke-width': 2,
        }),
        vi('text', {x, y: y + 25, 'text-anchor': 'middle', fill: '#372d33'}, compact(name, 20)),
        vi('title', {}, name)
      );
    const action = () =>
      dlg(
        name,
        div(
          'stack',
          links
            .filter((q) => q[0] === name || q[1] === name)
            .map(([a, b, r]) =>
              div('card', h('strong', {}, a + ' → ' + b), h('p', {}, r.relation || r.label))
            )
        )
      );
    g.addEventListener('click', action);
    g.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        action();
      }
    });
    svg.append(g);
  });
  return div(
    'stack',
    svg,
    names.length >= 36 &&
      span(
        'note',
        T(
          'На карте показаны первые 36 узлов. Полный список ниже.',
          'The map displays the first 36 nodes. Use the complete list below.'
        )
      )
  );
}
function safeNote(value) {
  const inline = (s) =>
    s
      .split(/(\*\*[^*\n]+\*\*)/g)
      .map((v) => (v.startsWith('**') && v.endsWith('**') ? h('strong', {}, v.slice(2, -2)) : v));
  return div(
    'prose ruled-note',
    ...String(value)
      .split(/\n\s*\n/)
      .filter(Boolean)
      .map((block) => {
        if (/^#{1,4}\s+[^\n]+$/.test(block))
          return h('h3', {}, ...inline(block.replace(/^#{1,4}\s+/, '')));
        const l = block.split('\n');
        if (l.every((x) => /^\s*[-*]\s+/.test(x)))
          return h(
            'ul',
            {},
            l.map((x) => h('li', {}, ...inline(x.replace(/^\s*[-*]\s+/, ''))))
          );
        if (l.every((x) => /^\s*\d+[.)]\s+/.test(x)))
          return h(
            'ol',
            {},
            l.map((x) => h('li', {}, ...inline(x.replace(/^\s*\d+[.)]\s+/, ''))))
          );
        return h('p', {}, ...inline(block));
      })
  );
}
function biblePage() {
  if (!S.p) return libraryPage();
  const p = S.p,
    key = S.drawer || 'canon',
    cur = new Map(docTabs()).get(key);
  let inner;
  if (['notes', 'worldnotes', 'voice'].includes(key)) {
    const voice = key === 'voice',
      world = key === 'worldnotes',
      key0 = voice ? 'style_profile' : world ? 'bible' : 'notes',
      value = p[key0] || '';
    inner = div(
      'panel',
      ph(
        voice
          ? T('Профиль авторского голоса', 'Author voice profile')
          : world
            ? T('Описание мира книги', 'World reference')
            : T('Рабочая тетрадь', 'Project notebook'),
        voice
          ? T(
              'Профиль доступен модели. Необработанный образец не отправляется провайдеру.',
              'This profile is available in model context. The raw sample is not sent to a provider.'
            )
          : world
            ? T(
                'Правила мира и фон, доступные в инспекторе контекста.',
                'World rules and background for context inspection.'
              )
            : T(
                'Конспекты, вопросы и принятые заметки наставника.',
                'Outline fragments, questions and accepted mentor notes.'
              ),
        div(
          'actions',
          voice && btn(T('Исследовать образец', 'Analyze a sample'), styleSample, {icon: 'chart'}),
          btn(
            t('edit'),
            () => {
              const a = area(value, {rows: 12, autofocus: true});
              return dlg(cur, field(cur, a), {
                lg: true,
                save: async () => {
                  await saveMeta({[key0]: a.value}, p.revision);
                  draw();
                },
              });
            },
            {icon: 'edit'}
          )
        )
      ),
      value ? safeNote(value) : h('p', {class: 'note'}, T('Пока нет записей.', 'No entries yet.'))
    );
    if (key === 'notes' && (p.summaries || []).length)
      inner.append(
        details(
          T('Утверждённые сводки', 'Approved summaries'),
          ...p.summaries.map((x) =>
            div(
              'card',
              h('strong', {}, nameFor(x.scene_id)),
              div(
                'pre',
                typeof x === 'string' ? x : [x.macro, x.meso, x.text].filter(Boolean).join('\n\n')
              )
            )
          )
        )
      );
  } else {
    const records = p[key] || [],
      idx = new Map(scenes().map((v, i) => [v.id, i])),
      lastFinal = scenes().findLastIndex((s) => s.status === 'final');
    inner = div(
      'stack',
      key === 'relationships' && graphView(records),
      div(
        'panel',
        ph(
          cur,
          T('Записи хранятся в этой книге.', 'These records are stored in this book.'),
          btn(t('add'), () => recordForm(key), {icon: 'plus', class: 'primary'})
        ),
        records.length
          ? records.map((r) => {
              const x = recordDesc(key, r),
                late =
                  key === 'threads' &&
                  r.status === 'open' &&
                  r.due_scene_id &&
                  idx.has(r.due_scene_id) &&
                  idx.get(r.due_scene_id) <= lastFinal &&
                  !r.payoff_scene_id;
              return div(
                'list-row',
                div(
                  'list-content wrap',
                  div(
                    'chiprow',
                    x.detail && span('tiny', x.detail),
                    x.state && badge(x.state),
                    late && span('chip cloud', T('Проверить срок', 'Check payoff'))
                  ),
                  h('h3', {}, x.title),
                  h('p', {class: 'small'}, compact(x.body, 250))
                ),
                btn(T('Открыть запись', 'Open record'), () => recordForm(key, r), {
                  icon: 'edit',
                  iconOnly: true,
                })
              );
            })
          : guidance(
              T('Первая запись ещё впереди', 'Room for the first entry'),
              T(
                'Добавляйте только те детали, которые помогают писать следующую сцену.',
                'Record details that help you write the next scene.'
              )
            )
      )
    );
  }
  return div(
    '',
    head(
      T('Память книги', 'Book memory'),
      t('bible'),
      T(
        'То, что автор решил сохранить: факты, знания, обещания и голос книги.',
        'The facts, knowledge, promises and voice that you choose to keep.'
      ),
      btn(T('Поиск по книге', 'Search book'), searchDlg, {icon: 'search'})
    ),
    tabs(docTabs(), 'drawer', key),
    inner
  );
}
function searchDlg() {
  const q = inp('', {required: true, autofocus: true, type: 'search'}),
    md = select(
      [
        ['lexical', T('По словам', 'Keyword search')],
        ['semantic', T('Локальное смысловое сходство', 'Local similarity search')],
      ],
      'lexical'
    ),
    res = div('stack');
  let d;
  const search = async () => {
    if (!q.value.trim()) return false;
    const r = await api('search', {project_id: S.p.id, query: q.value.trim(), mode: md.value});
    res.replaceChildren(
      h('strong', {}, T('Найдено: ', 'Results: ') + r.results.length),
      ...r.results.map((x) => {
        const id = x.scene_id || String(x.id).replace(/^scene:/, '');
        return div(
          'card',
          h('strong', {}, x.title || x.id),
          h('p', {class: 'small'}, compact(x.text || x.snippet, 260)),
          scenes().some((s) => s.id === id) &&
            btn(
              t('open'),
              async () => {
                d.close();
                await chooseScene(id);
              },
              {class: 'slim quiet'}
            )
        );
      })
    );
    return false;
  };
  d = dlg(
    T('Поиск по книге', 'Search book'),
    div(
      'stack',
      field(T('Слова или фраза', 'Words or phrase'), q),
      field(T('Способ поиска', 'Search mode'), md),
      res
    ),
    {lg: true, ok: T('Найти', 'Search'), save: search}
  );
  return d;
}
function styleSample() {
  const sample = area('', {
      rows: 6,
      placeholder: T(
        'Вставьте свой образец: не менее 15 слов.',
        'Paste your own sample of at least 15 words.'
      ),
    }),
    out = area('', {
      rows: 4,
      placeholder: T('Здесь появится редактируемый профиль.', 'An editable profile will appear here.'),
    }),
    p = S.p;
  return dlg(
    T('Локальный анализ голоса', 'Local voice analysis'),
    div(
      'stack',
      field(T('Образец', 'Sample'), sample),
      btn(
        T('Измерить ритм', 'Measure rhythm'),
        async () => {
          if (wc(sample.value) < 15)
            throw Error(T('Нужно не менее 15 слов.', 'At least 15 words are needed.'));
          const m = await api('style_dna', {project_id: p.id, text: sample.value, language: p.language});
          out.value = m.profile || m.metrics?.profile || m.result?.profile || '';
          if (!out.value) throw Error(T('Профиль не получен.', 'No profile returned.'));
        },
        {icon: 'chart'}
      ),
      field(T('Проверенный вами профиль', 'Your reviewed profile'), out)
    ),
    {
      ok: T('Применить к книге', 'Use for this book'),
      save: async () => {
        if (!out.value.trim())
          throw Error(
            T('Сначала получите или напишите профиль.', 'Analyze the sample or enter a profile first.')
          );
        await saveMeta({style_profile: out.value}, p.revision);
        draw();
      },
    }
  );
}
async function loadHistory() {
  if (!S.p) return;
  const r = await api('list_snapshots', {project_id: S.p.id});
  S.hist = r.snapshots || r.history || [];
}
function branchDlg(snapshot) {
  const title = inp(S.p.title + ' · ' + T('Другая версия', 'Alternative'), {
    required: true,
    maxlength: 400,
    autofocus: true,
  });
  return dlg(
    T('Создать ветвь книги', 'Branch this book'),
    div(
      'stack',
      notice(
        T(
          'Появится самостоятельная книга на полке. Исходная версия останется без изменений.',
          'This creates a separate book on your shelf. The original book stays unchanged.'
        )
      ),
      field(t('title'), title)
    ),
    {
      ok: t('create'),
      save: async () => {
        await flush();
        const r = await api('branch_project', {
          project_id: S.p.id,
          title: title.value.trim(),
          ...(snapshot ? {snapshot_id: snapshot.id} : {}),
        });
        enterBook(r.project);
        draw();
      },
    }
  );
}
function snapDlg() {
  const name = inp('', {
    required: true,
    maxlength: 400,
    autofocus: true,
    placeholder: T('Например: до смены рассказчика', 'For example: before changing the narrator'),
  });
  return dlg(
    T('Сохранить версию', 'Save a snapshot'),
    field(T('Название версии', 'Snapshot label'), name),
    {
      save: async () => {
        await flush();
        await api('snapshot_project', {project_id: S.p.id, label: name.value.trim()});
        await loadHistory();
        draw();
      },
    }
  );
}
function comparison(before, after, old = t('before'), neu = t('after')) {
  const show = (v) =>
    v == null || v === '' ? T('(пусто)', '(empty)') : typeof v === 'string' ? v : JSON.stringify(v);
  return div(
    'diff-grid',
    div('diff-col old', span('labelcap', old), div('diff-text', show(before))),
    div('diff-col new', span('labelcap', neu), div('diff-text', show(after)))
  );
}
async function compareSnap(s) {
  const r = await api('compare_snapshot', {project_id: S.p.id, snapshot_id: s.id}),
    rows = r.changes || [];
  return dlg(
    T('Текущая версия → снимок', 'Working version → snapshot'),
    div(
      'stack',
      notice(s.label),
      r.canon_changed && notice(T('Различаются записи канона.', 'Canon records also differ.')),
      r.notes_changed && notice(T('Различаются заметки книги.', 'Project notes also differ.')),
      rows.length
        ? rows.map((x) =>
            div(
              'card',
              h('strong', {}, x.title || nameFor(x.scene_id) || t('scene')),
              comparison(x.before, x.after)
            )
          )
        : h('p', {}, T('Различий в сценах нет.', 'No scene differences.'))
    ),
    {lg: true}
  );
}
function historyPage() {
  const all = S.hist || [];
  return div(
    '',
    head(
      T('Архив автора', 'Author archive'),
      T('История версий', 'Version history'),
      T('Пробуйте смелые изменения в отдельной ветви.', 'Try bolder changes in a separate branch.'),
      div(
        'actions',
        S.p.branch?.parent_id &&
          btn(T('Сравнить с оригиналом', 'Compare with original'), mergeBranchDlg, {icon: 'compare'}),
        btn(t('branch'), () => branchDlg(), {icon: 'branch'}),
        btn(T('Снимок', 'Snapshot'), snapDlg, {icon: 'camera', class: 'primary'})
      )
    ),
    div(
      'panel',
      ph(
        T('Снимки этой книги', 'Snapshots of this book'),
        T(
          'Восстановление меняет текущую рукопись. Ветка создаёт новую книгу, ничего не заменяя.',
          'Restoring replaces this working copy. A branch creates another book without replacing anything.'
        )
      ),
      all.length
        ? all.map((s) =>
            div(
              'list-row',
              div(
                'list-content',
                h('h3', {}, s.label || s.title),
                span(
                  'tiny',
                  locDate(s.created_at) + ' · ' + T('редакция ', 'revision ') + (s.revision ?? '')
                )
              ),
              div(
                'actions',
                btn(T('Сравнить', 'Compare'), () => compareSnap(s), {icon: 'compare', class: 'slim'}),
                btn(t('branch'), () => branchDlg(s), {icon: 'branch', class: 'slim'}),
                btn(
                  T('Восстановить', 'Restore'),
                  () =>
                    confirmIt(
                      T('Восстановить версию?', 'Restore this snapshot?'),
                      T(
                        'Рукопись и записи книги будут заменены содержимым снимка: ',
                        'The manuscript and records will be replaced by snapshot: '
                      ) + s.label,
                      T('Восстановить', 'Restore'),
                      async () => {
                        await flush();
                        const r = await api('restore_snapshot', {
                          project_id: S.p.id,
                          snapshot_id: s.id,
                          expected_revision: S.p.revision,
                        });
                        S.p = r.project;
                        S.sid = scenes()[0]?.id;
                        S.draft = null;
                        upList(S.p);
                        await loadHistory();
                        draw();
                      }
                    ),
                  {class: 'slim'}
                )
              )
            )
          )
        : guidance(
            T('Пока нет снимков', 'No snapshots yet'),
            T(
              'Сохраните версию прежде, чем менять замысел, порядок глав или развязку.',
              'Save a snapshot before changing the premise, chapter order or ending.'
            )
          )
    )
  );
}
async function mergeBranchDlg() {
  const branch = S.p,
    parentId = branch.branch?.parent_id;
  if (!parentId) return;
  await flush();
  const [{project: parent}, diff] = await Promise.all([
    api('open_project', {id: parentId}),
    api('compare_branch', {project_id: parentId, branch_id: branch.id}),
  ]);
  const ids = new Set(),
    rows = diff.changes || [];
  const items = rows.map((c) => {
    const check = tick(c.title, false, (yes) => {
      if (yes) ids.add(c.scene_id);
      else ids.delete(c.scene_id);
    });
    check.n.disabled = c.conflict || c.kind === 'remove';
    return div(
      'diff-row',
      h(
        'header',
        {},
        check.el,
        c.conflict && span('chip cloud', T('Оригинал тоже менялся', 'Original also changed')),
        c.kind === 'remove' && span('chip', T('Удаление вручную', 'Manual deletion'))
      ),
      comparison(c.before, c.after, T('Основа ветви', 'Branch base'), T('Ветвь', 'Branch'))
    );
  });
  return dlg(
    T('Слияние с оригиналом', 'Merge into original'),
    div(
      'stack',
      notice(
        T('Получатель: ', 'Destination: ') +
          parent.title +
          T(
            '. В оригинал переносятся только отмеченные сцены, без удаления. Конфликты и метаданные разбираются вручную.',
            '. Only selected scenes are merged; nothing is deleted. Conflicts and metadata changes require manual review.'
          )
      ),
      diff.canon_changed && notice(T('Канон ветви отличается.', 'Branch canon differs.')),
      diff.notes_changed && notice(T('Заметки ветви отличаются.', 'Branch notes differ.')),
      items.length
        ? items
        : notice(T('Сцены не отличаются от основы ветви.', 'No scenes differ from the branch base.'))
    ),
    {
      lg: true,
      ...(items.length
        ? {
            ok: T('Перенести выбранные сцены', 'Merge selected scenes'),
            save: async () => {
              if (!ids.size)
                throw Error(T('Выберите сцены без конфликтов.', 'Select conflict-free scenes.'));
              const r = await api('merge_branch', {
                project_id: parentId,
                branch_id: branch.id,
                scene_ids: [...ids],
              });
              enterBook(r.project);
              await openManuscript([...ids][0], false);
              note(
                T('Выбранные сцены перенесены в оригинал.', 'Selected scenes merged into the original.')
              );
            },
          }
        : {}),
    }
  );
}
