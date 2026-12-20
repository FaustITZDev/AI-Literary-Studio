'use strict';
const pvName = (v) =>
  v?.kind === 'demo' || v?.id === 'demo'
    ? T('Репетиция без модели', 'Rehearsal · no model')
    : v?.name || v?.id || '—';
const pvIsLocal = (v) =>
  v?.is_local === true || v?.local === true || ['demo', 'ollama', 'local'].includes(v?.kind);
const pBadge = (v) =>
  !v
    ? span('pill cloud', icon('info'), T('Нет подключения', 'Unavailable connection'))
    : v.kind === 'demo'
      ? span('pill', icon('book'), t('demo'))
      : pvIsLocal(v)
        ? span('pill safe', icon('chip'), T('Локальная модель', 'Local model'))
        : span('pill cloud', icon('cloud'), T('Внешний API', 'Cloud API'));
const chosenPv = () => S.providers.find((p) => p.id === (S.pid || S.p?.routes?.[S.role] || 'demo'));
const pvChoices = () =>
  S.providers
    .filter((p) => p.enabled !== false)
    .map((p) => [
      p.id,
      pvName(p) + (p.kind !== 'demo' ? ' · ' + p.model : '') +
        ' · ' +
        (p.kind === 'demo' ? T('без сети', 'offline') : pvIsLocal(p) ? t('local') : t('cloud')),
    ]);
function providerPanel(p) {
  const isDemo = p.id === 'demo';
  return div(
    'card',
    div(
      'spaced',
      span(
        'swatch ' + (pvIsLocal(p) ? 'green' : ''),
        icon(isDemo ? 'book' : pvIsLocal(p) ? 'chip' : 'cloud')
      ),
      pBadge(p)
    ),
    h('h3', {}, pvName(p)),
    h(
      'p',
      {class: 'small wrap'},
      isDemo
        ? T(
            'Сценарный пример без нейросети и без оплаты. Показывает весь путь до принятия правок.',
            'A scripted, cost-free example without a neural model. Practice reviewing edits end to end.'
          )
        : p.model
    ),
    !isDemo && h('p', {class: 'tiny mono wrap'}, p.base_url),
    !isDemo &&
      div(
        'chiprow',
        badge(p.enabled ? 'approved' : 'rejected', p.enabled ? t('enabled') : t('disabled')),
        span('tiny', p.has_key ? T('Ключ задан', 'Key configured') : T('Без ключа', 'No key'))
      ),
    div(
      'actions split-section',
      btn(t('test'), () => testConnection(p), {
        icon: 'check',
        class: 'slim',
        disabled: p.enabled === false,
      }),
      !isDemo && btn(t('edit'), () => providerDlg(p), {icon: 'edit', class: 'slim'}),
      !isDemo &&
        btn(
          t('remove'),
          () =>
            confirmIt(
              T('Удалить подключение?', 'Remove connection?'),
              T(
                'Конфигурация и ключ будут удалены с этого компьютера. Рукописи не изменятся.',
                'The connection and its key will be removed from this computer. Manuscripts will not change.'
              ),
              t('remove'),
              async () => {
                const r = await api('delete_provider', {id: p.id});
                S.providers = r.providers || S.providers.filter((x) => x.id !== p.id);
                if (S.pid === p.id) S.pid = '';
                draw();
              }
            ),
          {icon: 'trash', iconOnly: true}
        )
    )
  );
}
function settingsPage() {
  return div(
    '',
    head(
      T('Модельная мастерская', 'Model room'),
      T('Подключения моделей', 'Model connections'),
      T(
        'Вы выбираете, где работает модель и какой текст она получает.',
        'You choose where the model runs and which text it receives.'
      ),
      btn(T('Добавить подключение', 'Add connection'), () => providerDlg(), {
        icon: 'plus',
        class: 'primary',
      })
    ),
    div(
      'stack wide',
      notice(
        T(
          'Для облачной модели добавьте подключение, введите API-ключ и загрузите список моделей. Для локальной сначала запустите сервер на этом компьютере.',
          'For a cloud model, add a connection, enter your API key and load the model list. For a local model, start its server on this computer first.'
        ),
        'good'
      ),
      div('shelf', S.providers.map(providerPanel)),
      S.p &&
        div(
          'panel',
          ph(
            T('Модели для ролей', 'Models by role'),
            T(
              'Подключение по умолчанию для каждой роли в этой книге. Разовый выбор в запросе имеет приоритет.',
              'Set a default connection per role for this book. An explicit choice in a request takes precedence.'
            ),
            btn(t('edit'), routingDlg, {icon: 'studio'})
          ),
          div(
            'chiprow',
            ...Object.entries(S.p.routes || {}).map(([k, v]) =>
              span('tag', roleName(k) + ' → ' + pvName(S.providers.find((p) => p.id === v)))
            ),
            !Object.keys(S.p.routes || {}).length &&
              span('small', T('Пока используется репетиция.', 'Roles currently default to rehearsal.'))
          )
        ),
      S.p &&
        div(
          'panel',
          ph(
            T('Бюджет книги', 'Book budget'),
            T(
              'Лимит облачных запросов и порог предупреждения задаются в долларах США.',
              'Set a cloud spending limit and warning threshold in US dollars.'
            ),
            btn(t('edit'), budgetDlg, {icon: 'edit'})
          ),
          span(
            'chip',
            S.p.settings?.budget_usd > 0
              ? 'USD ' + S.p.settings.budget_usd
              : T('Без заданного лимита', 'No configured limit')
          )
        ),
      div(
        'panel',
        ph(
          T('Граница данных', 'Privacy boundary'),
          null,
          btn(T('Данные и диагностика', 'Data and diagnostics'), shellTools, {icon: 'library'})
        ),
        div(
          'grid2',
          div(
            '',
            h('strong', {}, T('На этом компьютере', 'On this computer')),
            h(
              'p',
              {class: 'note'},
              T(
                'Библиотека, рукописи, история и декларативные навыки. Сохранение подключения не запускает модель.',
                'Your library, drafts, history and declarative skills. Saving a connection does not run its model.'
              )
            )
          ),
          div(
            '',
            h('strong', {}, T('За пределами компьютера', 'Beyond this computer')),
            h(
              'p',
              {class: 'note'},
              T(
                'Только подтверждённая проверка внешнего API или запуск запроса. Инспектор показывает адрес и текст перед отправкой.',
                'Only an explicitly confirmed cloud check or model request. Inspect the destination and prompt before sending.'
              )
            )
          )
        )
      )
    )
  );
}
function routingDlg() {
  const p = S.p,
    r = {...(p.routes || {})},
    el = div('stack');
  for (const [id, title] of roleOpts()) {
    const n = select(
      [['', T('Репетиция по умолчанию', 'Default rehearsal')], ...pvChoices()],
      r[id] || '',
      (v) => {
        if (v) r[id] = v;
        else delete r[id];
      }
    );
    el.append(field(title, n));
  }
  return dlg(T('Маршруты ролей', 'Role routing'), el, {
    save: async () => {
      await saveMeta({routes: r}, p.revision);
      draw();
    },
  });
}
function budgetDlg() {
  const p = S.p,
    limit = inp(p.settings?.budget_usd || 0, {type: 'number', min: 0, max: 1000000, step: 'any'}),
    warn = inp(p.settings?.warn_usd || 0, {type: 'number', min: 0, max: 1000000, step: 'any'});
  return dlg(
    T('Бюджет облачных запросов', 'Cloud budget'),
    div(
      'stack',
      notice(
        T(
          'Ноль выключает соответствующий порог. Оценка по введённым тарифам не заменяет счёт провайдера.',
          'Zero disables the corresponding threshold. Estimates from your prices are not a provider bill.'
        )
      ),
      field(T('Лимит расходов книги, USD', 'Book spending cap, USD'), limit),
      field(T('Предупредить при оценке от, USD', 'Warn when a request estimate reaches, USD'), warn)
    ),
    {
      save: async () => {
        await saveMeta(
          {settings: {budget_usd: Number(limit.value), warn_usd: Number(warn.value)}},
          p.revision
        );
        draw();
      },
    }
  );
}
function installSkillCatalog(data) {
  S.skills = data?.skills || [];
  S.skillWarnings = data?.warnings || [];
  S.skillPresets = data?.presets || data?.skill_presets || S.skillPresets || [];
}
async function loadSkills(pid = S.p?.id) {
  const r = await api('list_skills', pid ? {project_id:pid} : {});
  if (S.p?.id === pid) installSkillCatalog(r);
  return r;
}
const skillBody = x => x['body_' + S.lang] || x.body || '';
const skillOrigin = (x) => x.origin === 'bundled' ? T('Базовый','Built in')
  : x.origin === 'project' ? T('В книге','In this book') : T('В библиотеке','In the library');
function skillScope(x) {
  if (x.scope === 'role') return T('Роль: ','Role: ') + roleName(x.role);
  if (x.scope === 'scene') return T('Сцена: ','Scene: ') + (scenes().find(y=>y.id===x.scene_id)?.title || T('Вне текущей книги','Outside this book'));
  if (x.scope === 'chapter') return (x.volume ? labelPart('volume',x.volume) + ' · ' : '') + labelPart('chapter',x.chapter);
  return x.scope === 'project' ? T('Вся книга','Whole book') : T('Все книги','All books');
}
const skillRevision = x => x.content_hash || x.sha256 || '';
function skillCopy(x) {
  const y = {...x, name: localName(x) + T(' · копия',' · copy'),
    scope:S.p ? 'project' : 'global', body:skillBody(x)};
  delete y.id;
  delete y.origin;
  delete y.body_ru;
  delete y.body_en;
  delete y.name_ru;
  delete y.name_en;
  delete y.content_hash;
  delete y.description_ru;
  delete y.description_en;
  return skillDlg(y);
}
function showSkillDetails(x) {
  const inherited = x.origin === 'bundled';
  return dlg(localName(x), div('stack',
    div('chiprow',span('chip',skillOrigin(x)),span('chip',skillScope(x))),
    localName(x,'description') && h('p',{class:'small'},localName(x,'description')),
    h('h3',{},T('Инструкция','Instruction')),
    h('pre',{class:'pre skill-body-text','aria-label':T('Текст инструкции','Instruction text')},skillBody(x))
  ),{
    lg:true,kicker:T('Навыки ИИ','AI skills'),
    extras: inherited ? [btn(T('Создать свою копию','Make an editable copy'),()=>skillCopy(x),{icon:'plus',class:'primary'})] : []
  });
}
function applySkillToggle(x) {
  const pid = S.p?.id, rev = skillRevision(x);
  const target = x.origin==='project' ? pid : null;
  return (async () => {
    await api('save_skill',{
      ...(target ? {project_id:target} : {}),
      ...(rev ? {expected_content_hash:rev} : {}),
      skill:{...x,enabled:!x.enabled},
    });
    await loadSkills(pid);
    if(S.view==='skills'&&S.p?.id===pid) draw();
  })();
}
const skillTemplate = () => ({
  name:T('Контроль непрерывности','Continuity pass'),
  body:T(
    'Проверь, у кого остался ключ в конце предыдущей сцены и кто открывает дверь в этой.\n\nЕсли ключ перешёл из рук в руки, найди строчку, где это произошло.\n\nЕсли такой строки нет, спроси меня, как ключ попал к герою. Сцену оставь без изменений.',
    'Who kept the key at the end of the previous scene? Who opens the door in this one?\n\nIf the key changed hands, find the line that shows the exchange.\n\nIf that line is missing, ask how the key got there. Leave the scene as written.'
  ),
  scope:S.p ? 'project' : 'global',
});
function skillCard(x) {
  const key = String(x.origin) + '-' + x.id;
  const control = (label, action, options = {}) => {
    const n = btn(label,action,options);
    n.dataset.focusKey = 'skill-' + key + '-' + (options.key || 'read');
    return n;
  };
  return h('article',{class:'card skill-card','data-skill-id':x.id},
    div('spaced',
      span('swatch '+(x.origin==='bundled'?'ochre':''),icon(({writer:'brand',editor:'edit',proofreader:'check',outliner:'board',continuity:'history'})[x.role] || 'skills')),
      badge(x.enabled?'approved':'rejected',t(x.enabled?'enabled':'disabled'))),
    h('h3',{},localName(x)),
    h('p',{class:'small'},localName(x,'description') || compact(skillBody(x),135)),
    div('chiprow',span('tag',skillOrigin(x)),span('tag',skillScope(x)),
      span('tiny',T('Приоритет ','Priority ')+fmt(x.priority))),
    div('actions skill-actions',
      x.origin === 'bundled'
        ? control(T('Открыть','View'),()=>showSkillDetails(x),{icon:'eye',class:'slim'})
        : control(t('edit'),()=>skillDlg(x),{icon:'edit',class:'slim'}),
      x.origin !== 'bundled' &&
        control(T('Копия','Copy'),()=>skillCopy(x),{class:'slim',key:'copy'}),
      control(x.enabled_by_preset ? T('Настроить набор','Manage set')
        : x.enabled ? T('Отключить','Disable') : T('Включить','Enable'),()=>{
        if(x.enabled_by_preset) {
          const preset = S.skillPresets?.find(q => S.p?.skill_presets?.includes(q.id) && q.skills?.includes(x.id));
          if (preset) return skillPresetDlg(preset);
        }
        if(x.origin==='bundled') {
          return confirmIt(T('Изменить состояние навыка?','Change a built-in skill?'),
            T('Этот параметр действует на все книги библиотеки. Для одной книги создайте свою копию.',
              'This setting affects all books in the library. Make an editable copy to tailor it to one book.'),
            x.enabled ? T('Отключить в библиотеке','Disable in library') : T('Включить в библиотеке','Enable in library'),
            ()=>applySkillToggle(x));
        }
        return applySkillToggle(x);
      },{class:'slim',key:'toggle'})
    )
  );
}
function skillPresetDlg(preset) {
  const project = S.p;
  if (!project) return;
  const ids = preset.skills || [];
  const applied = project.skill_presets?.includes(preset.id);
  const names = ids.map(id => localName(S.skills.find(x=>x.id===id)) || id);
  return dlg(localName(preset),div('stack',
    h('p',{},localName(preset,'description')),
    h('ul',{class:'preset-list'},names.map(name=>h('li',{},name))),
    notice(applied
      ? T('Будет отключён только этот набор. Навыки из других наборов и собственные правила останутся.',
          'Only this set is disabled. Your rules and skills from other sets stay in place.')
      : T('Этот набор добавляет правила для текущей книги. Уже включённые правила и собственные инструкции не меняются.',
          'This set adds rules for the current book. It does not change enabled rules or your own instructions.'))
  ),{
    kicker:T('Набор навыков','Skill set'),
    ok:applied?T('Отключить набор','Disable set'):T('Включить для книги','Enable for this book'),
    save: async ()=>{
      const x = await api('apply_skill_preset',{project_id:project.id,preset_id:preset.id,
        enabled:!applied,expected_revision:project.revision});
      replaceProject(x.project);
      if(S.p?.id===project.id && S.view==='skills') {
        installSkillCatalog(x);
        S.skillFilter='all';
        draw();
      }
      note(applied ? T('Набор отключён для этой книги.','Skill set disabled for this book.')
        : T('Набор включён для этой книги.','Skill set enabled for this book.'));
    }
  });
}
function skillsPage() {
  const active = S.skills.filter(s=>s.enabled).length;
  const result = div('skill-results'), status = h('span',{class:'sr-only',role:'status'});
  const paint = () => {
    const q = commandKey(S.skillQuery || '').trim(), selected = S.skillFilter || 'all';
    const rows = S.skills.filter((x)=>
      (selected==='all' || (selected==='book'&&x.origin==='project')
        || (selected==='built'&&x.origin==='bundled') || (selected==='enabled'&&x.enabled)) &&
      (!q || commandKey([localName(x),localName(x,'description'),skillScope(x),skillBody(x)].join(' ')).includes(q)));
    status.textContent = T('Навыков показано: ','Skills shown: ') + fmt(rows.length);
    result.replaceChildren(rows.length ? div('shelf skill-grid',rows.map(skillCard))
      : guidance(T('Нет подходящих навыков','No matching skills'),
          T('Измените фильтр или создайте правило письма.','Change the filter or create a writing rule.'),
          btn(T('Новый навык','New skill'),()=>skillDlg(),{icon:'plus'})));
  };
  const filter = select([
    ['all',T('Все навыки','All skills')], ['built',T('Базовые','Built in')],
    ...(S.p ? [['book',T('Эта книга','This book')]] : []), ['enabled',T('Включены','Enabled')]
  ], S.skillFilter==='book'&&!S.p ? 'all' : S.skillFilter || 'all', (v)=>{S.skillFilter=v;paint();},
    {id:'skill-filter','aria-label':T('Фильтр навыков','Filter skills')});
  const search = inp(S.skillQuery || '', {type:'search',id:'skill-search',placeholder:T('Название, назначение или роль','Name, purpose or role'),
    'aria-label':T('Поиск навыков','Search skills'),oninput:(e)=>{S.skillQuery=e.target.value;paint();}});
  paint();
  return div('skill-desk stack',
    head(T('Мастерская инструкций','Instruction workshop'),t('skills'),
      T('Выберите, на что обратить внимание при работе над текстом. Правила можно менять в своей копии.',
        'Guide how the model writes. Skills are text instructions, never executable code.'),
      div('actions',
        btn(T('Импорт Markdown','Import Markdown'),importSkillDlg,{icon:'download'}),
        btn(T('Начать с образца','Start with a template'),()=>skillDlg(skillTemplate()),{icon:'file'}),
        btn(T('Новый навык','New skill'),()=>skillDlg(),{icon:'plus',class:'primary'}))),
    S.p && S.skillPresets?.length > 0 && div('skill-presets',
      div('sectionhead',h('h2',{},T('Готовые наборы','Ready-to-use sets')),
        span('small',T('Только для текущей книги','For this book only'))),
      div('skill-preset-grid',
        S.skillPresets.map(q => h('button',{class:'skill-preset-card',type:'button',
          'aria-label':localName(q),'aria-describedby':'skill-preset-info-'+q.id,
          onclick:ui(()=>skillPresetDlg(q))},
          span('swatch ochre',icon('skills')),
          span('skill-preset-copy',h('strong',{},localName(q)),
            h('span',{class:'small',id:'skill-preset-info-'+q.id},localName(q,'description')),
            S.p.skill_presets?.includes(q.id) && span('chip safe', T('Набор включён','Set enabled'))),
          icon('next'))))),
    div('sectionhead skill-list-tools',
      h('h2',{},T('Каталог навыков','Skill catalog'),h('span',{class:'counter','aria-hidden':'true'},fmt(S.skills.length))),
      status,
      div('actions',
        span('chip safe', T('Включено: ','Enabled: ')+fmt(active)),
        filter,
        div('search-wrap',icon('search'),search))),
    S.skillWarnings?.length>0 && notice(
      T('Не удалось загрузить некоторые навыки: ','Some skills could not be loaded: ')+
      S.skillWarnings.map(x=>x.file).join(', ')),
    result);
}
function skillDlg(x = {}) {
  const pid = S.p?.id, fromBook = x.origin==='project', volumes = S.p ? bookFacts().vols : new Map();
  const name = inp(localName(x)||'',{required:true,maxlength:200,autofocus:true}),
    body = area(x.body||'',{required:true,rows:7,maxlength:30000,
      placeholder:T('Когда применять правило? Что нужно сделать? Как проверить результат?',
        'When should this rule apply? What should the model do? How should it check the result?')}),
    location = select([['library',T('В библиотеке','Library')],['book',T('В текущей книге','Current book')]],
      x.id ? fromBook?'book':'library' : pid && x.scope!=='global'?'book':'library'),
    role = select(roleOpts(),x.role||'writer'),
    vol = select([['',T('Во всех томах','All volumes')],...[...volumes.keys()].map(v=>[v,labelPart('volume',v)])],
      x.id && x.scope==='chapter' ? x.volume || '' : x.volume || scene()?.volume || ''),
    chapter = select([],x.chapter || scene()?.chapter || ''),
    chooseScene = select(sOptions(T('Выберите сцену','Choose a scene')), x.id ? x.scene_id || '' : x.scene_id || scene()?.id || ''),
    priority = inp(x.priority ?? 50,{type:'number',min:0,max:1000,step:1,required:true}),
    group0 = inp(x.group||'',{maxlength:200}),
    enabled = tick(T('Навык включён','Skill enabled'),x.enabled!==false),
    binding = div(''), scope = select([], x.scope || ''), count = h('small',{class:'small'}),
    ruText = area(x.body_ru || '',{rows:4,maxlength:12000}),
    enText = area(x.body_en || '',{rows:4,maxlength:12000}),
    versions = details(T('Текст для разных языков','Language-specific instructions'),
      div('stack',
        notice(T('Если для языка книги здесь есть текст, модель использует его вместо основной инструкции. Ничего не переводится автоматически.',
          'If the book’s language has a version here, the model uses it instead of the main instruction. Nothing is translated automatically.')),
        field(T('Для русскоязычных книг','For Russian-language books'),ruText),
        field(T('Для англоязычных книг','For English-language books'),enText))),
    settings = details(T('Приоритет и совместимость','Priority and compatibility'),
      div('stack',
        field(T('Приоритет','Priority'),priority,
          T('Сначала применяются правила с большим приоритетом.','Rules with higher priority are considered first.')),
        field(T('Группа несовместимости','Conflict group'),group0,
          T('Необязательно: общий ярлык для взаимоисключающих правил.',
            'Optional: a shared label for mutually exclusive rules.'))));
  location.disabled = !!x.id || !pid;
  if (!pid) location.value = 'library';
  const fillOptions = (n,rows,value) => {
    n.replaceChildren(...rows.map(([k,label])=>h('option',{value:k},label)));
    if(rows.some(r=>r[0]===value)) n.value=value;
  };
  vol.addEventListener('change', () => fillChapter());
  function fillChapter(value=chapter.value) {
    const vols = volumes;
    const values=vol.value ? [...(vols.get(vol.value)?.keys()||[])] : [...new Set([...vols.values()].flatMap(m=>[...m.keys()]))];
    fillOptions(chapter,values.map(v=>[v,labelPart('chapter',v)]),value);
  }
  fillChapter(x.chapter || scene()?.chapter || '');
  const redraw = () => {
    const k=scope.value;
    binding.replaceChildren(
      k==='role' ? field(t('role'),role)
      : k==='chapter' ? div('field-row',field(t('volume'),vol),field(t('chapter'),chapter))
      : k==='scene' ? field(t('scene'),chooseScene) : document.createDocumentFragment()
    );
  };
  const setScope = (value) => {
    const ks = location.value==='book' ? ['project','role','chapter','scene'] : ['global','role'];
    fillOptions(scope,ks.map(k=>[k,k==='role'?T('Одна роль','One role')
      : k==='chapter'?T('Одна глава','One chapter')
      : k==='scene'?T('Одна сцена','One scene')
      : k==='project'?T('Вся книга','Whole book'):T('Все книги','All books')]),value);
    redraw();
  };
  scope.addEventListener('change',redraw);
  location.addEventListener('change',()=>setScope(scope.value));
  setScope(x.scope || (location.value==='book'?'project':'global'));
  const updateCount = () => { count.textContent = fmt(body.value.length) + ' / 30 000 ' + T('символов','characters'); };
  body.addEventListener('input',updateCount);
  updateCount();
  return dlg(x.id ? T('Правка навыка','Edit skill') : T('Новый навык письма','New writing skill'),
    div('stack',
      field(t('title'),name),
      field(T('Инструкция для модели','Instruction for the model'),body),
      count,
      div('field-row',
        field(T('Где хранится','Where it lives'),location),
        field(T('Область действия','Scope'),scope)),
      binding, enabled.el, versions, settings
    ), {
      kicker:T('Навыки ИИ','AI skills'),
      save:async()=>{
        const k=scope.value, target=location.value==='book'?pid:null, rev=skillRevision(x);
        const s={
          ...(x.id?{id:x.id}:{}), name:name.value.trim(), body:body.value.trim(), scope:k,
          priority:Number(priority.value), enabled:enabled.n.checked, group:group0.value.trim(),
          ...(k==='role'?{role:role.value}:k==='scene'?{scene_id:chooseScene.value}
            :k==='chapter'?{chapter:chapter.value,volume:vol.value}:{}),
          ...(x.name_ru?{name_ru:S.lang==='ru'?name.value:x.name_ru}:{}),
          ...(x.name_en?{name_en:S.lang==='en'?name.value:x.name_en}:{}),
          ...Object.fromEntries(['version','description_ru','description_en']
            .filter(k=>x[k]).map(k=>[k,x[k]])),
          ...(ruText.value.trim()?{body_ru:ruText.value.trim()}:{}),
          ...(enText.value.trim()?{body_en:enText.value.trim()}:{}),
        };
        if(!s.name || !s.body) throw Error(T('Заполните название и инструкцию.', 'Enter a name and instruction.'));
        if(k==='chapter'&&!s.chapter) throw Error(T('Выберите главу.','Choose a chapter.'));
        if(k==='scene'&&!s.scene_id) throw Error(T('Выберите сцену.','Choose a scene.'));
        await api('save_skill',{...(target?{project_id:target}:{}),...(rev?{expected_content_hash:rev}:{}),skill:s});
        await loadSkills(pid);
        if(S.view==='skills'&&S.p?.id===pid) {
          S.skillQuery='';
          if(S.skillFilter==='built'||(S.skillFilter==='book'&&!target)||(S.skillFilter==='enabled'&&!s.enabled)) S.skillFilter='all';
          draw();
        }
        note(T('Навык сохранён на этом компьютере.','Skill saved on this computer.'));
      }
    });
}
function importSkillDlg() {
  const file = inp('', {
    type: 'file',
    accept: '.md,.markdown,text/markdown',
    required: true,
    class: 'file-input',
  });
  return dlg(
    T('Импорт локального навыка', 'Import a local skill'),
    div(
      'stack',
      field(T('Файл Markdown', 'Markdown file'), file),
      notice(
        T(
          'Файл должен начинаться строкой --- и содержать поле name. После закрывающей строки --- идёт инструкция. Вы проверите правило до сохранения.',
          'Start with --- and a header with name. Put instructions after the closing --- line. You’ll review the rule before saving.'
        )
      )
    ),
    {
      ok: t('preview'),
      save: async () => {
        const f = file.files[0];
        if (!f || f.size > 130000)
          throw Error(T('Выберите файл меньше 130 КБ.', 'Choose a file smaller than 130 KB.'));
        const raw = (await f.text()).replace(/^\uFEFF/, '').replace(/\r\n?/g, '\n'),
          m = raw.match(/^---\n([\s\S]*?)\n---\n([\s\S]*)$/);
        if (!m)
          throw Error(
            T('Не найден заголовок между строками ---.', 'No header found between --- lines.')
          );
        const v = {body: m[2].trim()},
          allowed = new Set([
            'id',
            'name',
            'name_ru',
            'name_en',
            'enabled',
            'scope',
            'role',
            'chapter',
            'scene_id',
            'priority',
            'version',
            'group',
            'volume', 'description_ru', 'description_en', 'body_ru', 'body_en',
          ]);
        for (const line of m[1].split('\n')) {
          if (!line.trim() || line.trim().startsWith('#')) continue;
          const i = line.indexOf(':'),
            k = line.slice(0, i).trim(),
            vv = line.slice(i + 1).trim();
          if (i < 1 || !allowed.has(k) || Object.hasOwn(v, k))
            throw Error(T('Неизвестное или повторное поле: ', 'Unknown or duplicate field: ') + k);
          try {
            v[k] = JSON.parse(vv);
          } catch {
            v[k] = vv;
          }
        }
        if (!v.name || !v.body)
          throw Error(T('Нужны имя и инструкция.', 'Name and instruction are required.'));
        delete v.id;
        skillDlg(v);
      },
    }
  );
}
function milestoneChoices() {
  return [
    [
      T('Замысел', 'Premise'),
      'mentor',
      T(
        'Кому в этой истории есть что терять? Предложи два начала и объясни, к чему приведёт каждое.',
        'Who has the most at stake in this story? Suggest two possible opening scenes and explain where they lead.'
      ),
    ],
    [
      T('План', 'Outline'),
      'outliner',
      T(
        'Набросай план ближайших глав. Покажи, как поступок в одной главе меняет планы героя в следующей. Отметь, что ещё нужно решить.',
        'Build a short causal outline. Separate hypotheses from approved facts and leave room for an author decision.'
      ),
    ],
    [
      T('Сцена', 'Scene'),
      'writer',
      T(
        'Напиши сцену по карточке. Дай герою заняться делом. Закончи там, где станет ясно, чем обернулся его выбор.',
        'Draft one complete scene with a concrete goal, resistance, a turn and a consequence. Do not treat alternatives as canon.'
      ),
    ],
    [
      T('Проверка', 'Audit'),
      'continuity',
      T(
        'Сверь сцену с тем, что уже произошло. Кратко перескажи её, затем укажи, что изменилось и в каких строках это видно.',
        'Audit scene continuity. Provide macro and meso summaries and propose only state changes supported by the text.'
      ),
    ],
  ];
}
function pickMilestone(label, role, task) {
  Object.assign(S, {
    role,
    task,
    pid: '',
    aiMode: '',
    excluded: [],
    pinned: [],
    variant: 0,
    studioTab: 'compose',
  });
  draw();
  $('#task-input')?.focus();
}
function studioPage() {
  if (!S.p) return libraryPage();
  const simple = S.view === 'mentor';
  const proposals = S.p.proposals || [],
    n = proposals.filter((x) => x.status === 'pending').length;
  const tabValues = [
    ['compose', simple ? T('Разговор', 'Conversation') : T('Новый запрос', 'Compose')],
    ['proposals', T('Предложения', 'Proposals') + (n ? ' · ' + n : '')],
    ...(!simple
      ? [
          ['pipeline', T('Цепочки', 'Pipelines')],
          ['arena', T('Арена версий', 'Draft arena')],
          ['roles', T('Роли', 'Roles')],
        ]
      : []),
  ];
  if (!tabValues.some((x) => x[0] === S.studioTab)) S.studioTab = 'compose';
  const sub = simple
    ? T(
        'Выберите задачу и проверьте, какие материалы получит модель.',
        'You set the direction. Your mentor suggests the next step.'
      )
    : T(
        'Управляйте ролями, моделями и решениями, прежде чем менять книгу.',
        'Direct roles, models and editorial decisions before they change the book.'
      );
  return div(
    '',
    head(
      simple ? T('Работа над книгой', 'Guided writing') : T('Работа с моделями', 'Director’s desk'),
      simple ? T('Литературный наставник', 'Literary mentor') : T('Оркестратор', 'Orchestrator'),
      sub
    ),
    tabs(tabValues, 'studioTab', S.studioTab),
    S.studioTab === 'proposals'
      ? proposalsView()
      : S.studioTab === 'pipeline'
        ? pipelineView()
        : S.studioTab === 'arena'
          ? arenaView()
          : S.studioTab === 'roles'
            ? rolesView()
            : composeView(simple)
  );
}
function composeView(simple) {
  const p = S.p,
    sc = scene(),
    knownRole = roleOpts();
  if (!knownRole.some((x) => x[0] === S.role)) S.role = 'mentor';
  const pv = chosenPv(),
    sub = div(
      'panel',
      ph(
        simple ? T('С чего начнём?', 'Where shall we begin?') : T('Постановка задачи', 'Creative brief'),
        simple
          ? T('Выберите шаг или напишите свой вопрос.', 'Choose a milestone or write your own question.')
          : null
      )
    );
  if (simple)
    sub.append(
      div(
        'actions',
        milestoneChoices().map(([l, r, v], i) =>
          btn(i + 1 + '. ' + l, () => pickMilestone(l, r, v), {
            class: r === S.role ? 'soft slim' : 'slim',
          })
        )
      ),
      h('hr', {class: 'paper-rule'})
    );
  const rsel = select(
      knownRole,
      S.role,
      (v) => {
        Object.assign(S, {role: v, pid: '', pinned: [], excluded: [], aiMode: ''});
        draw();
        $('#compose-role')?.focus();
      },
      {id: 'compose-role'}
    ),
    ssel = select(
      sOptions(),
      sc?.id,
      (v) => {
        Object.assign(S, {sid: v, draft: null, pinned: [], excluded: []});
        draw();
        $('#compose-scene')?.focus();
      },
      {id: 'compose-scene'}
    ),
    pvid = select(
      [
        [
          '',
          T('Маршрут роли: ', 'Role default: ') +
            pvName(S.providers.find((x) => x.id === (p.routes?.[S.role] || 'demo'))),
        ],
        ...pvChoices(),
      ],
      S.pid,
      (v) => {
        S.pid = v;
        draw();
        $('#compose-model')?.focus();
      },
      {id: 'compose-model'}
    ),
    a = area(S.task, {
      id: 'task-input',
      rows: simple ? 5 : 6,
      required: true,
      maxlength: 24000,
      placeholder: simple
        ? T(
            'Что в вашей истории пока не складывается?',
            'What part of your story hasn’t come together yet?'
          )
        : T('Опишите результат, который хотите проверить…', 'Describe the result you want to review…'),
      oninput: (e) => {
        S.task = e.target.value;
      },
    });
  const advanced = div(
    'stack',
    div(
      'field-row',
      field(
        T('Режим результата', 'Output mode'),
        select(
          [
            ['', T('По роли', 'Role default')],
            ['continue', T('Продолжение для прозаика', 'Continuation for prose roles')],
            ['notes', t('notes')],
            ['canon', t('canon')],
            ['summary', t('summary')],
          ],
          S.aiMode || '',
          (v) => {
            S.aiMode = v;
          }
        )
      ),
      field(
        T('Предел ответа, токены', 'Maximum output tokens'),
        inp(S.max_tokens, {
          type: 'number',
          min: 32,
          max: 32768,
          oninput: (e) => {
            S.max_tokens = Number(e.target.value);
          },
        })
      )
    ),
    tick(
      T('Задать температуру и top‑p вручную', 'Override temperature and top-p'),
      !!S.useSampling,
      (v) => {
        S.useSampling = v;
        S.parametersOpen = true;
        draw();
        $('#compose-parameters input[type=checkbox]')?.focus();
      }
    ).el,
    S.useSampling &&
      div(
        'field-row',
        field(
          T('Температура', 'Temperature'),
          inp(S.temperature, {
            type: 'number',
            step: 0.05,
            min: 0,
            max: 2,
            oninput: (e) => {
              S.temperature = Number(e.target.value);
            },
          })
        ),
        field(
          'Top-p',
          inp(S.top_p, {
            type: 'number',
            step: 0.01,
            min: 0.01,
            max: 1,
            oninput: (e) => {
              S.top_p = Number(e.target.value);
            },
          })
        )
      ),
    tick(
      T('Искать связанные фрагменты в прошлых сценах', 'Retrieve related passages from earlier scenes'),
      S.retrieval !== false,
      (v) => {
        S.retrieval = v;
      }
    ).el,
    tick(T('Добавить план следующей сцены без её текста',
      'Include the next scene’s outline without its prose'), !!S.includeNextPlan,
      v => {S.includeNextPlan=v;}).el,
    tick(
      T(
        'Включить локальный векторный поиск (больше вычислений)',
        'Use local vector search (more processing)'
      ),
      !!S.semantic,
      (v) => {
        S.semantic = v;
      }
    ).el
  );
  const paramBox = details(T('Параметры запроса', 'Request parameters'), advanced);
  paramBox.id = 'compose-parameters';
  paramBox.open = !!S.parametersOpen;
  paramBox.addEventListener('toggle', () => {
    if (paramBox.isConnected) S.parametersOpen = paramBox.open;
  });
  sub.append(
    div(
      'stack',
      !simple && div('field-row', field(t('role'), rsel), field(t('scene'), ssel)),
      simple &&
        div(
          'chiprow',
          span('chip', icon('mentor'), roleName(S.role)),
          span('tiny', sc ? sceneRef(sc) : '')
        ),
      field(
        simple
          ? T('Ваш вопрос или пожелание', 'Your question or direction')
          : T('Задача для роли', 'Task for this role'),
        a
      ),
      providerField(pvid),
      simple
        ? details(
            T('Характер ответа', 'Creative direction'),
            field(
              T('Сдержанно → смелее', 'Restrained → exploratory'),
              inp(S.temperature, {
                type: 'range',
                min: 0,
                max: 1.5,
                step: 0.1,
                oninput: (e) => {
                  S.temperature = Number(e.target.value);
                  S.useSampling = true;
                },
              }),
              T(
                'Необязательно. После изменения температура передаётся модели, если адаптер поддерживает её.',
                'Optional. Adjusting the slider sends a temperature where supported by the adapter.'
              )
            )
          )
        : paramBox,
      div(
        'actions',
        btn(T('Проверить контекст', 'Inspect request'), inspectCompose, {icon: 'eye', class: 'primary'}),
        btn(T('Память книги','Book memory'),memoryOverviewDlg,{icon:'bible'})
      )
    )
  );
  const side = div(
    'companion stack',
    div(
      'mini-panel white',
      eye(T('Куда пойдёт текст', 'Where the text goes')),
      pBadge(pv),
      h('h3', {}, pvName(pv)),
      h(
        'p',
        {class: 'wrap'},
        pv?.kind === 'demo'
          ? T(
              'Без запроса к модели. Это учебный сценарий, а не сгенерированный ответ.',
              'No model call. This is a scripted rehearsal, not a generated answer.'
            )
          : pvIsLocal(pv)
            ? T(
                'Запрос получит сервер на этом компьютере.',
                'The model server on this computer receives the request.'
              )
            : T(
                'Запрос получит внешний провайдер только после просмотра и вашего подтверждения.',
                'The external provider receives a request only after review and your confirmation.'
              )
      ),
      pv?.base_url && h('div', {class: 'tiny mono wrap'}, pv.base_url)
    ),
    div(
      'mini-panel',
      eye(T('Сравнение версий', 'Studio rule')),
      h('h3', {}, T('Как принять правку', 'You have the final word')),
      h(
        'p',
        {},
        T(
          'Откройте «Предложения» и отметьте абзацы или факты, которые хотите оставить.',
          'Every result is a proposal. Compare the changes and accept only the paragraphs or facts you want.'
        )
      )
    ),
    jobCard()
  );
  return div('work-grid', sub, side);
}
const currency = (n) =>
  n == null
    ? T('тариф не задан', 'price unknown')
    : 'USD ' +
      Number(n).toLocaleString(S.lang, {minimumFractionDigits: n > 0 ? 4 : 2, maximumFractionDigits: 6});
async function inspectCompose() {
  await flush();
  if (!S.task.trim()) {
    $('#task-input')?.focus();
    throw Error(
      T('Напишите задачу или выберите шаг наставника.', 'Enter a task or choose a mentor milestone.')
    );
  }
  return previewDialog(
    {
      project_id: S.p.id,
      scene_id: scene()?.id,
      role: S.role,
      task: S.task.trim(),
      provider_id: S.pid || S.p.routes?.[S.role] || 'demo',
      language: S.p.language || S.lang,
      ...(S.aiMode ? {mode: S.aiMode} : {}),
      max_tokens: S.max_tokens,
      ...(S.useSampling ? {temperature: S.temperature, top_p: S.top_p} : {}),
      excluded: [...S.excluded],
      pinned: [...S.pinned],
      semantic: !!S.semantic,
      retrieval: S.retrieval !== false,
      include_following_plan: !!S.includeNextPlan,
    },
    'compose'
  );
}
function memoryCategory(id) {
  if (id === 'passage') return T('Выделение','Selection');
  const values = {
    canon:['Утверждённый канон','Approved canon'], glossary:['Словарь','Glossary'],
    knowledge:['Что знают герои','Character knowledge'], relationship:['Отношения','Relationships'],
    thread:['Сюжетные линии','Plot threads'], timeline:['Хронология','Timeline'],
    rolling_macro:['Краткие сводки','Short recaps'], rolling_meso:['Подробные сводки','Detailed recaps'],
    question:['Открытые вопросы','Open questions'], outline_card:['Карточки плана','Outline cards'],
    previous:['Предыдущая сцена','Previous scene'], handoff:['Связки глав и томов','Chapter and volume handoffs'],
    retrieval:['Релевантные отрывки','Related excerpts'], current_tail:['Конец текущей сцены','Current scene ending'],
    current:['Текст текущей сцены','Current scene prose'],
  };
  return values[id] ? T(...values[id]) : T('Другие материалы','Other materials');
}
function memoryWarning(id) {
  const values = {
    stale_summary_withheld:['Устаревшие сводки не включены. После правок их нужно проверить заново.',
      'Outdated recaps were withheld. Review them again after editing the source scene.'],
    summary_without_source_hash:['У части сводок нет привязки к редакции сцены. Проверьте первоисточник.',
      'Some recaps are not linked to a source revision. Verify the source first.'],
    approved_fact_source_changed:['После утверждения факта его исходная сцена изменилась.',
      'A source scene changed after its fact was approved.'],
    possible_fact_collision:['В каноне есть факты, которые могут противоречить друг другу.',
      'Some canon facts may contradict each other.'],
    future_anchor_withheld:['Материалы более поздних сцен скрыты, чтобы не раскрыть события раньше времени.',
      'Material from later scenes was withheld to avoid revealing events too early.'],
    dangling_anchor:['У некоторых сведений больше нет исходной сцены.',
      'Some references no longer point to an existing scene.'],
    reveal_in_target:['Эти сведения впервые раскрываются здесь. Герои не знают их заранее.',
      'These details are first revealed here. Characters should not know them in advance.'],
    thread_overdue:['Есть линии, намеченные к развязке раньше этой сцены.',
      'Some plot threads were due to resolve before this scene.'],
    thread_due_here:['На эту сцену намечена развязка сюжетной линии.',
      'A plot-thread payoff is due in this scene.'],
    source_excerpt:['Часть источников включена отрывками, а не целиком.',
      'Some sources are included as excerpts rather than in full.'],
    intervening_empty_scene:['Между текущей и предыдущей написанной сценой есть пустая карточка.',
      'An empty scene card sits between this scene and the last written one.'],
    catalog_not_shortlisted:['Из большой подборки выбраны наиболее подходящие материалы.',
      'The shortlist contains only the most relevant material from a larger catalog.'],
    context_budget:['Некоторые материалы не помещаются в контекстное окно модели.',
      'Some material does not fit in the model’s context window.'],
    context_excluded:['Некоторые материалы исключены вручную.','Some material was excluded manually.'],
    mandatory_context_too_large:['Обязательный текст не помещается. Сократите контекст или выберите другое подключение.',
      'Required text does not fit. Reduce the context or choose another connection.'],
    required_manuscript_excluded:['Для переписывания нужен текст текущей сцены. Верните его в запрос.',
      'Rewriting requires the current scene text. Include it in the request.'],
    continuation_uses_exact_tail:['Для продолжения выбран точный конец сцены, а не весь её текст.',
      'Continuation uses the exact ending of the scene, not its entire text.'],
    book_outline_no_scene_prose:['В план книги не входят тексты сцен.','Planning a book does not send scene prose.'],
    approved_canon_not_all_included:['Внимание: в запрос входит не весь утверждённый канон.',
      'Not all approved canon fits in this request.'],
  };
  return values[id] ? T(...values[id]) : T('Проверьте состав контекста.','Review the context selection.');
}
function memoryPanel(report, notices = []) {
  if (!report) return null;
  const coverage = Object.entries(report.coverage || {}).filter(([,n])=>n.available>0);
  const sceneFor = id => scenes().find(x=>x.id===id);
  const previous = sceneFor(report.handoff?.previous_scene_id);
  const priorVolume = sceneFor(report.handoff?.prior_volume_scene_id);
  const orderedWarnings = [...(report.warnings || []),...notices.map(code=>({code}))].filter(
    (x,i,a)=>a.findIndex(y=>y.code===x.code)===i);
  return div('memory-summary',
    ph(T('Память книги','Book memory'),
      T('Источники для этого запроса. Память не дописывает канон и не заменяет сверку с рукописью.',
        'Sources for this request. Memory does not add to canon or replace checking the manuscript.')),
    div('chiprow',
      span('chip safe', T('Источников включено: ','Sources included: ')+fmt((report.selected_sources || []).length)),
      report.tokens?.remaining >= 0 &&
        span('chip',T('Остаток окна ≈ ','Context remaining ≈ ')+fmt(report.tokens.remaining)+T(' токенов',' tokens'))),
    (previous || priorVolume) && h('dl',{class:'memory-handoff'},
      previous && [h('dt',{},T('Переход из сцены','Previous scene')),h('dd',{},sceneRef(previous))],
      priorVolume && [h('dt',{},T('Связка с прошлым томом','Previous volume handoff')),h('dd',{},sceneRef(priorVolume))]),
    coverage.length > 0
      ? details(T('Материалы по разделам','Coverage by source'),h('dl',{class:'memory-coverage'},
          coverage.map(([key,n])=>[h('dt',{},memoryCategory(key)),
            h('dd',{},T('В запросе: ','Included: ')+fmt(n.included)+' / '+fmt(n.available))])))
      : h('p',{class:'small'},T('Для выбранной сцены пока нет записей памяти.',
          'There are no memory records for the selected scene yet.')),
    orderedWarnings.length>0 && details(T('Исключения и предупреждения','Omissions and warnings')+
      ' · '+fmt(orderedWarnings.length),
      h('ul',{class:'memory-warnings'},orderedWarnings.map(x=> h('li',{},
        memoryWarning(x.code),x.count>1&&span('chip',fmt(x.count)))))));
}
async function memoryOverviewDlg() {
  const p = S.p, s = scene(), current = overlayTicket();
  if (!p) return;
  await flush();
  if (!current()) return;
  const r = await api('memory_overview',{
    project_id:p.id,scene_id:s?.id, role:S.role,provider_id:S.pid || p.routes?.[S.role] || 'demo',
    ...(S.task.trim()?{task:S.task.trim()}:{}),
    ...(S.aiMode?{mode:S.aiMode}:{}), max_tokens:S.max_tokens,
    ...(S.pinned.length?{pinned:[...S.pinned]}:{}),
    ...(S.excluded.length?{excluded:[...S.excluded]}:{}),
    retrieval:S.retrieval!==false,semantic:!!S.semantic,include_following_plan:!!S.includeNextPlan,
  });
  if (!current()) return;
  return dlg(T('Материалы памяти','Story memory sources'),
    div('stack',notice(T('Отчёт собран на этом компьютере, без обращения к модели.',
      'This report was assembled on this computer without contacting a model.'),'good'),
      memoryPanel(r.memory_report)),{lg:true});
}
function contextLabel(item) {
  const id = item.id?.split(':')[0];
  const known = {
    book:['Книга','Book'], idea:['Замысел','Premise'], bible:['Библия истории','Story bible'],
    style:['Голос автора','Voice profile'], notes:['Заметки автора','Author notes'],
    'scene-meta':['Параметры сцены','Scene details'], brief:['Творческое задание','Creative brief'],
  };
  if(known[id]) return T(...known[id]);
  if(id==='skill') {
    const skill = (S.skills || []).find(x=>'skill:'+x.id===item.id) ||
      (S.p?.skills || []).find(x=>'skill:'+x.id===item.id);
    if(skill) return localName(skill);
  }
  return item.label;
}
function contextSource(it) {
  if (!it.source) return null;
  const marks = {
    legacy_unverified:['Редакция не проверена','Revision not verified'],
    verified_scene_hash:['Редакция сверена','Revision verified'],
    reveal_here:['Раскрыть в этой сцене','Reveal in this scene'],
    known:['Уже известно герою','Already known by character'],
    overdue:['Развязка просрочена','Payoff overdue'],
    due_here:['Развязка здесь','Payoff due here'],
    author:['Запись автора','Author record'],
    open:['Открытый вопрос','Open question'],
    planned:['Запланировано','Planned'],
  };
  return div('context-source chiprow', span('tag',memoryCategory(it.memory_category || it.source.kind)),
    marks[it.source.status] && span('tiny',T(...marks[it.source.status])),
    it.source.excerpt && span('tiny',T('Отрывок','Excerpt')),
    it.source.scene_id && (() => {
      const row = scenes().find(x=>x.id===it.source.scene_id);
      return row && span('small',sceneRef(row));
    })());
}
async function previewDialog(req, action = 'job', jobId = null, preloaded = null) {
  const permitted = overlayTicket();
  let c = preloaded || (await api('preview_context', req));
  if (!permitted()) return null;
  c = c.context || c;
  const requestId = crypto.randomUUID();
  const host = div('stack'),
    staged = {...req, excluded: [...(req.excluded || [])], pinned: [...(req.pinned || [])]};
  let dirty = false,
    d,
    consent,
    costOK;
  const paint = () => {
    host.replaceChildren();
    let percent = Math.round((100 * (c.estimated_tokens + c.output_tokens)) / Math.max(1, c.window));
    host.append(
      div(
        'spaced',
        pBadge(S.providers.find((x) => x.id === c.provider_id)),
        span('tag', roleName(c.role))
      ),
      div(
        'card',
        span('labelcap', T('Получатель и модель', 'Destination and model')),
        div('wrap', h('strong', {}, c.network === 'none' ? pvName({id: 'demo'}) : c.destination)),
        c.network !== 'none' && div('tiny mono', c.model)
      ),
      div(
        'grid3',
        metric(T('Ввод ≈ токенов', 'Input ≈ tokens'), fmt(c.estimated_tokens)),
        metric(T('Предел ответа', 'Output limit'), fmt(c.output_tokens)),
        metric(T('Цена ≈', 'Cost ≈'), currency(c.cost_usd))
      ),
      div(
        '',
        div(
          'spaced',
          span('tiny', T('Контекстное окно: ', 'Context window: ') + fmt(c.window)),
          span('tiny', percent + '%')
        ),
        h('progress', {
          class: 'meter',
          max: 100,
          value: Math.min(100, percent),
          'aria-label': T('Использование окна', 'Context utilization'),
        })
      )
    );
    if (!c.fits || !c.within_budget)
      host.append(
        notice(
          !c.fits
            ? T(
                'Контекст не помещается. Сократите запрос или исключите материалы.',
                'Context does not fit. Shorten the request or exclude materials.'
              )
            : T(
                'Превышен бюджет книги или для лимита не указаны цены.',
                'Book budget exceeded, or prices are missing for the configured limit.'
              )
        )
      );
    if (c.cost_warning)
      host.append(
        notice(
          T(
            'Достигнут заданный порог предупреждения. Резерв: ',
            'Configured spending warning reached. Reservation: '
          ) + currency(c.reserve_usd)
        )
      );
    if (c.network === 'cloud')
      host.append(
        h(
          'p',
          {class: 'note'},
          T(
            'Оценка не является счётом. Консервативный резерв запроса: ',
            'Estimate, not a bill. Conservative reservation: '
          ) +
            currency(c.reserve_usd) +
            T('. Уже зарезервировано для книги: ', '. Already reserved for this book: ') +
            currency(c.spend_reserved_usd)
        )
      );
    if (c.memory_report || c.notices?.length)
      host.append(c.memory_report ? memoryPanel(c.memory_report,c.notices || [])
        : div('stack tight',c.notices.map(code=>notice(memoryWarning(code)))));
    if (c.skill_conflicts?.length)
      host.append(
        notice(
          T('Конфликт групп навыков: ', 'Conflicting skill groups: ') +
            c.skill_conflicts.map((x) => x.group).join(', ')
        )
      );
    const items = div('stack tight'),
      dirtyMessage = notice(
        T(
          'Состав изменён. Пересоберите запрос и проверьте его снова.',
          'Selection changed. Rebuild and review the request again.'
        )
      );
    dirtyMessage.hidden = true;
    const refreshButton = btn(
      T('Пересобрать контекст', 'Rebuild context'),
      async () => {
        const update = await api('preview_context', staged);
        c = update.context || update;
        dirty = false;
        if (action === 'compose') {
          S.excluded = [...staged.excluded];
          S.pinned = [...staged.pinned];
        }
        paint();
        d.ok.disabled = !c.fits || !c.within_budget;
      },
      {icon: 'refresh', disabled: true}
    );
    for (const it of c.items || []) {
      const outer = div(
        'card',
        div('spaced', h('strong', {}, contextLabel(it)), span('tiny', '≈ ' + fmt(it.tokens))),
        div('tiny', it.included ? T('В запросе', 'Included')
          : it.reason === 'needs_pin' ? T('Добавить можно вручную','Pin to include')
          : it.reason === 'excluded' ? T('Исключено вручную','Excluded manually')
          : T('Не помещается в запрос','Does not fit in the request')),
        contextSource(it)
      );
      if (S.mode === 'studio' && action !== 'restart') {
        const included = tick(T('Включить', 'Include'), it.included),
          pin = tick(T('Закрепить', 'Pin'), it.pinned);
        const toggle = (which) => {
          if (which === 'pin' && pin.n.checked) included.n.checked = true;
          if (!included.n.checked) pin.n.checked = false;
          let exc = new Set(staged.excluded),
            pins = new Set(staged.pinned);
          if (included.n.checked) exc.delete(it.id);
          else exc.add(it.id);
          if (pin.n.checked) pins.add(it.id);
          else pins.delete(it.id);
          staged.excluded = [...exc];
          staged.pinned = [...pins];
          dirty = true;
          d.ok.disabled = true;
          refreshButton.disabled = false;
          dirtyMessage.hidden = false;
          if (consent) consent.n.checked = false;
          if (costOK) costOK.n.checked = false;
        };
        if (it.required) {
          included.n.disabled = true;
          included.n.title = T('Необходимый текст для этого режима','Required text for this mode');
        }
        included.n.addEventListener('change', () => toggle('include'));
        pin.n.addEventListener('change', () => toggle('pin'));
        outer.append(div('actions', included.el, pin.el));
      }
      outer.append(details(T('Текст блока', 'Block text'), h('div', {class: 'pre'}, it.text)));
      items.append(outer);
    }
    const exactData = details(
      T('Точный текст для модели', 'Exact text sent to the model'),
      h('pre', {class: 'pre'}, c.prompt || [c.system, c.user].join('\n\n'))
    );
    host.append(
      details(
        T('Состав контекста', 'Context items') +
          ' · ' +
          (c.items || []).filter((i) => i.included).length +
          '/' +
          (c.items || []).length,
        items
      ),
      ...(S.mode === 'studio' && action !== 'restart' ? [div('stack tight', dirtyMessage, refreshButton)] : []),
      exactData
    );
    consent = null;
    costOK = null;
    if (c.network === 'cloud') {
      consent = tick(
        T(
          'Отправить просмотренный текст и ключ этого подключения указанному провайдеру.',
          'Send the reviewed text and this connection’s credentials to the displayed provider.'
        ),
        false
      );
      consent.n.disabled = true;
      exactData.addEventListener('toggle', () => {
        if (exactData.open && !dirty) consent.n.disabled = false;
      });
      host.append(
        h(
          'p',
          {class: 'note'},
          T(
            'Откройте «Точный текст для модели», чтобы разрешить отправку.',
            'Open Exact text sent to the model before confirming the transfer.'
          )
        ),
        consent.el
      );
    }
    if (c.cost_warning) {
      costOK = tick(
        T('Подтверждаю указанный резерв расходов.', 'I approve the displayed cost reservation.'),
        false
      );
      host.append(costOK.el);
    }
  };
  d = dlg(T('Инспектор контекста', 'Context inspector'), host, {
    lg: true,
    kicker: T('До отправки · локальный просмотр', 'Before sending · local preview'),
    ok:
      action === 'restart'
        ? T('Запустить заново', 'Restart request')
        : c.network === 'none'
          ? T('Показать пример', 'Run rehearsal')
          : T('Отправить запрос', 'Send request'),
    save: async () => {
      if (dirty || !c.fits || !c.within_budget)
        throw Error(T('Пересоберите допустимый контекст.', 'Rebuild a valid request first.'));
      if (consent && !consent.n.checked)
        throw Error(
          T(
            'Откройте точный текст и подтвердите отправку указанному провайдеру.',
            'Confirm the transfer to this provider after opening the exact request text.'
          )
        );
      if (costOK && !costOK.n.checked)
        throw Error(T('Подтвердите резерв расходов.', 'Confirm the cost reservation.'));
      const data = {
        ...staged,
        request_id: requestId,
        context_hash: c.context_hash,
        cloud_confirmed: c.network === 'cloud' && consent.n.checked,
        cost_confirmed: !!costOK?.n.checked,
      };
      const r =
        action === 'workflow'
          ? await api('start_workflow_job', data)
          : action === 'restart'
            ? await api('resume_job', {
                job_id: jobId,
                request_id: requestId,
                context_hash: data.context_hash,
                cloud_confirmed: data.cloud_confirmed,
                cost_confirmed: data.cost_confirmed,
              })
            : await api('start_job', data);
      if (r.project) replaceProject(r.project);
      const submitted = r.job || r;
      trackJob(submitted, data);
      if (S.view === 'jobs') draw();
      note(
        c.network === 'none'
          ? T('Репетиция началась.', 'Rehearsal started.')
          : T('Запрос запущен. Можно продолжать писать.', 'Request started. You can keep writing.')
      );
    },
  });
  paint();
  d.ok.disabled = !c.fits || !c.within_budget;
  return d;
}
const watchedJobs = new Map(), deferredJobProjects = new Set();
const runningJob = j => ['running','cancelling','queued'].includes(j?.state);
const jobWatchVisible = entry => !document.hidden && S.p?.id === entry.project_id && S.view !== 'library';
const jobWatchDelay = entry => {
  const stream = document.querySelector('[data-job-stream="' + entry.id + '"]');
  return stream?.closest('details')?.open ? 650
    : ['jobs','studio','mentor'].includes(S.view) ? 1400 : 3750;
};
function refreshJobPolling(immediate = false) {
  for (const w of watchedJobs.values()) {
    if (!jobWatchVisible(w.entry) || immediate) {
      clearTimeout(w.timer);
      w.timer = null;
    }
    if (!w.timer && !w.inFlight && jobWatchVisible(w.entry))
      w.timer = setTimeout(w.poll, immediate ? 0 : jobWatchDelay(w.entry));
  }
  const pid = S.p?.id;
  if (immediate && pid && !document.hidden && S.view !== 'library' && deferredJobProjects.delete(pid))
    api('open_project',{id:pid}).then((r) => {
      if (S.p?.id !== pid) return;
      replaceProject(r.project);
      renderJobRows();
    }).catch(() => deferredJobProjects.add(pid));
}
document.addEventListener('visibilitychange',() => refreshJobPolling(true));
window.addEventListener('pagehide',() => {
  for(const w of watchedJobs.values()) { clearTimeout(w.timer); w.timer = null; }
});

function trackJob(j, req, options = {}) {
  if (!j?.id || !j?.project_id) return;
  const existing = S.jobs.get(j.id);
  if (existing) {
    Object.assign(existing, j);
    refreshJobPolling(true);
    return;
  }
  const origin = {nav:viewClock.serial, book:S.p?.id, view:S.view, tab:S.studioTab, lang:S.lang};
  const entry = {...j};
  const w = {entry, timer:null, inFlight:false, failures:0};
  S.jobs.set(j.id, entry);
  S.lastJob = entry;
  rememberJob(entry);
  const keepSurface = () => jobWatchVisible(entry) && ['studio','mentor','book','jobs'].includes(S.view);
  const canOpen = () =>
    !options.observe && S.view !== 'write' &&
    origin.nav === viewClock.serial &&
    origin.view === S.view &&
    origin.lang === S.lang &&
    origin.book === S.p?.id &&
    origin.tab === S.studioTab &&
    S.view !== 'jobs' &&
    !document.querySelector('dialog[open]') &&
    !document.activeElement?.matches('textarea,input,select');
  const paint = () => {
    if (!keepSurface()) return;
    if (S.view === 'jobs') {
      renderJobRows(entry.id);
      return;
    }
    const card = $('#job-card');
    if (!card || card.dataset.jobCard !== j.id) return;
    const stream = card.querySelector('[data-job-stream]');
    if (stream) {
      const shown = entry.partial || '…';
      if (stream.closest('details').open && stream.textContent !== shown)
        stream.textContent = shown;
    }
    const phaseChanged = card.dataset.jobPhase !== [entry.state,entry.phase,entry.can_cancel].join(':');
    if (!phaseChanged) return;
    const active = card.contains(document.activeElement);
    const next = jobCard();
    if (next) {
      const stillOpen = next.querySelector('details');
      if (stillOpen && stream?.closest('details').open) stillOpen.open = true;
      card.replaceWith(next);
      if (active) (next.querySelector('button:not(:disabled)') || next.querySelector('summary'))?.focus({preventScroll:true});
    }
  };
  if (!options.observe && keepSurface() && S.view !== 'jobs') draw();
  const finish = async () => {
    watchedJobs.delete(j.id);
    S.jobs.delete(j.id);
    editorJobStatus();
    delete entry.partial;
    S.lastJob = entry;
    if (document.hidden || S.view === 'library' || S.p?.id !== entry.project_id) {
      if (entry.state === 'done' || entry.workflow_id) deferredJobProjects.add(entry.project_id);
      return;
    }
    try {
      if (entry.state === 'done' || entry.workflow_id) {
        const x = await api('open_project',{id:entry.project_id});
        if (S.p?.id !== entry.project_id || document.hidden) {
          deferredJobProjects.add(entry.project_id);
          return;
        }
        replaceProject(x.project);
        editorJobStatus();
        const proposal = x.project.proposals.find(p => p.id === entry.proposal_id);
        if (keepSurface() && entry.state === 'done') {
          if (S.studioTab === 'arena' && proposal?.kind === 'scene')
            S.arenaIds = [proposal.id,...(S.arenaIds || []).filter(v => v !== proposal.id)].slice(0,3);
          if (canOpen()) {
            draw();
            if (proposal) await reviewProposal(proposal);
          } else if (S.studioTab === 'arena' && S.view === 'studio' &&
            !document.querySelector('dialog[open]') && !document.activeElement?.matches('input,textarea,select'))
            draw();
          else paint();
        } else paint();
      } else paint();
      if (!options.observe && (keepSurface() || S.view === 'write')) note(
        entry.state === 'done' ?
          T('Предложение готово. Рукопись не изменена.','Proposal ready. The manuscript is unchanged.')
          : entry.state === 'cancelled'
            ? T('Запрос остановлен.','Request stopped.')
            : T('Запрос не завершён. Откройте журнал запросов.','The request did not complete. Open the Jobs log.'),
        entry.state === 'error'
      );
    } catch (e) {
      if (keepSurface()) note(e.message,true);
    }
  };
  w.poll = async () => {
    w.timer = null;
    if (w.inFlight || !jobWatchVisible(entry)) return;
    w.inFlight = true;
    try {
      const fresh = (await api('get_job',{job_id:j.id})).job;
      w.failures = 0;
      if (entry.state === 'cancelling' && ['running','queued'].includes(fresh.state)) return;
      Object.assign(entry,fresh);
      rememberJob(entry);
      if (runningJob(entry)) paint();
      else await finish();
    } catch {
      w.failures++;
      if (w.failures >= 4) {
        watchedJobs.delete(j.id);
        S.jobs.delete(j.id);
        if (keepSurface()) note(T(
          'Не удалось обновить состояние. Проверьте раздел запросов.',
          'Could not refresh this request. Refresh it from AI jobs.'),true);
      }
    } finally {
      w.inFlight = false;
      if (watchedJobs.has(j.id) && jobWatchVisible(entry))
        w.timer = setTimeout(w.poll, Math.max(w.failures * 1300, jobWatchDelay(entry)));
    }
  };
  watchedJobs.set(j.id,w);
  refreshJobPolling(true);
}
function jobCard() {
  const j =
    [...S.jobs.values()].find((x) => x.project_id === S.p?.id) ||
    (S.lastJob?.project_id === S.p?.id ? S.lastJob : null);
  if (!j) return null;
  const states = {
    running: T('Модель отвечает…', 'Response in progress…'),
    cancelling: T('Остановка…', 'Stopping…'),
    cancelled: T('Остановлено', 'Stopped'),
    queued: T('В очереди', 'Queued'),
    interrupted: T('Прерван', 'Interrupted'),
    error: T('Запрос не завершён', 'Request failed'),
    done: T('Предложение готово', 'Proposal ready'),
    recoverable: T('Ответ ожидает сохранения','Answer ready to save'),
  };
  const active = ['running', 'cancelling', 'queued'].includes(j.state);
  const card = div(
    'mini-panel white',
    span('labelcap', T('Последний запрос', 'Latest request')),
    h('h3', {}, states[j.state]),
    active && phaseTrack(j),
    active && span('small',jobPhase(j)[1]),
    active &&
      details(
        T('Показать ответ по мере получения', 'Show streaming response'),
        h('pre', {class: 'pre', 'data-job-stream': j.id}, j.partial || '…')
      ),
    (j.error || j.error_code) && h('p', {class: 'danger-text wrap'}, jobErrorLabel(j)),
    active
      ? btn(
          T('Остановить', 'Stop request'),
          async () => {
            const r = await api('cancel_job', {job_id: j.id});
            Object.assign(j, r.job);
            rememberJob(j);
            refreshJobPolling(true);
          },
          {icon: 'stop', class: 'slim', disabled: j.state === 'cancelling' || j.can_cancel === false}
        )
      : j.state === 'done'
        ? btn(
            T('Открыть предложение', 'Open proposal'),
            () => {
              const x = (S.p.proposals || []).find((q) => q.id === j.proposal_id);
              if (x) return reviewProposal(x);
            },
            {icon: 'eye', class: 'slim'}
          )
        : j.state === 'recoverable'
          ? btn(T('Сохранить полученный ответ', 'Save received answer'), () => retryStoredAnswer(j), {
              icon: 'file',
              class: 'slim soft',
            })
          : j.restartable !== false
            ? btn(T('Повторить с начала', 'Restart from beginning'), () => restartFromLedger(j), {
                icon: 'refresh',
                class: 'slim',
              })
            : null
  );
  card.id = 'job-card';
  card.dataset.jobCard = j.id;
  card.dataset.jobPhase = [j.state,j.phase,j.can_cancel].join(':');
  card.querySelector('details')?.addEventListener('toggle', e => {
    if (e.currentTarget.open) refreshJobPolling(true);
  });
  return card;
}
function proposalsView() {
  const data = [...(S.p.proposals || [])].reverse();
  return div(
    'panel',
    ph(
      T('Редакторский лоток', 'Review tray'),
      T(
        'Принятые и отклонённые варианты сохраняются здесь вместе с исходной версией.',
        'Accepted and rejected versions remain here alongside their original text.'
      )
    ),
    data.length
      ? data.map((x) =>
          div(
            'list-row',
            span('swatch', icon(x.kind === 'scene' ? 'write' : x.kind === 'canon' ? 'bible' : 'file')),
            div(
              'list-content',
              div('chiprow', badge(x.status), span('tiny', roleName(x.role))),
              h(
                'h3',
                {},
                x.kind === 'outline' ? T('План книги', 'Book outline') : nameFor(x.scene_id) || S.p.title
              ),
              h('p', {class: 'small'}, compact(x.task, 118))
            ),
            btn(T('Сравнить', 'Compare'), () => reviewProposal(x), {icon: 'compare', class: 'slim'})
          )
        )
      : guidance(
          T('Предложений пока нет', 'No proposals yet'),
          T(
            'После репетиции или запроса к модели результат появится здесь для проверки.',
            'Run a rehearsal or send a model request. The result appears here for review.'
          )
        )
  );
}
async function reviewProposal(candidate) {
  if (!candidate) return;
  const permitted = overlayTicket(),
    pid = S.p.id;
  let x = candidate,
    checkFailed = false;
  if (candidate.status === 'pending') {
    await flush();
    try {
      x =
        (await api('get_proposal', {project_id: pid, proposal_id: candidate.id})).proposal || candidate;
    } catch {
      checkFailed = true;
    }
  }
  if (!permitted() || S.p?.id !== pid) return;
  const edits = x.changes || [],
    pending = x.status === 'pending',
    outline = x.kind === 'outline',
    stale = x.stale || checkFailed,
    chosen = new Set(pending ? [] : x.selected || []),
    box = div('stack'),
    checks = [];
  let d;
  const usable = edits.filter((v) => !outline || v.available !== false);
  const list = div('stack tight'),
    line = div('review-select-count'),
    result = div('stack tight');
  line.setAttribute('role', 'status');
  const type = (k) =>
    ({
      paragraph: T('Абзац', 'Paragraph'),
      passage: T('Выделенный фрагмент','Selected passage'),
      fact: T('Факт для канона', 'Canon fact'),
      question: T('Вопрос', 'Question'),
      macro: T('Краткая сводка', 'Macro summary'),
      meso: T('Подробная сводка', 'Meso summary'),
      issue: T('Замечание', 'Issue'),
      note: t('notes'),
    })[k] || t(k);
  const kind =
    x.provenance === 'manual' || x.provider_id === 'author'
      ? T('Авторский план', 'Author outline')
      : outline
        ? T('Предложение структуры', 'Outline proposal')
        : roleName(x.role);
  const leading = x.mode === 'passage'
    ? T('Будет заменён только выделенный фрагмент. Перед записью сохранится копия сцены.',
      'Only the selected passage will be replaced. A snapshot is saved first.')
    : outline
    ? T(
        'Выберите только нужные сцены. Студия добавит карточки с тактами; существующий текст, персонажи и канон не изменятся.',
        'Select only the scenes you want. The studio adds outline cards with beats; existing prose, characters and canon are unchanged.'
      )
    : x.kind === 'scene'
      ? T(
          'Принятие изменяет только отмеченные абзацы. До записи сохраняется снимок версии.',
          'Acceptance changes only selected paragraphs. A snapshot is saved first.'
        )
      : x.kind === 'notes'
        ? T(
            'Выбранные абзацы добавятся только в заметки. Рукопись останется прежней.',
            'Selected paragraphs go to notes only. The manuscript stays unchanged.'
          )
        : T(
            'Только отмеченные факты будут утверждены в каноне; сводки и вопросы сохраняются отдельно.',
            'Only selected facts become approved canon; summaries and questions are stored separately.'
          );
  box.append(
    div(
      'review-top',
      div('chiprow', badge(x.status), span('tag', kind), span('tiny', nameFor(x.scene_id))),
      h(
        'h3',
        {class: 'review-heading'},
        outline
          ? T('Тома, главы и сцены к добавлению', 'Volumes, chapters and scenes to add')
          : x.kind === 'scene'
            ? T('Решение по рукописи', 'Decide what changes in the manuscript')
            : T('Решение по заметкам и памяти', 'Decide what to keep')
      ),
      h('p', {class: 'note'}, leading)
    )
  );
  if (outline && x.reuses_opening_slot)
    box.append(
      notice(
        T(
          'Чистая стартовая карточка может быть использована для одной из выбранных сцен. Написанный текст не заменяется.',
          'The unused opening slot may become one selected scene. Existing writing is never replaced.'
        )
      )
    );
  if (x.parse_warning)
    box.append(
      notice(
        T(
          'Ответ не соответствует структуре. Он сохранён как предложение для заметок.',
          'The response did not follow the expected format. It is saved as a reviewable note.'
        )
      )
    );
  if (stale)
    box.append(
      notice(
        checkFailed
          ? T(
              'Не удалось сверить текущую версию. Закройте сравнение и попробуйте повторно.',
              'Could not verify the current version. Close this review and try again.'
            )
          : T(
              'Исходные материалы изменились. Старое предложение нельзя применить поверх новой версии.',
              'The source material changed. This proposal cannot be applied over the newer version.'
            )
      )
    );
  const refresh = () => {
    line.textContent =
      fmt(chosen.size) +
      ' / ' +
      fmt(usable.length) +
      ' ' +
      (outline ? T('сцен выбрано', 'scenes selected') : T('правок выбрано', 'changes selected'));
    for (const [v, n, node] of checks) {
      n.checked = chosen.has(v.index);
      node.classList.toggle('review-row-selected', n.checked);
    }
    if (pending && d?.ok)
      d.ok.disabled =
        stale || (edits.length > 0 && chosen.size === 0) || (outline && usable.length === 0);
    if (x.kind === 'scene') {
      const preview = selectedProse(x, chosen);
      result.replaceChildren(
        preview !== null
          ? div('prose pre', preview || T('(пусто)', '(empty)'))
          : h(
              'p',
              {class: 'note'},
              T(
                'Сверьтесь с парами «До» и «После»: предварительная сборка недоступна для старого предложения.',
                'Use the Before/After pairs: combined preview is unavailable for this older proposal.'
              )
            )
      );
    }
  };
  for (const v of edits) {
    const sc = v.scene || {},
      can = pending && !stale && (!outline || v.available !== false),
      label = outline ? sc.title || v.new : type(v.type) + ' ' + (v.index + 1);
    const c = tick(label, chosen.has(v.index), (yes) => {
      if (yes) chosen.add(v.index);
      else chosen.delete(v.index);
      refresh();
    });
    c.n.disabled = !can;
    const nodes = outline
      ? div(
          'card',
          div(
            'chiprow',
            span('chip', labelPart('volume', sc.volume)),
            span('chip', labelPart('chapter', sc.chapter))
          ),
          sc.beats && safeNote(sc.beats),
          sc.pov && div('small', T('Точка зрения: ', 'Point of view: ') + sc.pov),
          v.available === false &&
            notice(
              T(
                'Сцена с этим названием уже существует в этой главе.',
                'A scene with this title already exists in this chapter.'
              )
            )
        )
      : comparison(v.old, v.new);
    const node = div('diff-row', h('header', {}, c.el), nodes);
    checks.push([v, c.n, node]);
    list.append(node);
  }
  if (pending && usable.length && !stale)
    box.append(
      div(
        'review-rail',
        line,
        btn(
          T('Выбрать всё', 'Select all'),
          () => {
            usable.forEach((v) => chosen.add(v.index));
            refresh();
          },
          {class: 'slim'}
        ),
        btn(
          T('Снять всё', 'Select none'),
          () => {
            chosen.clear();
            refresh();
          },
          {class: 'slim'}
        )
      )
    );
  if (!edits.length)
    box.append(
      notice(T('Текст совпадает с исходным, правок нет.', 'The text matches the original; no changes.'))
    );
  else box.append(list);
  if (x.kind === 'scene')
    box.append(details(T('Рукопись после выбранных правок', 'Manuscript with selected edits'), result));
  if (!outline)
    box.append(
      details(
        T('Полный оригинал и результат', 'Full original and result'),
        comparison(x.before, x.after || x.text)
      )
    );
  if (outline && pending && stale && !checkFailed)
    box.append(
      btn(
        T('Пересобрать план без модели', 'Recheck outline without a model'),
        async () => {
          const r = await api('rebase_outline', {
            project_id: pid,
            proposal_id: x.id,
            expected_revision: S.p.revision,
          });
          replaceProject(r.project);
          d.close();
          draw();
          await reviewProposal(r.proposal);
        },
        {icon: 'refresh', class: 'soft'}
      )
    );
  if (!outline && x.mode !== 'passage' && pending && stale && !checkFailed && x.task)
    box.append(
      btn(
        T('Подготовить новый запрос', 'Prepare a fresh request'),
        async () => {
          d.close();
          Object.assign(S, {
            role: x.role,
            task: x.task,
            aiMode: x.mode || '',
            pid: '',
            pinned: [],
            excluded: [],
            studioTab: 'compose',
          });
          if (scenes().some((s) => s.id === x.scene_id)) S.sid = x.scene_id;
          await go(S.mode === 'mentor' ? 'mentor' : 'studio');
        },
        {icon: 'refresh', class: 'soft'}
      )
    );
  const reject = btn(
    t('reject'),
    async () => {
      await flush();
      const r = await api('reject_proposal', {project_id: pid, proposal_id: x.id});
      replaceProject(r.project);
      d.close();
      draw();
      note(
        T('Предложение отклонено. Рукопись не изменена.', 'Proposal rejected. Manuscript unchanged.')
      );
    },
    {class: 'danger'}
  );
  d = dlg(
    outline ? T('Утвердить план сцен', 'Review scene plan') : T('Сравнение правок', 'Review changes'),
    box,
    {
      lg: true,
      kicker: T('Решение автора', 'Author approval'),
      cancelTitle: T('Вернуться позже', 'Decide later'),
      onidle: refresh,
      ...(pending
        ? {
            extras: [reject],
            ok: outline
              ? T('Добавить выбранные сцены', 'Add selected scenes')
              : edits.length
                ? T('Принять выбранное', 'Accept selected')
                : T('Отметить просмотренным', 'Mark reviewed'),
            save: async () => {
              if (stale || (edits.length && !chosen.size)) return false;
              await flush();
              let r;
              try {
                r = await api('apply_proposal', {
                  project_id: pid,
                  proposal_id: x.id,
                  selected: [...chosen],
                });
              } catch (e) {
                if (e.code === 'conflict') {
                  d.close();
                  await reviewProposal(x);
                  return false;
                }
                throw e;
              }
              replaceProject(r.project);
              S.draft = null;
              if (outline && r.added_scene_ids?.length) {
                S.view = 'book';
                S.sid = r.added_scene_ids[0];
                rememberWhere();
                const sc = scene();
                if (sc) {
                  outlineStates.set(outlineKey('v', String(sc.volume)), true);
                  outlineStates.set(outlineKey('c', String(sc.volume), String(sc.chapter)), true);
                }
              }
              draw();
              note(
                outline
                  ? T('Добавлено сцен: ', 'Scenes added: ') +
                      fmt(r.added_scene_ids?.length || chosen.size)
                  : T('Выбранные изменения приняты.', 'Selected changes accepted.')
              );
            },
          }
        : {}),
    }
  );
  refresh();
  return d;
}
const workflowState = (s) =>
  ({
    ready: T('Следующий шаг готов', 'Ready for next step'),
    paused: T('На паузе', 'Paused'),
    generating: T('Выполняется', 'Running'),
    awaiting_review: T('Решение автора', 'Needs author review'),
    completed: T('Завершена', 'Completed'),
  })[s] || s;
function pipelineView() {
  const p = S.p,
    flow = p.pipeline || [],
    work = [...(p.workflows || [])].reverse();
  return div(
    'stack',
    div(
      'panel',
      ph(
        T('Редактор цепочки', 'Pipeline editor'),
        T(
          'Между каждой парой ролей есть остановка для автора. Изменения шаблона применятся только к новым цепочкам.',
          'The author reviews every handoff. Template changes apply to new pipeline runs only.'
        ),
        btn(T('Изменить этапы', 'Edit stages'), pipelineEdit, {icon: 'studio'})
      ),
      div(
        'flow',
        flow.map((r, i) =>
          div(
            'step',
            span('tiny', String(i + 1).padStart(2, '0')),
            h('strong', {}, roleName(r)),
            span('tiny', T('Проверка автора', 'Author review'))
          )
        )
      ),
      div(
        'actions split-section',
        btn(T('Запустить цепочку', 'Start pipeline'), pipelineStart, {icon: 'play', class: 'primary'})
      )
    ),
    div(
      'panel',
      ph(T('Запуски', 'Pipeline runs')),
      work.length
        ? work.map((w) => {
            const state = w.status,
              chosen = w.stages[Math.min(w.stage, w.stages.length - 1)],
              sc = nameFor(w.scene_id);
            const next = async () => {
              if (state === 'awaiting_review') {
                const q = (p.proposals || []).find((x) => x.id === w.proposal_id);
                if (q) reviewProposal(q);
                return;
              }
              const route = p.routes?.[chosen] || 'demo';
              return previewDialog(
                {
                  project_id: p.id,
                  workflow_id: w.id,
                  scene_id: w.scene_id,
                  role: chosen,
                  task: w.task,
                  provider_id: route,
                  language: p.language,
                  max_tokens: p.settings?.max_tokens || 1500,
                },
                'workflow'
              );
            };
            return div(
              'list-row',
              div(
                'list-content',
                span('chip', workflowState(state)),
                h('h3', {}, sc),
                div(
                  'small',
                  Math.min(w.stage + 1, w.stages.length) +
                    ' / ' +
                    w.stages.length +
                    ' · ' +
                    roleName(chosen)
                )
              ),
              state !== 'completed' &&
                state !== 'generating' &&
                btn(
                  state === 'awaiting_review'
                    ? T('Рассмотреть', 'Review stage')
                    : T('Проверить и продолжить', 'Inspect next stage'),
                  next,
                  {icon: 'next', class: 'slim'}
                ),
              state === 'generating' &&
                btn(
                  T('Вернуть на паузу', 'Recover as paused'),
                  () =>
                    confirmIt(
                      T('Восстановить прерванный этап?', 'Recover an interrupted stage?'),
                      T(
                        'Используйте это после закрытия студии во время запроса. Для активного запроса результат может не сохраниться.',
                        'Use after a shutdown interrupted a request. Recovering a still-active request may discard its result.'
                      ),
                      T('На паузу', 'Pause stage'),
                      async () => {
                        const r = await api('recover_workflow', {project_id: p.id, workflow_id: w.id});
                        replaceProject(r.project);
                        draw();
                      }
                    ),
                  {class: 'slim'}
                )
            );
          })
        : guidance(
            T('Цепочка ещё не запускалась', 'No pipeline runs yet'),
            T(
              'Выберите сцену и общую задачу. Перед каждым запросом вы увидите его контекст.',
              'Choose a scene and a shared task. Inspect context before each model request.'
            )
          )
    )
  );
}
function pipelineEdit() {
  const p = S.p,
    stages = [...(p.pipeline || [])],
    rows = div('stack tight'),
    role = select(roleOpts(), 'writer');
  function render() {
    rows.replaceChildren(
      ...stages.map((k, i) =>
        div(
          'list-row',
          span('knum', i + 1),
          span('list-content', roleName(k)),
          btn(
            T('Выше', 'Move up'),
            () => {
              [stages[i - 1], stages[i]] = [stages[i], stages[i - 1]];
              render();
            },
            {icon: 'up', iconOnly: true, disabled: i === 0}
          ),
          btn(
            T('Ниже', 'Move down'),
            () => {
              [stages[i + 1], stages[i]] = [stages[i], stages[i + 1]];
              render();
            },
            {icon: 'bottom', iconOnly: true, disabled: i === stages.length - 1}
          ),
          btn(
            t('remove'),
            () => {
              stages.splice(i, 1);
              render();
            },
            {icon: 'trash', iconOnly: true}
          )
        )
      )
    );
  }
  render();
  return dlg(
    T('Этапы цепочки', 'Pipeline stages'),
    div(
      'stack',
      rows,
      field(t('role'), role),
      btn(
        T('Добавить этап', 'Add stage'),
        () => {
          if (stages.length >= 25) throw Error(T('Не более 25 этапов.', 'Up to 25 stages.'));
          stages.push(role.value);
          render();
        },
        {icon: 'plus'}
      )
    ),
    {
      save: async () => {
        if (!stages.length) throw Error(T('Нужен хотя бы один этап.', 'Add at least one stage.'));
        await saveMeta({pipeline: stages}, p.revision);
        draw();
      },
    }
  );
}
function pipelineStart() {
  const p = S.p,
    s = select(sOptions(), scene()?.id),
    task = area(S.task || p.idea || '', {required: true, rows: 4, maxlength: 24000});
  return dlg(
    T('Новый запуск цепочки', 'New pipeline run'),
    div(
      'stack',
      field(t('scene'), s),
      field(T('Общая задача для ролей', 'Shared brief for the roles'), task),
      notice(
        T(
          'Сейчас сохраняется план. Модель не вызывается, пока вы не проверите первый запрос.',
          'This saves the run plan. No model is called until you inspect the first request.'
        )
      )
    ),
    {
      ok: t('create'),
      save: async () => {
        const r = await api('start_workflow', {
          project_id: p.id,
          scene_id: s.value,
          task: task.value.trim(),
          stages: p.pipeline,
        });
        replaceProject(r.project);
        draw();
      },
    }
  );
}
function rolesView() {
  const p = S.p,
    custom = new Map((p.custom_roles || []).map((r) => [r.id, r]));
  return div(
    'panel',
    ph(
      T('Команда книги', 'Book team'),
      T(
        'Встроенные роли имеют рабочие инструкции. Сделайте авторскую копию, чтобы изменить их под книгу.',
        'Built-in roles have operating instructions. Make a custom copy to adapt them for this book.'
      ),
      btn(T('Новая роль', 'New role'), () => roleEdit(), {icon: 'plus', class: 'primary'})
    ),
    roleOpts().map(([id, name]) => {
      const r = custom.get(id) || S.roles.find((x) => x.id === id);
      return div(
        'list-row',
        div(
          'list-content',
          h('strong', {}, name),
          div(
            'tiny',
            pvName(S.providers.find((x) => x.id === (p.routes?.[id] || 'demo'))) +
              ' · ' +
              t(r?.kind || 'notes')
          )
        ),
        btn(
          custom.has(id) ? t('edit') : T('Инструкция', 'Instructions'),
          () => roleEdit(r, !custom.has(id)),
          {icon: 'file', class: 'slim'}
        )
      );
    })
  );
}
function roleEdit(r = {}, builtin = false) {
  const p = S.p,
    name = inp(r.name ? localName(r) + (builtin ? ' · ' + T('моя версия', 'my version') : '') : '', {
      required: true,
      maxlength: 200,
    }),
    ins = area(r.instructions || '', {rows: 8, required: true, maxlength: 15000}),
    k = select(
      [
        ['scene', t('scene')],
        ['notes', t('notes')],
        ['canon', t('canon')],
        ['summary', t('summary')],
      ],
      r.kind || 'notes'
    );
  return dlg(
    builtin ? T('Авторская копия роли', 'Custom copy of role') : T('Роль книги', 'Book role'),
    div(
      'stack',
      builtin &&
        notice(
          T(
            'Изменения создадут отдельную роль в этой книге. Встроенный оригинал останется прежним.',
            'Saving creates a separate role in this book. The built-in original remains unchanged.'
          )
        ),
      field(t('title'), name),
      field(T('Вид предложения', 'Proposal type'), k),
      field(T('Рабочая инструкция', 'Operating instruction'), ins)
    ),
    {
      lg: true,
      ok: builtin ? T('Создать свою копию', 'Create custom copy') : t('save'),
      save: async () => {
        const obj = {
            ...(!builtin && r.id ? {id: r.id} : {}),
            name: name.value.trim(),
            kind: k.value,
            instructions: ins.value.trim(),
          },
          arr = [...(p.custom_roles || [])],
          i = arr.findIndex((x) => x.id === obj.id);
        if (i >= 0) arr[i] = obj;
        else arr.push(obj);
        await saveMeta({custom_roles: arr}, p.revision);
        draw();
      },
    }
  );
}
function arenaView() {
  const p = S.p,
    target = scene();
  if (!target)
    return guidance(
      T('Нужна сцена', 'Choose a scene'),
      T('Добавьте сцену в рукопись.', 'Add a scene to the manuscript.')
    );
  const available = [...(p.proposals || [])]
    .reverse()
    .filter((x) => x.kind === 'scene' && x.status === 'pending' && x.scene_id === target.id);
  const sc = select(sOptions(), target.id, (v) => {
    S.sid = v;
    S.draft = null;
    S.arenaIds = [];
    draw();
  });
  if (!Array.isArray(S.arenaIds)) S.arenaIds = [];
  const accepted = new Set(available.map((x) => x.id));
  S.arenaIds = S.arenaIds.filter((x) => accepted.has(x)).slice(0, 3);
  if (!S.arenaIds.length) S.arenaIds = available.slice(0, 3).map((x) => x.id);
  const list = available.filter((x) => S.arenaIds.includes(x.id));
  const req = (i) => {
    const tasks = [
      T(
        'Сделай сдержанную версию сцены с упором на поступок и подтекст.',
        'Write a restrained version focused on action and subtext.'
      ),
      T(
        'Создай иной вариант той же сцены: поставь в центр конфликт желаний.',
        'Write a distinct version of the same scene focused on conflicting desires.'
      ),
      T(
        'Предложи иной темп: задержи важный ответ и оставь один сильный образ.',
        'Try another pace: delay one important answer and leave one vivid image.'
      ),
    ];
    const provider = select(pvChoices(), p.routes?.writer || 'demo'),
      a = area(tasks[i % 3], {required: true, rows: 4, maxlength: 24000});
    return dlg(
      T('Подготовить вариант', 'Prepare a variant') + ' ' + (i + 1),
      div(
        'stack',
        field(t('provider'), provider),
        field(T('Тон и задача', 'Tone and brief'), a),
        notice(
          T(
            'Этот вариант пройдёт отдельную проверку контекста и стоимости. Не принимайте его до сравнения.',
            'Inspect this variant’s own context and cost. Leave it pending until you compare drafts.'
          )
        )
      ),
      {
        ok: T('К проверке контекста', 'Inspect this variant'),
        save: async () => {
          await previewDialog(
            {
              project_id: p.id,
              scene_id: target.id,
              role: 'writer',
              task: a.value.trim(),
              provider_id: provider.value,
              language: p.language,
              variant: i % 3,
            },
            'job'
          );
        },
      }
    );
  };
  const picks = [],
    ordered = div('stack tight'),
    chosen = new Set();
  let assemble;
  function paintPicks() {
    ordered.replaceChildren(
      ...(picks.length
        ? picks.map((v, i) =>
            div(
              'list-row',
              span('knum', i + 1),
              span('list-content small', compact(v.text, 90)),
              btn(
                T('Выше', 'Move up'),
                () => {
                  [picks[i - 1], picks[i]] = [picks[i], picks[i - 1]];
                  paintPicks();
                },
                {icon: 'up', iconOnly: true, disabled: i === 0}
              ),
              btn(
                T('Убрать', 'Remove'),
                () => {
                  picks.splice(i, 1);
                  chosen.delete(v.key);
                  v.n.disabled = false;
                  paintPicks();
                },
                {icon: 'close', iconOnly: true}
              )
            )
          )
        : [
            h(
              'p',
              {class: 'note'},
              T(
                'Добавляйте абзацы в том порядке, в котором хотите их читать.',
                'Add paragraphs in the order you want to read them.'
              )
            ),
          ])
    );
    if (assemble) assemble.disabled = !picks.length;
  }
  const columns = div(
    list.length === 3 ? 'grid3' : 'grid2',
    list.map((x, idx) => {
      const ps = x.paragraphs || String(x.after || '').split(/\n\s*\n/);
      return div(
        'card',
        span('labelcap', T('Вариант ', 'Draft ') + (idx + 1)),
        h('h3', {}, pvName(S.providers.find((v) => v.id === x.provider_id))),
        h('p', {class: 'tiny'}, compact(x.task, 110)),
        h('hr', {class: 'paper-rule'}),
        ps.map((text, i) => {
          const key = x.id + '-' + i;
          let n = btn(
            T('В сборку', 'Add paragraph'),
            () => {
              if (chosen.has(key)) return;
              chosen.add(key);
              n.disabled = true;
              picks.push({proposal_id: x.id, index: i, text, key, n});
              paintPicks();
            },
            {icon: 'plus', class: 'slim'}
          );
          return div(
            'stack tight',
            div('diff-text', text),
            div('actions', span('tiny', '¶ ' + (i + 1)), n),
            h('hr', {class: 'paper-rule'})
          );
        })
      );
    })
  );
  assemble = btn(
    T('Создать предложение из абзацев', 'Create proposal from paragraphs'),
    async () => {
      const r = await api('assemble_arena', {
        project_id: p.id,
        picks: picks.map(({proposal_id, index}) => ({proposal_id, index})),
      });
      replaceProject(r.project);
      draw();
      reviewProposal(r.proposal);
    },
    {icon: 'compare', class: 'primary', disabled: true}
  );
  paintPicks();
  return div(
    'stack',
    div(
      'panel',
      ph(
        T('Арена версий', 'Draft arena'),
        T(
          'Подготовьте 2–3 разных варианта одной неизменённой сцены. Сравните их и соберите текст по абзацам.',
          'Create 2–3 alternatives of the same unchanged scene. Compare them and assemble a draft paragraph by paragraph.'
        )
      ),
      field(t('scene'), sc),
      div(
        'actions split-section',
        ...['A', 'B', 'C'].map((l, i) =>
          btn(T('Подготовить ', 'Prepare ') + l, () => req(i), {icon: 'plus', class: 'slim'})
        )
      ),
      available.length > 0 &&
        details(
          T('Выбрать до трёх черновиков', 'Select up to three drafts'),
          available.map(
            (x) =>
              tick(
                compact(x.task, 90) + ' · ' + locDate(x.created_at),
                S.arenaIds.includes(x.id),
                (yes) => {
                  if (yes && S.arenaIds.length >= 3) {
                    note(
                      T(
                        'Сначала снимите один из трёх вариантов.',
                        'Deselect one of the three variants first.'
                      )
                    );
                    draw();
                    return;
                  }
                  if (yes) S.arenaIds.push(x.id);
                  else S.arenaIds = S.arenaIds.filter((y) => y !== x.id);
                  draw();
                }
              ).el
          )
        )
    ),
    list.length
      ? columns
      : guidance(
          T('Подготовьте первый вариант', 'Prepare the first variant'),
          T(
            'После репетиции или ответа модели закройте окно сравнения без принятия. Вариант останется на арене.',
            'After a rehearsal or model response, close review without accepting it. The draft stays in the arena.'
          )
        ),
    list.length > 0 &&
      div(
        'panel',
        ph(T('Авторская сборка', 'Author assembly')),
        ordered,
        div('actions split-section', assemble)
      )
  );
}
