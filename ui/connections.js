'use strict';

function adapterName(p) {
  return p.kind==='local' ? T('LM Studio / llama.cpp (совместимые с OpenAI)',
    'LM Studio / llama.cpp (OpenAI-compatible)') : p.kind==='custom'
    ? T('Другой HTTPS API (совместимый с OpenAI)','Custom HTTPS (OpenAI-compatible)') : p.name;
}
function providerField(control) {
  function configure(previous) {
    providerDlg(previous, null, (saved) => {
      if (!control.isConnected) return;
      const current = control.value;
      const defaults = [...control.options].filter(o => o.value === '');
      const choices = pvChoices().map(([value,label]) => h('option',{value},label));
      control.replaceChildren(...defaults,...choices);
      const next = saved.enabled ? saved.id : current;
      control.value = [...control.options].some(o=>o.value === next) ? next : 'demo';
      control.dispatchEvent(new Event('change'));
    });
  }
  const current = () => S.providers.find(p=>p.id === control.value && p.kind !== 'demo');
  const edit = btn(T('Настроить модель','Configure model'),()=>configure(current()),{icon:'edit',iconOnly:true});
  const update = () => {edit.hidden = !current();};
  update();
  control.addEventListener('change', update);
  return div('provider-field',field(t('provider'),control),edit,
    btn(T('Добавить подключение','Add connection'),()=>configure(),{icon:'plus',iconOnly:true}));
}
function providerDlg(old, initialCatalog, onSaved) {
  const presets = (Array.isArray(S.presets) ? S.presets : Object.values(S.presets || {})).filter(
    (p) => p.kind !== 'demo'
  );
  if (!presets.length)
    throw Error(T('Не удалось прочитать список адаптеров.', 'Could not load adapter presets.'));
  const init = old || presets[0],
    kind = select(
      presets.map((p) => [p.kind, adapterName(p)]),
      init.kind
    ),
    name = inp((old ? old.name : adapterName(init)) || '', {required: true, maxlength: 200}),
    url = inp(init.base_url || '', {
      required: true,
      type: 'url',
      maxlength: 800,
      placeholder: 'https://…',
    }),
    model = inp(old?.model || '', {
      required: true,
      maxlength: 220,
      placeholder: T('Точный ID из вашего провайдера', 'Exact ID supplied by your provider'),
    }),
    key = inp('', {
      type: 'password',
      autocomplete: 'new-password',
      spellcheck: 'false',
      maxlength: 4096,
      placeholder: old?.has_key
        ? T('Оставьте пустым, чтобы не менять', 'Leave blank to keep current key')
        : T('Если требуется моделью', 'If the provider needs one'),
    }),
    profitA = inp(old?.input_price ?? '', {type: 'number', min: 0, max: 100000, step: 'any'}),
    profitB = inp(old?.output_price ?? '', {type: 'number', min: 0, max: 100000, step: 'any'}),
    ctx = inp(old?.context_window ?? 32768, {type: 'number', min: 2048, max: 4000000, required: true}),
    cap = inp(old?.max_tokens ?? 1500, {type: 'number', min: 32, max: 32768, required: true});
  const active = tick(T('Подключение включено', 'Connection enabled'), old?.enabled !== false),
    session = tick(
      T('Держать новый ключ только до выхода', 'Keep the new key for this session only'),
      !S.secureVault
    ),
    clear = tick(T('Удалить сохранённый ключ', 'Remove stored key'), false);
  if (!S.secureVault) session.n.disabled = true;
  kind.addEventListener('change', () => {
    let p = presets.find((x) => x.kind === kind.value);
    name.value = adapterName(p);
    url.value = p.base_url;
    model.value = '';
    key.value = '';
    clear.n.checked = false;
    profitA.value = profitB.value = '';
  });
  const catalog = modelPicker({kind, url, key, model, old, clear}, initialCatalog);
  const body = div(
    'stack connection-form',
    div('field-row',
      field(T('Адаптер', 'Adapter'), kind),
      field(T('Имя подключения', 'Connection name'), name)
    ),
    field(T('Базовый адрес API', 'API base URL'), url,
      T('Локально — localhost или 127.0.0.1. Для облака нужен HTTPS. Не вставляйте ключ в адрес.',
        'Use localhost or 127.0.0.1 locally and HTTPS for cloud. Keep keys out of the URL.')),
    field(T('API-ключ', 'API key'), key),
    S.secureVault ? session.el : span('small', T('Ключ действует до выхода из программы.', 'The key lasts until the app exits.')),
    old?.has_key && clear.el,
    catalog.el,
    active.el,
    details(
      T('Контекст и тарифы', 'Context and pricing'),
      div(
        'stack',
        div(
          'field-row',
          field(T('Размер окна, токены', 'Context window, tokens'), ctx),
          field(T('Предел ответа, токены', 'Output limit, tokens'), cap)
        ),
        div(
          'field-row',
          field(T('Ввод: USD за 1 млн токенов', 'Input: USD per 1M tokens'), profitA),
          field(T('Вывод: USD за 1 млн токенов', 'Output: USD per 1M tokens'), profitB)
        ),
        h(
          'p',
          {class: 'note'},
          T(
            'Укажите актуальные цены из своего тарифа для оценки стоимости. Студия не получает тарифы автоматически.',
            'Enter your actual pricing for estimates. The studio does not fetch current rates.'
          )
        )
      )
    )
  );
  return dlg(
    old ? T('Настроить модель', 'Configure model') : T('Новое подключение', 'New connection'),
    body,
    {
      save: async () => {
        if (!catalog.valid(!active.n.checked || clear.n.checked)) return false;
        if (clear.n.checked && key.value.trim())
          throw Error(
            T('Выберите: удалить ключ или задать новый.', 'Choose either remove key or enter a new one.')
          );
        if (Number(cap.value) >= Number(ctx.value))
          throw Error(
            T(
              'Предел ответа должен быть меньше контекстного окна.',
              'The output limit must be smaller than the context window.'
            )
          );
        const x = await api('save_provider', {
          provider: {
            ...(old ? {id: old.id} : {}),
            kind: kind.value,
            name: name.value.trim(),
            base_url: url.value.trim(),
            model: model.value.trim(),
            context_window: Number(ctx.value),
            max_tokens: Number(cap.value),
            input_price: profitA.value === '' ? null : Number(profitA.value),
            output_price: profitB.value === '' ? null : Number(profitB.value),
            enabled: active.n.checked,
          },
          ...(key.value.trim() ? {api_key: key.value.trim(), session_only: session.n.checked} : {}),
          ...(clear.n.checked ? {clear_key: true} : {}),
        });
        key.value = '';
        S.providers = x.providers || [...S.providers.filter((p) => p.id !== x.provider.id), x.provider];
        if (S.pid === x.provider.id && !x.provider.enabled) S.pid = '';
        if (onSaved) onSaved(x.provider);
        else draw();
        note(
          T(
            'Подключение сохранено. Проверка выполняется отдельно.',
            'Connection saved. Testing is a separate action.'
          )
        );
      },
      onclose: () => {
        catalog.invalidate();
        key.value = '';
      },
    }
  );
}
function testConnection(p) {
  const run = async () => {
    const x = await api('test_provider', {id: p.id, cloud_confirmed: !pvIsLocal(p)});
    const msg =
      p.kind === 'demo'
        ? T(
            'Репетиция доступна. Сеть и нейросеть не использовались.',
            'Rehearsal is available. No network or neural model was used.'
          )
        : x.ok
          ? T(
              'Получен список моделей. Генерация не запускалась, рукопись не отправлялась.',
              'Model list received. No generation ran and no manuscript was sent.'
            )
          : T(
              'Проверена только локальная конфигурация. Для этого провайдера нужна отдельная короткая генерация.',
              'Only local configuration was checked. This provider requires a separate short generation to verify inference.'
            );
    dlg(
      t('test') + ' · ' + pvName(p),
      div(
        'stack',
        notice(msg, x.ok ? 'good' : 'info'),
        x.model_listed !== undefined &&
          h(
            'p',
            {class: 'note'},
            x.model_listed
              ? T('Настроенная модель найдена в списке.', 'The configured model was listed.')
              : T(
                  'Настроенная модель не найдена в ответе. Проверьте идентификатор.',
                  'The configured model was not listed. Check its ID.'
                )
          ),
        x.models?.length > 0 && btn(T('Выбрать модель','Choose model'), (e)=>{
          e.currentTarget.closest('dialog').close();
          providerDlg(p, x);
        }, {icon:'chip'}),
        Array.isArray(x.models) &&
          details(
            T('Полученные идентификаторы', 'Returned model IDs'),
            h('pre', {class: 'pre'}, x.models.join('\n'))
          )
      )
    );
  };
  if (!pvIsLocal(p))
    return confirmIt(
      T('Обратиться к внешнему API?', 'Contact this cloud API?'),
      T(
        'Будут отправлены учётные данные запроса списка моделей на ',
        'A model-list request with configured credentials will be sent to '
      ) +
        p.base_url +
        T('. Текст книги не отправляется.', '. No book text is sent.'),
      T('Проверить API', 'Test API'),
      run
    );
  return run();
}
function modelPicker({kind, url, key, model, old, clear}, initial) {
  let revision = 0;
  const status = h('div', {class:'small', role:'status', 'aria-live':'polite'});
  const results = div('catalog-results');
  const load = btn(T('Загрузить модели', 'Load models'), request, {icon:'refresh', class:'slim'});
  const el = div('catalog',
    div('spaced',h('strong',{},T('Выбор модели','Model selection')),load),
    status, results, field(T('Идентификатор модели','Model ID'),model));
  const local = () => pvIsLocal({kind:kind.value});
  const reuse = () => old?.has_key && old.kind === kind.value && !clear.n.checked &&
    url.value.trim().replace(/\/+$/, '') === old.base_url;
  const needsKey = () => !local() && kind.value !== 'custom' && !reuse() && !key.value.trim();
  const valid = (optional = false) => {
    key.setCustomValidity(!optional && needsKey() ? T('Введите API-ключ провайдера.', 'Enter your provider API key.')
      : /[^\x21-\x7e]/.test(key.value.trim()) ? T('Проверьте пробелы и символы ключа.', 'Check the key for spaces or invalid characters.') : '');
    return url.reportValidity() && key.reportValidity();
  };
  function invalidate() {
    revision++;
    results.replaceChildren();
    load.disabled = false;
    el.removeAttribute('aria-busy');
    key.setCustomValidity('');
    key.placeholder = reuse() ? T('Оставьте пустым, чтобы сохранить текущий ключ', 'Leave blank to keep current key')
      : local() || kind.value === 'custom' ? T('Если требуется', 'If required') : T('Вставьте ключ провайдера', 'Paste provider key');
    load.hidden = kind.value === 'yandex';
    model.placeholder = load.hidden ? 'gpt://FOLDER_ID/MODEL/VERSION' : T('Выберите из списка или введите ID', 'Choose from the list or enter an ID');
    status.textContent = load.hidden
      ? T('Для YandexGPT введите URI модели вручную.', 'Enter the YandexGPT model URI manually.')
      : T('Запросите каталог у провайдера или введите ID вручную.', 'Request the provider catalog or enter an ID manually.');
  }
  function show(data) {
    results.replaceChildren();
    if (!data.models?.length) {
      status.textContent = T('Список пуст. Проверьте доступ или введите ID вручную.', 'Empty catalog. Check access or enter an ID manually.');
      return;
    }
    status.textContent = (data.partial ? T('Показана часть каталога. ', 'Partial catalog. ') : '') +
      T('Моделей в списке — ', 'Models listed — ') + fmt(data.models.length) +
      T('. Доступ к генерации зависит от вашего тарифа.', '. Generation access depends on your plan.');
    const filter = inp('',{type:'search',placeholder:T('Поиск по названию или ID','Search by name or ID'),
      'aria-label':T('Поиск модели','Search models'), autocomplete:'off'});
    const list = select([], '', id => {
      if (id) model.value = id;
    },{'aria-label':T('Модели провайдера','Provider models')});
    function render() {
      const term = filter.value.toLowerCase().trim();
      const names = data.models.filter(id => id.toLowerCase().includes(term));
      list.disabled = !names.length;
      list.replaceChildren(h('option', {value:''}, names.length
        ? T('Выбрать модель','Choose model') + ' · ' + fmt(names.length)
        : T('Нет совпадений','No matches')), ...names.map(id => h('option',{value:id,selected:model.value===id},id)));
    }
    filter.addEventListener('input',render);
    filter.addEventListener('keydown', e => {
      if (e.key === 'Enter') {
        e.preventDefault();
        if (list.options.length === 2) model.value = list.value = list.options[1].value;
        list.focus();
      }
    });
    render();
    results.append(filter,list);
    if (el.isConnected) filter.focus();
  }
  function request() {
    if (!valid()) return;
    const external = !local(), destination = url.value.trim();
    const ticket = ++revision;
    const run = async () => {
      if (ticket !== revision || !el.isConnected) return;
      load.disabled = true;
      el.setAttribute('aria-busy','true');
      results.replaceChildren();
      status.textContent = T('Получаем список моделей…','Loading model list…');
      try {
        const data = await api('discover_models',{
          kind:kind.value,base_url:destination,cloud_confirmed:external,
          ...(key.value.trim() ? {api_key:key.value.trim()} : reuse() ? {id:old.id} : {})
        });
        if (revision === ticket) show(data);
      } catch (e) {
        if (revision === ticket) status.textContent = e.message + T(' Можно ввести ID вручную.', ' You can enter an ID manually.');
      } finally {
        if (revision === ticket) {
          load.disabled = false;
          el.removeAttribute('aria-busy');
        }
      }
    };
    if (!external) return run();
    confirmIt(T('Запросить список моделей?', 'Request the model list?'),
      T('Запрос каталога с указанными учётными данными уйдёт на ', 'The catalog request with your credentials will go to ') +
      destination + T('. Текст книги останется на компьютере. Генерация не запустится.', '. No book text will be sent or generated.'),
      T('Запросить список','Request list'),()=>{void run();});
  }
  model.addEventListener('input',()=>{
    const list = results.querySelector('select');
    if (list) list.value = model.value;
  });
  kind.addEventListener('change', invalidate);
  clear.n.addEventListener('change', invalidate);
  url.addEventListener('input', () => {key.value = ''; invalidate();});
  key.addEventListener('input', invalidate);
  invalidate();
  if (initial) show(initial);
  return {el,valid,invalidate};
}
