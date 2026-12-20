'use strict';
function libraryPage() {
  const hasBooks = S.projects.length > 0;
  const holder = div('library-results'),
    counter = h('span',{class:'counter','aria-hidden':'true'}),
    status = h('span', {class: 'sr-only', role: 'status'});
  const paint = () => {
    const q = commandKey(S.libraryFilter).trim(), sort = S.librarySort || 'recent';
    const books = S.projects.filter((x) =>
      commandKey((x.title || '') + ' ' + (x.author || '') + ' ' + (x.genre || '')).includes(q)
    );
    books.sort((a, b) => sort === 'title'
      ? String(a.title || '').localeCompare(String(b.title || ''), S.lang, {numeric: true})
      : (b.updated_at || '').localeCompare(a.updated_at || ''));
    counter.textContent = fmt(books.length);
    status.textContent = T('Книг показано: ', 'Books shown: ') + fmt(books.length);
    holder.replaceChildren(
      books.length
        ? h('section', {class: 'cover-shelf', 'aria-label': T('Книги на полке', 'Books on the shelf')},
            books.map(shelfBook))
        : guidance(
            q ? T('Книги не найдены', 'No matching books') : T('Полка пока пуста', 'Your shelf is ready'),
            q
              ? T('Попробуйте другое название или имя автора.', 'Try another title or author name.')
              : T('Начните со своего замысла или попробуйте учебную книгу.',
                  'Start with your own idea, or explore a short practice book.'),
            q
              ? btn(T('Сбросить поиск', 'Clear search'), () => {
                  S.libraryFilter = search.value = ''; paint(); search.focus();
                }, {icon: 'close'})
              : btn(T('Учебная книга', 'Practice book'), sampleDlg, {icon: 'book'})
          )
    );
    if (holder.isConnected) trimCoverTargets();
  };
  const search = inp(S.libraryFilter, {
    type: 'search',
    placeholder: T('Название, автор, жанр', 'Title, author, genre'),
    id: 'library-search',
    'aria-label': T('Поиск по библиотеке', 'Search library'),
    oninput: (e) => { S.libraryFilter = e.target.value; paint(); },
  });
  const sort = select([
    ['recent', T('Недавно изменённые', 'Recently edited')],
    ['title', T('По названию', 'By title')],
  ], S.librarySort || 'recent', (value) => { S.librarySort = value; paint(); },
  {'aria-label': T('Сортировка книг', 'Sort books'), id: 'library-sort'});
  const layout = (value, label, name) => h('button', {
    type:'button', title:label, 'aria-label':label, 'aria-pressed':String((S.shelfLayout || 'grid') === value),
    onclick:() => {
      S.shelfLayout = value;
      holder.classList.toggle('as-list', value === 'list');
      for (const b of views.children) b.setAttribute('aria-pressed',String(b.dataset.layout === value));
    }, 'data-layout':value
  },icon(name));
  const views = div('shelf-views',layout('grid',T('Обложки','Covers'),'grid'),layout('list',T('Список','List'),'list'));
  holder.classList.toggle('as-list', S.shelfLayout === 'list');
  if (hasBooks) paint();
  return div('library-desk' + (hasBooks ? ' populated' : ''),
    div('page-head',
      h('h1', {}, T('Моя библиотека', 'My library')),
      div('actions',
        btn(T('Импорт копии','Import backup'),restoreBookDlg,{icon:'upload'}),
        hasBooks && btn(t('newBook'), newBookDlg, {icon:'plus',class:'primary'}))),
    !hasBooks && div('landscape',
      h('img', {src:'/cover.svg', alt:'', class:'panorama'}),
      div('embers',Array.from({length:9},()=>span(''))),
      div('invitation',
        div('edition-label', icon('brand'), T('Первая книга','Your first book')),
        h('h2',{},T('С чистого листа', 'A blank page')),
        h('p',{},T('Запишите замысел, составьте план с помощью ИИ или сразу начните первую главу.',
          'Sketch your idea, plan with AI or go straight to your opening chapter.')),
        div('actions',
          btn(t('newBook'),newBookDlg,{icon:'plus',class:'primary'}),
          btn(T('Как начать','Getting started'),guideDlg,{icon:'guide',class:'glass'})))),
    hasBooks && libraryResumeCard(),
    hasBooks && div('sectionhead library-shelf-tools',
      h('h2',{},T('Книжная полка','Bookshelf'),counter), status,
      div('actions library-actions',div('search-wrap',icon('search'),search),sort,views)),
    hasBooks && holder,
    !hasBooks && div('sectionhead launch-heading',h('h2',{},T('Быстрый старт','Quick start'))),
    !hasBooks && div('launch-grid',
      launchCard('bible','amber',T('Учебная книга','Practice book'),
        T('Откройте «Атлас отливов» и попробуйте редактировать первую сцену.',
          'Open The Tide Atlas and try editing its opening scene.'),sampleDlg),
      launchCard('orbit','lilac',T('Подключить модель','Connect a model'),
        T('Выберите локальную модель или укажите свой ключ API.', 'Choose a local model or use your own API key.'),()=>go('settings')),
      launchCard('safe','jade',T('Хранение данных','Data and privacy'),
        T('Узнайте, где лежат книги и какие фрагменты увидит модель.', 'See where your books live and which passages a model can see.'),privacyDlg)),
    hasBooks && div('actions shelf-help',
      btn(T('Как начать','Getting started'),guideDlg,{icon:'guide',class:'quiet'}),
      btn(T('Хранение данных','Data and privacy'),privacyDlg,{icon:'safe',class:'quiet'}))
  );
}
function newBookDlg() {
  let created = false;
  const title = inp('', {
      required: true,
      maxlength: 400,
      autofocus: true,
      placeholder: T('Рабочее название книги', 'Working book title'),
    }),
    idea = area('', {
      maxlength: 50000,
      rows: 4,
      placeholder: T(
        'Например: реставратор находит письмо, написанное завтрашним числом.',
        'For example: a conservator finds a letter dated tomorrow.'
      ),
    }),
    lang = select(
      [
        ['ru', 'Русский'],
        ['en', 'English'],
      ],
      S.lang
    );
  const author = inp('', {maxlength:400,placeholder:T('Имя или псевдоним','Name or pen name')}),
    genre = inp('', {maxlength:400,placeholder:T('Например, детектив','For example, mystery')}),
    start = select([['book',T('План книги','Book plan')],['write',T('Первая сцена','Opening scene')],
      ['outline',T('Подготовка плана с ИИ','Outline with AI')]], 'book');
  return dlg(
    t('newBook'),
    div(
      'stack',
      field(t('title'), title),
      field(
        t('idea'),
        idea,
        T('Можно оставить пустым и вернуться позже.', 'Leave blank if you want to decide later.')
      ),
      div('field-row',field(T('Язык рукописи','Manuscript language'),lang),
        field(T('После создания открыть','Open after creation'),start)),
      details(T('Автор и жанр','Author and genre'),
        div('field-row',field(T('Автор книги','Book author'),author),field(T('Жанр','Genre'),genre)))
    ),
    {
      ok: T('Создать книгу', 'Create book'),
      onclose: () => {
        if (!created) return;
        if (start.value === 'outline') outlineAIDlg();
        else $(start.value === 'write' ? '#manuscript-text' : '#next-author-step')?.focus({preventScroll:true});
      },
      save: async () => {
        await flush();
        if (!norm(title.value)) throw Error(T('Укажите рабочее название.', 'Enter a working title.'));
        const r = await api('create_project', {
          title: title.value.trim(),
          idea: idea.value.trim(),
          author:author.value.trim(), genre:genre.value.trim(),
          language: lang.value,
        });
        S.libraryFilter = '';
        created = true;
        enterBook(r.project);
        if (start.value === 'write') landManuscript(S.sid);
        else {
          rememberWhere();
          draw({restore:false});
          window.scrollTo(0,0);
        }
        note(T('Книга создана на этом компьютере.', 'Book created on this computer.'));
      },
    }
  );
}
function sampleDlg() {
  const en = S.lang === 'en';
  return confirmIt(
    T('Создать учебную книгу?', 'Create a practice book?'),
    T(
      'На полке появится пример «Атлас отливов» с одной сценой и двумя карточками канона. Это обычная книга: её можно редактировать.',
      '“The Tide Atlas” will appear on your shelf with one scene and two canon cards. It’s a regular, editable book.'
    ),
    t('create'),
    async () => {
      await flush();
      let r = await api('create_project', {
        title: en ? 'The Tide Atlas' : 'Атлас отливов',
        idea: en
          ? 'A map conservator finds a harbour that exists only at low tide.'
          : 'Реставратор карт замечает порт, который существует только во время отлива.',
        language: S.lang,
      });
      let p = r.project,
        s = p.scenes[0];
      r = await api('save_scene', {
        project_id: p.id,
        scene_id: s.id,
        title: en ? 'Salt on the map' : 'Соль на карте',
        text: en
          ? 'Someone had pressed a wet thumb against the atlas. Mara touched the white ridge it had left. Salt, not dust.\n\nOutside, the bell at the harbour struck once. The harbour had lost its bell years ago.'
          : 'Кто-то прижал к атласу мокрый палец. Мара тронула белую кромку, которую он оставил. Соль, не пыль.\n\nЗа окном один раз ударил портовый колокол. Колокола в порту не было уже много лет.',
        status: 'draft',
        expected_revision: s.revision,
      });
      p = r.project;
      r = await api('save_project', {
        project: {
          id: p.id,
          revision: p.revision,
          canon: [
            {
              title: en ? 'Mara' : 'Мара',
              kind: 'character',
              body: en
                ? 'A conservator who trusts physical traces more than testimony.'
                : 'Реставратор карт. Больше доверяет следам на бумаге, чем рассказам.',
              status: 'approved',
            },
            {
              title: en ? 'The missing bell' : 'Исчезнувший колокол',
              kind: 'fact',
              body: en
                ? 'The harbour bell was removed years ago.'
                : 'Портовый колокол сняли много лет назад.',
              status: 'approved',
            },
          ],
        },
      });
      enterBook(r.project);
      await openManuscript(S.sid, false);
    }
  );
}
function launchCard(glyph, accent, label, copy, act) {
  return h('button', {type:'button', class:'launch-card '+accent, 'aria-label':label, onclick:ui(act)},
    div('spaced',span('launch-symbol',icon(glyph)),icon('arrow')),
    h('strong',{},label),span('launch-caption',copy));
}

function authorSignature() {
  const link = (name, url, shape) => h('a', {
    class:'channel '+name.toLowerCase(), href:url, target:'_blank', rel:'noopener noreferrer',
    referrerpolicy:'no-referrer', title:name+' · FaustITZDev', 'aria-label':name+' · FaustITZDev'
  },vi('svg',{viewBox:'0 0 24 24',fill:'currentColor','aria-hidden':'true'},
    vi('path',{d:shape,'fill-rule':'evenodd'})),span('',name));
  return div('signature',
    div('byline',h('img',{src:'/faustitzdev.png',alt:'',width:40,height:40}),
      div('',span('',T('Автор программы','Created by')),h('strong',{},'FaustITZDev'))),
    div('channels',
      link('Telegram','https://t.me/FaustITZDevlog','M21.8 4 18.6 20q-.4 1.4-1.7.7l-6.2-4.6q-.6-.6.1-1.3l7-7q.5-.8-.4-.4L8 13.6q-.8.5-1.6.2L2 12.4q-1.6-.7.4-1.5L20 3.3q2.1-.9 1.8.7Z'),
      link('YouTube','https://www.youtube.com/@FaustITZDev','M12 4q7 0 9 .9 1.9.9 1.9 7.1T21 19.1Q19 20 12 20t-9-.9Q1.1 18 1.1 12T3 4.9Q5 4 12 4ZM10 8.6v6.8l6-3.4Z')));
}
function syncRail() {
  const mobile = matchMedia('(max-width:720px)').matches;
  const rail = $('.sidebar');
  if (rail) rail.inert = mobile && !S.menu;
  $('.rail-switch')?.setAttribute('aria-expanded',String(!appearance().compact_nav));
}
async function toggleRail() {
  const compact = !appearance().compact_nav;
  $('.shell')?.classList.toggle('rail-small',compact);
  const write = setAppearance({compact_nav:compact},{redraw:false});
  syncRail();
  await write;
}
