'use strict';
const fontSteps = [16, 18, 20, 22, 24, 26];
const lineHeights = {close:1.48,normal:1.76,loose:2};
const measures = {short:52,standard:68,wide:82};
const appearanceDefaults = {theme: 'paper', font_size: 18, inspector: 'scene'};
function normalAppearance(a = {}) {
  return {
    typeface: a?.typeface === 'sans' ? 'sans' : 'serif',
    leading: Object.hasOwn(lineHeights,a?.leading) ? a.leading : 'normal',
    measure: Object.hasOwn(measures,a?.measure) ? a.measure : 'standard',
    compact_nav: a?.compact_nav === true,
    motion: a?.motion === 'reduced' ? 'reduced' : 'auto',
    theme: ['paper', 'ink'].includes(a?.theme) ? a.theme : 'paper',
    font_size: fontSteps.includes(a?.font_size) ? a.font_size : 18,
    inspector: ['scene', 'outline', 'proof'].includes(a?.inspector) ? a.inspector : 'scene',
  };
}
function appearance() {
  return (S.appearance ||= normalAppearance(appearanceDefaults));
}
function applyAppearance() {
  const a = appearance(),
    root = document.documentElement;
  root.dataset.alsTheme = a.theme;
  root.dataset.motion = a.motion;
  root.style.setProperty('--reading-font','var(--'+a.typeface+')');
  root.style.setProperty('--leading',lineHeights[a.leading]);
  root.style.setProperty('--measure',measures[a.measure]+'ch');
  root.style.setProperty('--text-column',measures[a.measure]*a.font_size*.5+'px');
  root.style.setProperty('--reading-size', a.font_size + 'px');
}
async function setAppearance(patch, {redraw = true} = {}) {
  const x = normalAppearance({...appearance(), ...patch});
  S.appearance = x;
  applyAppearance();
  try {
    safePref('appearance', JSON.stringify(x));
  } catch {}
  if (redraw) draw();
  const previous = S.appearanceWrite || Promise.resolve(),
    ready = previous
      .catch(() => {})
      .then(async () => {
        if (S.prefAPI) await api('save_preferences', {appearance: patch});
      });
  S.appearanceWrite = ready;
  return ready;
}
function appearanceDlg() {
  const a = appearance(),
    theme = select(
      [
        ['paper', T('Бумага · светлая', 'Paper · light')],
        ['ink', T('Чернила · тёмная', 'Ink · dark')],
      ],
      a.theme
    );
  const size = select(
    fontSteps.map((v) => [v, v + ' px']),
    a.font_size
  );
  const font = select([['serif',T('С засечками','Serif')],['sans',T('Без засечек','Sans serif')]],a.typeface);
  const leading = select([['close',T('Плотный','Compact')],['normal',T('Обычный','Regular')],['loose',T('Свободный','Relaxed')]],a.leading);
  const measure = select([['short',T('Короткая','Short')],['standard',T('Средняя','Medium')],['wide',T('Длинная','Long')]],a.measure);
  const motion = tick(T('Уменьшить движение','Reduce motion'),a.motion==='reduced');
  const sample = div(
    'settings-sample',
    T(
      'Город просыпался, а на столе всё ещё лежало письмо.',
      'The city was waking, and the letter was still on the table.'
    )
  );
  const setSample = () => {
    sample.dataset.sampleTheme = theme.value;
    sample.style.fontSize = Number(size.value) + 'px';
    sample.style.fontFamily = 'var(--'+font.value+')';
    sample.style.lineHeight = lineHeights[leading.value];
    sample.style.maxWidth = measures[measure.value]+'ch';
  };
  for (const n of [theme,size,font,leading,measure]) n.addEventListener('change',setSample);
  setSample();
  return dlg(
    T('Вид мастерской', 'Workspace appearance'),
    div(
      'stack',
      div('field-row',field(T('Тема','Theme'),theme),field(T('Гарнитура','Typeface'),font)),
      div('field-row',field(T('Размер шрифта рукописи','Manuscript font size'),size),
        field(T('Межстрочный интервал','Line spacing'),leading)),
      field(T('Длина строки','Line width'),measure),
      sample, motion.el
    ),
    {
      ok: T('Применить', 'Apply appearance'),
      save: () => setAppearance({theme: theme.value, font_size: Number(size.value),typeface:font.value,
        leading:leading.value, measure:measure.value, motion:motion.n.checked?'reduced':'auto'}),
    }
  );
}
function fontControls() {
  const i = fontSteps.indexOf(appearance().font_size),
    mk = (dir, label) => {
      const b = btn(label, () => setAppearance({font_size: fontSteps[i + dir]}), {
        class: 'slim quiet text-size',
        disabled: !fontSteps[i + dir],
      });
      b.textContent = dir > 0 ? 'A+' : 'A−';
      b.setAttribute('aria-label', label);
      b.dataset.focusKey = 'manuscript-size' + dir;
      return b;
    };
  return div(
    'text-scale actions',
    mk(-1, T('Уменьшить шрифт рукописи', 'Decrease manuscript font size')),
    span('tiny', appearance().font_size + ' px'),
    mk(1, T('Увеличить шрифт рукописи', 'Increase manuscript font size'))
  );
}
function commandKey(s) {
  return String(s || '')
    .toLocaleLowerCase()
    .replace(/ё/g, 'е')
    .normalize('NFD')
    .replace(/\p{M}/gu, '');
}
function actionRow(id, title, info, ico, act, tags = '', group = 'actions') {
  return {id, title, info, ico, act, tags, group};
}
function commandRows() {
  const common = [
    actionRow(
      'library',
      t('library'),
      T('Открыть полку', 'Open the bookshelf'),
      'library',
      () => go('library'),
      'книги library books shelf'
    ),
    actionRow(
      'create',
      t('newBook'),
      T('Начать новый проект', 'Start another project'),
      'plus',
      newBookDlg,
      'create add книга'
    ),
    actionRow(
      'settings',
      T('Подключения моделей', 'Model connections'),
      T('Локальные и облачные модели', 'Local and cloud models'),
      'settings',
      () => go('settings'),
      'подключения API ключ model provider key'
    ),
    actionRow('skills',t('skills'),
      T('Открыть каталог инструкций для модели','Open the model instruction catalog'),
      'skills',()=>go('skills'),'навыки правила instructions'),
    actionRow(
      'theme',
      T('Вид мастерской', 'Workspace appearance'),
      T('Тема и размер шрифта', 'Theme and manuscript type size'),
      'studio',
      appearanceDlg,
      'дизайн тема шрифт appearance theme font'
    ),
    actionRow(
      'keys',
      T('Управление с клавиатуры', 'Keyboard controls'),
      T('Быстрые команды', 'Shortcuts'),
      'file',
      keyboardDlg,
      'сочетания shortcuts'
    ),
    actionRow(
      'backup',
      T('Импорт резервной копии', 'Import a book backup'),
      T('Отдельная книга из ZIP', 'Create a separate book from a ZIP'),
      'download',
      restoreBookDlg,
      'restore zip архив'
    ),
  ];
  if (S.p)
    common.unshift(
      actionRow(
        'book',
        t('book'),
        T('Работа над текущей книгой', 'Current book progress and structure'),
        'book',
        () => go('book'),
        'plan structure том глава'
      ),
      actionRow(
        'write',
        t('write'),
        T('Вернуться к тексту', 'Return to the editor'),
        'write',
        () => openManuscript(null, true),
        'write editor author текст редактор'
      ),
      actionRow(
        'read',
        T('Читать рукопись', 'Read manuscript'),
        T('Открыть чтение всей книги', 'Open whole-book reading'),
        'eye',
        () => openReader('book'),
        'read manuscript чтение'
      ),
      actionRow(
        'outline',
        T('Оглавление книги', 'Book contents'),
        T('Тома, главы и сцены', 'Volumes, chapters and scenes'),
        'list',
        outlineDlg,
        'toc outline chapter volume'
      ),
      actionRow(
        'bible',
        t('bible'),
        T('Канон, заметки и словарь', 'Canon, notes and glossary'),
        'bible',
        () => go('bible'),
        'memory story canon'
      ),
      actionRow(
        'find',
        T('Поиск по тексту книги', 'Search book text'),
        T('Искать слова в рукописи и каноне', 'Find words in manuscript and canon'),
        'search',
        searchDlg,
        'search find keyword найти'
      ),
      actionRow(
        'export',
        T('Экспорт рукописи', 'Export manuscript'),
        T('Форматы и проверка состава', 'Formats and scope checks'),
        'export',
        exportDlg,
        'pdf epub docx fb2 pub'
      ),
      actionRow(
        'jobs',
        T('Запросы ИИ', 'AI jobs'),
        T('Ход работы, результаты и повтор', 'Progress, results and restart'),
        'clock',
        () => go('jobs'),
        'jobs задачи очередь'
      )
    );
  if (S.view === 'write' && !S.read)
    common.unshift(actionRow('compose-here',T('Помощь ИИ','Writing AI'),
      T('Правка выделения или продолжение сцены','Edit selection or continue'), 'spark',writingHelp,'фрагмент редактор fragment edit'));
  const books = S.projects
    .filter((x) => !x.error)
    .map((p) =>
      actionRow(
        p.id,
        p.title,
        T('Книга · открыть план', 'Book · open the plan'),
        'book',
        () => openBook(p.id),
        p.idea || '',
        'books'
      )
    );
  const entries = S.p
    ? scenes().map((s) =>
        actionRow(
          s.id,
          s.title,
          labelPart('volume', s.volume) + ' · ' + labelPart('chapter', s.chapter),
          'file',
          () => openManuscript(s.id, true),
          'scene сцена ' + stat(s.status),
          'scenes'
        )
      )
    : [];
  return {common, books, entries};
}
function commandPalette() {
  const sid = 'commands-list',
    source = commandRows(),
    names = {
      actions: T('Команды', 'Commands'),
      books: T('Книги', 'Books'),
      scenes: T('Сцены текущей книги', 'Scenes in this book'),
    };
  const search = inp('', {
    type: 'search',
    autofocus: true,
    autocomplete: 'off',
    spellcheck: 'false',
    id: 'command-query',
    role: 'combobox',
    'aria-expanded': 'true',
    'aria-autocomplete': 'list',
    'aria-controls': sid,
    'aria-label': T('Найти действие, книгу или сцену', 'Find an action, book or scene'),
    placeholder: T('Например: Экспорт, Том 2 или имя сцены', 'Try Export, Volume 2 or a scene name'),
  });
  const list = h('div', {
    class: 'command-list',
    id: sid,
    role: 'listbox',
    'aria-label': T('Совпадения', 'Matches'),
  });
  const live = h('div', {class: 'command-match', role: 'status'});
  let d,
    index = 0,
    rows = [];
  const run = async (i) => {
    const value = rows[i];
    if (!value) return;
    d.close();
    await value.act();
  };
  const move = (i, scroll = true) => {
    if (!rows.length) return;
    index = (i + rows.length) % rows.length;
    const items = list.querySelectorAll('[role=option]');
    items.forEach((v, n) => {
      v.setAttribute('aria-selected', String(index === n));
      v.classList.toggle('picked', index === n);
    });
    search.setAttribute('aria-activedescendant', items[index].id);
    if (scroll) items[index].scrollIntoView({block: 'nearest'});
  };
  const render = () => {
    const q = commandKey(search.value).trim(),
      terms = q.split(/\s+/).filter(Boolean);
    rows = q
      ? [...source.common, ...source.books, ...source.entries]
          .filter((x) => {
            const value = commandKey(x.title + ' ' + x.info + ' ' + x.tags);
            return terms.every((y) => value.includes(y));
          })
          .sort(
            (a, b) =>
              Number(commandKey(b.title).startsWith(q)) - Number(commandKey(a.title).startsWith(q))
          )
          .slice(0, 40)
      : [...source.common.slice(0, 9), ...source.books.slice(0, 4), ...source.entries.slice(0, 4)];
    index = 0;
    list.replaceChildren();
    let g = null;
    rows.forEach((x, i) => {
      if (g !== x.group) {
        g = x.group;
        list.append(div('command-section', names[g]));
      }
      list.append(
        h(
          'div',
          {
            id: 'command-option-' + i,
            role: 'option',
            'aria-selected': String(i === 0),
            class: 'command-option' + (i === 0 ? ' picked' : ''),
            onclick: ui(() => run(i)),
            onpointermove: () => {
              if (index !== i) move(i, false);
            },
          },
          span('command-icon', icon(x.ico)),
          div('command-label', h('strong', {}, x.title), span('small', x.info)),
          icon('next')
        )
      );
    });
    if (!rows.length) {
      search.removeAttribute('aria-activedescendant');
      list.append(
        div(
          'command-empty',
          h('strong', {}, T('Ничего не найдено', 'No match')),
          h(
            'p',
            {},
            T(
              'Попробуйте другое слово. Для поиска внутри рукописи выберите команду поиска.',
              'Try another word. To search within manuscript text, choose Search book text.'
            )
          )
        )
      );
    } else search.setAttribute('aria-activedescendant', 'command-option-0');
    live.textContent = q
      ? T('Совпадений показано: ', 'Matches shown: ') + fmt(rows.length)
      : T('Быстрые переходы', 'Quick destinations');
  };
  search.addEventListener('input', render);
  search.addEventListener(
    'keydown',
    ui(async (e) => {
      if (e.isComposing) return;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        move(index + (e.key === 'ArrowDown' ? 1 : -1));
      }
      if (e.key === 'Enter') {
        e.preventDefault();
        await run(index);
      }
    })
  );
  render();
  d = dlg(
    T('Быстрые команды', 'Command palette'),
    div(
      'command-body',
      div('command-search', icon('search'), search),
      list,
      div(
        'command-footer',
        live,
        span('', h('kbd', {}, '↑ ↓'), ' ', h('kbd', {}, 'Enter'), ' ', h('kbd', {}, 'Esc'))
      )
    ),
    {class: 'command-dialog'}
  );
  return d;
}
function commandLauncher() {
  const n = h(
    'button',
    {
      type: 'button',
      id: 'command-launcher',
      class: 'command-launcher',
      'aria-label': T('Быстрые команды', 'Command palette'),
      'aria-keyshortcuts': 'Alt+Shift+P Control+K Meta+K',
      title: T('Быстрые команды · Alt+Shift+P', 'Command palette · Alt+Shift+P'),
      onclick: ui(commandPalette),
    },
    icon('search'),
    span('command-launcher-text', T('Найти или перейти', 'Find or jump')),
    h('kbd', {}, 'Ctrl K')
  );
  return n;
}
function projectCrumb() {
  if (!S.p || S.view === 'library') return span('home-crumb', T('Моя мастерская', 'My workspace'));
  return h(
    'button',
    {type: 'button', class: 'home-crumb crumb-book', title: S.p.title, onclick: ui(() => go('book'))},
    compact(S.p.title, 36)
  );
}
function writingInspector(sc, panes) {
  const a = appearance(),
    names = [
      ['scene', T('Сцена', 'Scene')],
      ['outline', T('Структура', 'Outline')],
      ['proof', T('Вычитка', 'Proof')],
    ];
  const active = a.inspector;
  return h(
    'aside',
    {
      class: 'companion manuscript-inspector',
      'aria-label': T('Инспектор рукописи', 'Manuscript inspector'),
    },
    div(
      'inspector-header',
      div(
        'spaced',
        span('labelcap', T('Рабочие материалы', 'Working materials')),
        btn(
          T('Свернуть инспектор', 'Hide inspector'),
          () => {
            S.inspectorHidden = true;
            draw();
          },
          {icon: 'close', iconOnly: true}
        )
      ),
      div(
        'inspector-choices',
        names.map(([id, text], i) =>
          h(
            'button',
            {
              type: 'button',
              id: 'inspect-tab-' + id,
              'aria-pressed': String(active === id),
              class: active === id ? 'on' : '',
              onclick: ui(async () => {
                await setAppearance({inspector: id});
                $('#inspect-tab-' + id)?.focus({preventScroll: true});
              }),
              onkeydown: (e) => {
                if (['ArrowLeft', 'ArrowRight'].includes(e.key)) {
                  e.preventDefault();
                  $('#inspect-tab-' + names[(i + (e.key === 'ArrowRight' ? 1 : 2)) % 3][0])?.focus();
                }
              },
            },
            text
          )
        )
      )
    ),
    div('inspector-pane', panes[active] || panes.scene)
  );
}
function openJobsBadge() {
  if (!S.p) return null;
  const n = btn(T('Запросы ИИ', 'AI jobs'), () => go('jobs'), {icon: 'clock', class: 'top-jobs slim'});
  n.id = 'top-jobs';
  updateJobBadge(n);
  return n;
}
function updateJobBadge(n = $('#top-jobs')) {
  if (!n) return;
  const records = S.jobLedger?.get(S.p?.id) || [],
    running = records.filter((x) => ['running', 'cancelling', 'queued'].includes(x.state)).length;
  const signature = S.lang + ':' + running;
  if (n.dataset.jobView === signature) return;
  n.dataset.jobView = signature;
  n.replaceChildren(
    running ? span('spin') : icon('clock'),
    span('job-button-text', T('Запросы', 'Jobs')),
    ...(running > 0 ? [span('desk-job-count', running)] : [])
  );
  n.setAttribute('aria-label', T('Запросы ИИ', 'AI jobs') + (running ? ' · ' + running : ''));
}
function rememberJob(record) {
  if (!record?.project_id || !record.id) return;
  const ledger = (S.jobLedger ||= new Map()),
    list = ledger.get(record.project_id) || [];
  const previous = list.find(x => x.id === record.id);
  if (previous && ['phase','state','can_cancel','proposal_id','error_code','may_have_been_charged']
      .every(k => previous[k] === record[k])) return;
  const publicOnly = {...record};
  delete publicOnly.req;
  delete publicOnly.request;
  delete publicOnly.partial;
  ledger.set(record.project_id, [publicOnly, ...list.filter((a) => a.id !== record.id)].slice(0, 50));
  updateJobBadge();
  editorJobStatus();
}
function acceptJobList(pid, records) {
  if (!pid) return;
  const ledger = (S.jobLedger ||= new Map());
  ledger.set(pid, records || []);
  for (const x of records || [])
    if (['running', 'cancelling', 'queued'].includes(x.state) && !S.jobs.has(x.id))
      trackJob(x, null, {observe: true});
  updateJobBadge();
  refreshJobPolling();
}
async function syncJobLedger(pid) {
  if (!pid) return;
  const x = await api('list_jobs', {project_id: pid});
  acceptJobList(pid, x.jobs || []);
  if (S.view === 'jobs' && S.p?.id === pid) renderJobRows();
}
function jobErrorLabel(j) {
  const errors = {
    invalid:['Проверьте сцену, роль и параметры запроса.','Check the scene, role and request settings.'],
    conflict:['Книга изменилась. Проверьте текущую редакцию.','The book changed. Review the current revision.'],
    draft_changed:['Новая редакция сохранена. Сравните копии в разделе восстановления.',
      'The newer revision was preserved. Compare copies in Recovery.'],
    context_changed:['Контекст изменился. Просмотрите его заново.','The context changed. Review it again.'],
    consent:['Проверьте получателя и подтвердите отправку.','Check the destination and confirm sending.'],
    budget:['Проверьте контекстное окно, смету и бюджет.','Check the context window, estimate and budget.'],
    jobs_busy:['Слишком много запросов. Дождитесь завершения или остановите один.',
      'Too many requests are running. Wait or stop one.'],
    missing:['Не удаётся найти книгу, сцену или запрос.','The book, scene or request could not be found.'],
    provider_auth:['Провайдер не принял ключ или учётную запись.','The provider did not accept the credentials or account.'],
    provider_rate_limit:['Провайдер ограничил частоту запросов. Попробуйте позже.',
      'The provider is rate limiting requests. Try again later.'],
    provider_connect:['Соединение с моделью прервалось. Если запрос уже отправлен, провайдер может его учесть.',
      'The connection stopped. If it was sent, the provider may still charge for the request.'],
    provider_incomplete:['Модель не закончила ответ. Предложение не создано.',
      'The model did not complete its response. No proposal was created.'],
    provider_echo:['Модель повторила задание вместо текста. Предложение не создано.',
      'The model repeated its instructions instead of writing. No proposal was created.'],
    provider:['Проверьте подключение и название модели.','Check the provider connection and model name.'],
    interrupted:['Предыдущий сеанс завершился. Запрос не отправлен повторно.',
      'The previous session stopped. No request was resent.'],
    result_recoverable:['Ответ уже записан локально. Его можно сохранить без нового запроса.',
      'The answer is already stored locally. Save it without contacting the model again.'],
    start_failed:['Запрос не запущен. Перед повтором проверьте контекст.',
      'The request did not start. Inspect the context before retrying.'],
  };
  return errors[j?.error_code] ? T(...errors[j.error_code])
    : T('Не удалось завершить запрос. Проверьте подключение и свободное место.',
       'Could not finish the request. Check the connection and available disk space.');
}
function jobPhase(j) {
  const state = {
    running: T('В работе', 'In progress'),
    queued: T('В очереди', 'Queued'),
    cancelling: T('Останавливается', 'Stopping'),
    done: T('Предложение готово', 'Proposal ready'),
    error: T('Ошибка', 'Failed'),
    cancelled: T('Остановлен', 'Stopped'),
    interrupted: T('Прерван', 'Interrupted'),
    recoverable: T('Ответ ещё не сохранён', 'Answer not saved yet'),
  };
  const phase = {
    validating: T('Проверка запроса', 'Validating request'),
    requesting: T('Отправка', 'Sending request'),
    receiving: T('Получение ответа', 'Receiving output'),
    saving: T('Сохранение предложения', 'Saving proposal'),
    done: T('Результат сохранён', 'Result stored'),
  };
  return [state[j.state] || T('Состояние не определено','Unknown state'), phase[j.phase] || ''];
}
async function restartFromLedger(j) {
  const permitted = overlayTicket(),
    x = await api('preview_job', {job_id: j.id});
  if (!permitted()) return;
  const request = x.request || x.job?.request;
  if (!request)
    throw Error(
      T(
        'Не удалось получить исходные параметры. Создайте новый запрос.',
        'Original settings are unavailable. Create a new request.'
      )
    );
  return previewDialog(request, 'restart', j.id, x);
}
async function retryStoredAnswer(j) {
  const r = await api('retry_save_job', {job_id: j.id});
  rememberJob(r.job);
  if (r.job.state === 'done' && S.p?.id === j.project_id)
    replaceProject((await api('open_project', {id: j.project_id})).project);
  if (S.lastJob?.id === j.id) Object.assign(S.lastJob, r.job);
  if (S.p?.id === j.project_id) draw();
}
function jobRow(j) {
  const [state, phase] = jobPhase(j),
    active = ['running', 'cancelling', 'queued'].includes(j.state),
    t0 = j.role
      ? roleName(j.role)
      : j.workflow_id
        ? T('Этап цепочки', 'Pipeline stage')
        : T('Запрос к модели', 'Model request'),
    mode =
      j.network === 'cloud'
        ? T('Облако', 'Cloud')
        : j.network === 'loopback'
          ? T('Локальная модель', 'Local model')
          : j.network === 'none'
            ? T('Локальная репетиция', 'Local rehearsal')
            : T('Проверка получателя', 'Checking destination');
  return h('div', {
    class:'job-row',
    'data-job-row':j.id,
    'data-job-signature':jobSignature(j),
  },
    span(
      'job-state-mark ' + (active ? 'active' : j.state),
      active ? span('spin') : icon(j.state === 'done' ? 'check' : j.state === 'error' ? 'info' : 'clock')
    ),
    div(
      'job-main',
      div(
        'chiprow',
        span('chip', state),
        span('tag', mode),
        j.may_have_been_charged &&
          span('chip cloud', T('Возможна оплата провайдеру', 'Provider may have charged'))
      ),
      h('h3', {}, t0),
      active && phaseTrack(j),
      phase && span('small', phase),
      (j.error_code || j.error) && h('p', {class: 'note'}, jobErrorLabel(j)),
      j.task && h('p', {class: 'small'}, compact(j.task, 110))
    ),
    div(
      'actions job-actions',
      j.proposal_id &&
        btn(
          T('Открыть предложение', 'Open proposal'),
          async () => {
            const p = (S.p.proposals || []).find((x) => x.id === j.proposal_id);
            if (p) return reviewProposal(p);
            const permitted = overlayTicket();
            const r = await api('get_proposal', {project_id: j.project_id, proposal_id: j.proposal_id});
            if (permitted()) return reviewProposal(r.proposal);
          },
          {icon: 'compare', class: 'slim primary'}
        ),
      j.can_cancel === true &&
        btn(
          T('Остановить', 'Cancel request'),
          async () => {
            const x = await api('cancel_job', {job_id: j.id});
            rememberJob(x.job);
            const watch = S.jobs.get(j.id);
            if (watch) Object.assign(watch,x.job);
            renderJobRows(j.id);
            refreshJobPolling(true);
          },
          {icon: 'stop', class: 'slim'}
        ),
      j.state === 'recoverable' &&
        btn(T('Сохранить полученный ответ', 'Save received answer'), () => retryStoredAnswer(j), {
          icon: 'save',
          class: 'slim primary',
        }),
      j.restartable === true &&
        btn(T('Подготовить повтор', 'Inspect restart'), () => restartFromLedger(j), {
          icon: 'refresh',
          class: 'slim',
        })
    )
  );
}
function jobSignature(j) {
  return [S.lang, j.state, j.phase, j.can_cancel, j.proposal_id, j.error_code, j.may_have_been_charged].join(':');
}
function jobRowsContent(rows) {
  return rows.length ? rows.map(jobRow) : guidance(
    T('В этой книге пока не запускали запросы','No requests for this book yet'),
    T('В наставнике можно сначала проверить материалы и запускать только нужные запросы.',
      'Inspect what gets sent in the mentor or orchestrator before running a request.'),
    btn(T('Открыть помощника','Open assistant'),
      () => go(S.mode === 'mentor' ? 'mentor' : 'studio'), {icon:'mentor',class:'soft'}));
}
function jobMetric(label, value, id) {
  const n = metric(label,fmt(value));
  n.querySelector('.stats').id = id;
  return n;
}
function renderJobRows(id = null) {
  if (document.hidden || S.view !== 'jobs' || !S.p) return;
  const host = $('#job-rows');
  if (!host) return;
  const rows = S.jobLedger?.get(S.p.id) || [];
  const updateMetric = (k,v) => {const e = $(k), text = fmt(v); if(e && e.textContent !== text) e.textContent = text;};
  updateMetric('#jobs-active',rows.filter(runningJob).length);
  updateMetric('#jobs-with-result',rows.filter(x => x.proposal_id).length);
  updateMetric('#jobs-total',rows.length);
  const prior = new Map([...host.querySelectorAll('[data-job-row]')].map(e => [e.dataset.jobRow,e]));
  if (!id || !prior.has(id)) {
    const active = host.contains(document.activeElement) ? document.activeElement?.closest('[data-job-row]')?.dataset.jobRow : null;
    host.replaceChildren(jobRowsContent(rows));
    if(active) [...host.querySelectorAll('[data-job-row]')].find(e=>e.dataset.jobRow===active)
      ?.querySelector('button:not(:disabled)')?.focus({preventScroll:true});
    return;
  }
  const j = rows.find(row=>row.id === id), node = prior.get(id);
  if (!j || node.dataset.jobSignature === jobSignature(j)) return;
  const active = node.contains(document.activeElement);
  const label = active ? document.activeElement.textContent : '';
  const next = jobRow(j);
  node.replaceWith(next);
  if (active) {
    const actions = [...next.querySelectorAll('button:not(:disabled)')];
    (actions.find(e=>e.textContent===label) || actions[0] || $('#jobs-refresh'))?.focus({preventScroll:true});
  }
}
function jobsPage() {
  const p = S.p;
  if (!p) return libraryPage();
  const rows = S.jobLedger?.get(p.id) || [];
  const refresh = btn(T('Обновить','Refresh'),()=>syncJobLedger(p.id),{icon:'refresh'});
  refresh.id = 'jobs-refresh';
  return div(
    'jobs-page stack',
    head(T('РЕДАКЦИОННЫЙ ПУЛЬТ','EDITORIAL DESK'), T('Запросы ИИ','AI jobs'),
      T('Ход работы, сохранённые результаты и прерванные запросы. Повтор никогда не запускается сам.',
        'Track progress, saved results, and interrupted requests. Restarts are never automatic.'), refresh),
    div('grid3',
      jobMetric(T('В работе','In progress'),rows.filter(runningJob).length,'jobs-active'),
      jobMetric(T('С предложением','With a proposal'),rows.filter(x=>x.proposal_id).length,'jobs-with-result'),
      jobMetric(T('Всего записей','Total jobs'),rows.length,'jobs-total')),
    div('panel', ph(T('Журнал книги','Book job history'),
      T('Результаты сначала нужно принять в редакторском сравнении.',
        'Results can only change the manuscript after author review.')),
      h('div',{id:'job-rows'},jobRowsContent(rows))));
}
