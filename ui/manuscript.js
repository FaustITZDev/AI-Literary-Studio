'use strict';

function readingTime(words) {
  return '≈ ' + fmt(Math.ceil(words / 200)) + T(' мин', ' min');
}

function passageRange(text, start, end) {
  if (start >= end || !text.slice(start,end).trim()) return null;
  let a = 0, b = 0;
  for (let i = 0; i < end; i++) {
    if (i < start) a++;
    b++;
    if (text.codePointAt(i) > 65535) {
      if (i + 1 === start || i + 1 === end) return null;
      i++;
    }
  }
  return {start:a,end:b};
}

function writingHelp() {
  const ed = $('#manuscript-text'), draft = S.draft;
  if (!ed || !draft) return;
  const text = ed.value, a = ed.selectionStart, b = ed.selectionEnd;
  const range = passageRange(text,a,b);
  const passage = range && text.slice(a,b);
  const continuing = !!text.trim();
  const role = range ? 'editor' : 'writer';
  const task = area(range
    ? T('Уберите лишние пояснения. Сохраните интонацию и факты.', 'Cut unnecessary explanations. Keep the voice and facts.')
    : continuing
      ? T('Продолжите с последней строки. Покажите, к чему привёл поступок героя.', 'Continue from the last line. Show the consequence of the character’s action.')
      : T('Напишите сцену по её карточке. Начните с действия или реплики.', 'Draft the scene from its outline. Begin with an action or a line of dialogue.'),
    {rows:3, required:true, maxlength:24000, autofocus:true});
  const provider = select(pvChoices(), S.p.routes?.[role] || 'demo');
  const helper = div('small');
  const update = () => {
    helper.textContent = provider.value === 'demo'
      ? range ? T('В репетиции исправляются только лишние пробелы.', 'Rehearsal only fixes extra spaces.')
        : T('Репетиция покажет учебный отрывок. Для генерации выберите модель.', 'Rehearsal uses sample prose. Select a model to generate text.')
      : T('Перед отправкой проверьте текст фрагмента и материалы книги.', 'Review the text and book context before sending.');
  };
  provider.addEventListener('change', update);
  update();
  return dlg(range ? T('Правка выделенного фрагмента','Edit selection')
    : continuing ? T('Продолжить сцену с ИИ','Continue with AI') : T('Черновик сцены с ИИ','Draft with AI'),
    div('stack',
      passage && div('passage-preview',passage),
      notice(range
        ? T('Правка коснётся только выделения. В запрос также могут войти материалы книги.', 'Only the selection will change. Book context may also be included in the request.')
        : continuing
          ? T('Предложение можно добавить после последнего абзаца. Написанное сохранится.', 'Append the proposed paragraphs after the last line. Your existing text stays intact.')
          : T('Сначала вы увидите черновик и сможете выбрать нужные абзацы.', 'Review the draft and choose the paragraphs to keep.')),
      field(T('Что сделать','Direction'),task),
      providerField(provider),helper),
    {kicker:roleName(role),ok:T('Проверить контекст','Inspect request'),save:async()=>{
      await flush();
      if (draft !== S.draft || text !== draft.text || !task.value.trim())
        throw Error(T('Проверьте текст и задание.','Check the text and task.'));
      const request = {
        project_id:draft.pid,scene_id:draft.sid,role,task:task.value.trim(),
        provider_id:provider.value,language:S.p.language,max_tokens:S.max_tokens,
        ...(range ? {...range,source_hash:draft.hash,mode:'passage'} : continuing ? {mode:'continue'} : {})
      };
      return (await previewDialog(request)) !== null;
    }});
}

function editorJobStatus() {
  const host = $('#editor-job');
  if (!host) return;
  const job = [...S.jobs.values()].find(x=>x.project_id===S.p.id && runningJob(x)) || S.lastJob;
  const busy = job?.project_id === S.p.id && runningJob(job);
  const pending = (S.p.proposals || []).filter(
    x => x.status === 'pending' && (!x.scene_id || x.scene_id === S.sid));
  const signature = [busy && job.id, busy && job.phase, pending.length, pending.at(-1)?.id].join('|');
  if (host.dataset.signature === signature) return;
  host.dataset.signature = signature;
  const nodes = [];
  if (busy) {
    const [state,phase] = jobPhase(job);
    const progress = btn(phase || state,()=>go('jobs'),{class:'slim quiet'});
    progress.prepend(span('spin'));
    nodes.push(progress);
  }
  if (pending.length)
    nodes.push(btn(T('Предложения: ','Proposals: ')+pending.length,()=>reviewProposal(pending.at(-1)),
      {class:'slim soft',icon:'compare'}));
  host.replaceChildren(...nodes);
  host.hidden = !nodes.length;
}

function visibleParagraph() {
  const toolbar = $('#read-toolbar');
  const articles = $$('.reader-scene');
  if (!toolbar || !articles.length) return null;
  const top = Math.max(0, toolbar.getBoundingClientRect().bottom) + 10;
  const article = articles.find(x => x.getBoundingClientRect().bottom > top) || articles.at(-1);
  const paragraphs = article.querySelector('.read-text').children;
  let lo=0, hi=paragraphs.length-1;
  while (lo < hi) {
    const mid = (lo+hi)>>1;
    if (paragraphs[mid].getBoundingClientRect().bottom <= top) lo=mid+1;
    else hi=mid;
  }
  return {project_id:S.p.id,scene_id:article.dataset.sceneId,paragraph:lo};
}
function revealBookmark(saved) {
  const paras=$$('.reader-scene .read-text p');
  const el=paras[Math.min(saved.paragraph,paras.length-1)];
  if (!el) return;
  el.tabIndex=-1;
  el.focus({preventScroll:true});
  el.scrollIntoView({block:'center'});
  el.classList.add('bookmark-hit');
}
function bookmarkControls(hasText = true) {
  const saved = S.bookmarks?.[S.p.id];
  const target = scenes().find(x=>x.id === saved?.scene_id);
  const write = btn(T('Поставить закладку','Set bookmark'),async()=>{
    const bookmark=visibleParagraph();
    if (!bookmark) return;
    write.disabled=true;
    try {
      const result = await api('save_preferences',{bookmark});
      S.bookmarks=result.preferences.bookmarks;
      if (S.p?.id !== bookmark.project_id || !write.isConnected) return;
      const next = bookmarkControls();
      write.parentElement.replaceWith(next);
      next.firstElementChild.focus({preventScroll:true});
      note(T('Закладка сохранена','Bookmark saved'));
    } finally { write.disabled=false; }
  },{icon:'bookmark',iconOnly:true,disabled:!hasText});
  return div('actions bookmark-actions',write,
    target && btn(T('К закладке','Go to bookmark'),async()=>{
      S.readFinal=false;
      if (!await openManuscript(target.id,false,true,'scene')) return;
      revealBookmark(saved);
    },{title:sceneRef(target),class:'quiet slim'}));
}
function readerStep(id, label, glyph) {
  return btn(label,()=>openManuscript(id,false,true,'scene'),{icon:glyph,iconOnly:true,disabled:!id});
}
function readerNavigation(sc) {
  const list=scenes().filter(s=>!S.readFinal || s.status==='final');
  const i=list.findIndex(s=>s.id===sc.id);
  if (i<0 || list.length<2) return null;
  return div('actions scene-turn',
    readerStep(list[i-1]?.id,T('Читать предыдущую сцену','Read previous scene'),'prev'),
    span('tiny',(i+1)+' / '+list.length),
    readerStep(list[i+1]?.id,T('Читать следующую сцену','Read next scene'),'next'));
}
let progressFrame;
function updateReaderProgress() {
  if (progressFrame || !$('#reading-progress')) return;
  progressFrame=requestAnimationFrame(()=>{
    progressFrame=null;
    const page=$('.reader-folio'), bar=$('#reading-progress');
    if (!page || !bar) return;
    const {top,height}=page.getBoundingClientRect();
    const available=Math.max(1,innerHeight-Math.max(0,$('#read-toolbar').getBoundingClientRect().bottom));
    const pos=height<=available ? 1 : Math.max(0,Math.min(1,(innerHeight-top)/height));
    bar.style.transform='scaleX('+pos+')';
  });
}
window.addEventListener('scroll',updateReaderProgress,{passive:true});
window.addEventListener('resize',updateReaderProgress);

function selectedProse(x, chosen) {
  const before = x.before || '';
  if (!chosen.size) return before;
  if (chosen.size === x.changes.length) return x.after || '';
  let offset=0, opening='', cursor=0;
  const paragraphs=[], out=[];
  for (const gap of before.matchAll(/\n(?:[ \t]*\n)+/g)) {
    const body=before.slice(offset,gap.index);
    if (body) paragraphs.push([body,gap[0]]);
    else if (!paragraphs.length) opening+=gap[0];
    else paragraphs.at(-1)[1]+=gap[0];
    offset=gap.index+gap[0].length;
  }
  if (offset<before.length) paragraphs.push([before.slice(offset),'']);
  for (const c of x.changes) {
    if (!Number.isInteger(c.start) || !Number.isInteger(c.end)) return null;
    out.push(...paragraphs.slice(cursor,c.start));
    if (chosen.has(c.index)) {
      if (c.new) out.push([c.new,c.end>c.start ? paragraphs[c.start][1] : '']);
    } else out.push(...paragraphs.slice(c.start,c.end));
    cursor=c.end;
  }
  out.push(...paragraphs.slice(cursor));
  if (!out.length) return '';
  return opening+out.map(([body,gap],i)=>body+
    (i===out.length-1 ? paragraphs.at(-1)?.[1] || '' : gap || '\n\n')).join('');
}
function phaseTrack(job) {
  const phases=['validating','requesting','receiving','saving'];
  const index=phases.indexOf(job.phase);
  return h('div',{class:'phase-track','aria-hidden':'true'},
    phases.map((_,i)=>span(i<index?'finished':i===index?'active':'')));
}

function sceneDlg(s, placement = null) {
  let added = false;
  const adding = !s,
    base = s || placement || scene() || {},
    ttl = inp(s?.title || '', {
      required: true,
      maxlength: 400,
      autofocus: true,
      placeholder: T('Что произойдёт здесь?', 'What happens here?'),
    }),
    vol = inp(base.volume || '1', {required: true, maxlength: 200, list: 'vol-list'}),
    ch = inp(base.chapter || '1', {required: true, maxlength: 200, list: 'ch-list'}),
    pov = inp(s?.pov || '', {maxlength: 400}),
    plot = inp(s?.plotline || '', {maxlength: 400}),
    beats = area(s?.beats || '', {rows: 4, maxlength: 20000}),
    ten = inp(s?.tension ?? 3, {type: 'number', min: 0, max: 10, step: 1}),
    col = select(
      [
        ['', T('Брусника', 'Mulberry')],
        ['green', T('Шалфей', 'Sage')],
        ['ochre', T('Охра', 'Ochre')],
        ['blue', T('Индиго', 'Indigo')],
      ],
      s?.color || ''
    );
  const dl = (id, key) =>
    h(
      'datalist',
      {id},
      [...new Set(scenes().map((x) => x[key]))].map((x) => h('option', {value: x}))
    );
  return dlg(
    adding ? t('newScene') : T('Карточка сцены', 'Scene details'),
    div(
      'stack',
      field(t('title'), ttl),
      div('field-row', field(t('volume'), vol), field(t('chapter'), ch)),
      dl('vol-list', 'volume'),
      dl('ch-list', 'chapter'),
      adding
        ? notice(
            T(
              'Новые номера или названия создают разделы книги.',
              'A new number or name creates a section in this book.'
            )
          )
        : div(
            'stack',
            div(
              'field-row',
              field(T('Точка зрения', 'Point of view'), pov),
              field(T('Сюжетная линия', 'Storyline'), plot)
            ),
            field(
              T('Такт или заметка сцены', 'Scene beat or note'),
              beats,
              T('Не является текстом рукописи.', 'This is not manuscript prose.')
            ),
            div(
              'field-row',
              field(T('Напряжение · 0–10', 'Tension · 0–10'), ten),
              field(T('Цвет на доске', 'Board colour'), col)
            )
          )
    ),
    {
      ok: adding ? t('add') : t('save'),
      onclose: () => {
        if (added) $('#manuscript-text')?.focus();
      },
      extras: s
        ? [
            btn(T('В архив', 'Archive scene'), () => archiveSceneDlg(s), {
              icon: 'trash',
              class: 'danger',
            }),
          ]
        : [],
      save: async () => {
        await flush();
        const p = S.p,
          body = {
            project_id: p.id,
            title: ttl.value.trim(),
            volume: vol.value.trim(),
            chapter: ch.value.trim(),
          };
        let r;
        if (adding) {
          r = await api('add_scene', body);
          const ids = new Set(p.scenes.map((x) => x.id));
          replaceProject(r.project);
          S.sid =
            r.scene?.id ||
            r.project.scenes.find((x) => !ids.has(x.id))?.id ||
            r.project.scenes.at(-1)?.id;
          added = true;
          S.view = 'write';
          S.read = false;
          rememberWhere();
        } else {
          const fresh = p.scenes.find((x) => x.id === s.id);
          r = await api('save_scene', {
            ...body,
            scene_id: s.id,
            expected_revision: fresh.revision,
            base_hash: fresh.hash,
            pov: pov.value,
            plotline: plot.value,
            beats: beats.value,
            tension: Number(ten.value),
            color: col.value,
            text: fresh.text,
            status: fresh.status,
          });
          replaceProject(r.project);
        }
        S.draft = null;
        draw();
      },
    }
  );
}
function mentorShortcut(role, task) {
  return () =>
    go(S.mode === 'mentor' ? 'mentor' : 'studio', {
      commit: () =>
        Object.assign(S, {role, task, pid: '', aiMode:'', studioTab: 'compose', pinned: [], excluded: [],includeNextPlan:false}),
    });
}
function writePage() {
  if (!S.p) return libraryPage();
  if (S.read) return readerPage();
  const sc = scene();
  if (!sc)
    return div(
      '',
      head(t('write'), S.p.title),
      guidance(
        T('Добавьте первую сцену', 'Add the first scene'),
        T('Сцены можно добавить в плане или сразу написать.', 'Plan scenes or start writing one now.'),
        btn(t('newScene'), () => sceneDlg(), {icon: 'plus', class: 'primary'})
      )
    );
  S.sid = sc.id;
  const d = draftFor(sc),
    ordered = scenes(),
    i = ordered.findIndex((x) => x.id === sc.id),
    groups = bookFacts().vols;
  const opts = h(
    'select',
    {
      id: 'editor-scene-picker',
      'aria-label': T('Выбрать сцену', 'Choose a scene'),
      onchange: ui((e) => chooseScene(e.target.value)),
    },
    [...groups].flatMap(([v, ch]) =>
      [...ch].map(([c, rows]) =>
        h(
          'optgroup',
          {label: labelPart('volume', v) + ' · ' + labelPart('chapter', c)},
          rows.map((x) => h('option', {value: x.id, selected: x.id === sc.id}, x.title))
        )
      )
    )
  );
  const title = inp(d.title, {
    class: 'title-input',
    id: 'editor-scene-title',
    'aria-label': T('Название сцены', 'Scene title'),
    maxlength: 400,
    oninput: (e) => touch('title', e.target.value),
  });
  const ed = area(d.text, {
    class: 'manu-text',
    id: 'manuscript-text',
    'data-scene-key': S.p.id + ':' + sc.id,
    lang: S.p.language || S.lang,
    spellcheck: 'true',
    maxlength: 2000000,
    'aria-label': T('Текст рукописи', 'Manuscript text'),
    placeholder: T(
      'Начните с действия или реплики. Текст сохраняется на этом ПК.',
      'Begin with an action or a line of dialogue. Text is saved on this computer.'
    ),
    oninput: (e) => {
      const v = e.target.value;
      if (!norm(d.text) && norm(v) && ['idea', 'outline'].includes(d.status)) {
        d.status = 'draft';
        const picker = $('#editor-scene-status');
        if (picker) picker.value = 'draft';
      }
      touch('text', v);
    },
  });
  const status = select(
    keysStatus.map((v) => [v, stat(v)]),
    d.status,
    (v) => {
      if (v !== 'final' || d.status === 'final') return touch('status', v);
      status.value = d.status;
      if (!norm(d.text)) {
        note(
          T(
            'Сначала напишите сцену: пустая сцена не может быть чистовиком.',
            'Write the scene first: an empty scene cannot be marked Final.'
          ),
          true
        );
        ed.focus();
        return;
      }
      const choice = tick(
        T(
          'Подготовить локальную выжимку для проверки (без нейросети)',
          'Prepare a local extractive summary for review (no neural model)'
        ),
        false
      );
      return dlg(
        T('Отметить сцену чистовиком?', 'Mark this scene final?'),
        div(
          'stack',
          notice(
            T(
              'Эта версия войдёт в экспорт чистовиков. Правка готового текста вернёт сцену на проверку.',
              'This revision will be included in final-only exports. Editing final prose sends it back to Review.'
            )
          ),
          choice.el
        ),
        {
          ok: T('Отметить чистовиком', 'Mark final'),
          save: async () => {
            d.autoSummary = choice.n.checked;
            d.approveRevision = true;
            touch('status', 'final');
            await flush();
            draw();
          },
          onclose: () => {
            status.value = d.status;
          },
        }
      );
    },
    {id: 'editor-scene-status', 'aria-label': T('Статус сцены', 'Scene status')}
  );
  status.className = 'chip editor-status';
  const saveButton = btn(T('Сохранить сейчас', 'Save now'), saveInfo, {
    icon: 'check',
    class: 'quiet slim',
  });
  saveButton.id = 'save-badge';
  const editorToolbar = div(
    'folio-toolbar editor-toolbar',
    div('folio-nav', btn(T('Оглавление', 'Contents'), outlineDlg, {icon: 'list', iconOnly: true}), opts),
    div(
      'actions',
      btn(T('Предыдущая сцена', 'Previous scene'), () => chooseScene(ordered[i - 1]?.id), {
        icon: 'prev',
        iconOnly: true,
        disabled: i < 1,
      }),
      btn(T('Следующая сцена', 'Next scene'), () => chooseScene(ordered[i + 1]?.id), {
        icon: 'next',
        iconOnly: true,
        disabled: i >= ordered.length - 1,
      }),
      btn(T('Читать', 'Read'), () => openReader('scene'), {icon: 'eye', class: 'slim'}),
      !S.focus &&
        h(
          'button',
          {
            type: 'button',
            id: 'editor-inspector-toggle',
            class: 'icon-btn',
            'aria-expanded': String(!S.inspectorHidden),
            'aria-label': S.inspectorHidden
              ? T('Показать инспектор', 'Show inspector')
              : T('Инспектор рукописи', 'Manuscript inspector'),
            title: S.inspectorHidden
              ? T('Показать инспектор', 'Show inspector')
              : T('Скрыть инспектор', 'Hide inspector'),
            onclick: () => {
              S.inspectorHidden = !S.inspectorHidden;
              draw();
            },
          },
          icon('compare')
        ),
      fontControls(),
      saveButton
    )
  );
  const detailsPanel = div(
    'mini-panel white scene-tools',
    h('h3', {}, T('Замысел сцены', 'Scene intent')),
    sc.pov && div('small', T('Точка зрения: ', 'Point of view: ') + sc.pov),
    sc.plotline && div('small', T('Сюжетная линия: ', 'Storyline: ') + sc.plotline),
    sc.beats
      ? safeNote(sc.beats)
      : h(
          'p',
          {},
          T(
            'Что герой собирается сделать? Что ему помешает? Заметки останутся в карточке сцены.',
            'Note the character’s goal, obstacle and turn. These notes are separate from prose.'
          )
        ),
    div(
      'actions',
      btn(T('Карточка сцены', 'Scene details'), () => sceneDlg(sc), {icon: 'studio', class: 'slim'}),
      btn(
        T('Разобрать сцену', 'Discuss this scene'),
        mentorShortcut(
          'mentor',
          T(
            'Какая цель и какой поворот есть в этой сцене? Предложи следующий шаг.',
            'What goal and turning point does this scene have? Suggest a next step.'
          )
        ),
        {icon: 'mentor', class: 'slim soft'}
      )
    )
  );
  const count = wc(d.text);
  const writerPanel = div(
    'folio',
    editorToolbar,
    h('div',{id:'editor-job',class:'actions','aria-live':'polite',hidden:true}),
    div(
      'folio-body',
      div(
        'folio-kicker',
        span('labelcap', labelPart('volume', sc.volume) + '  /  ' + labelPart('chapter', sc.chapter)),
        status
      ),
      title,
      ed
    ),
    div(
      'folio-foot',
      span('', T('Сцена ', 'Scene ') + (i + 1) + ' / ' + ordered.length),
      h('span', {id: 'live-words'}, wordCount(count)),
      h('span',{id:'live-time'},readingTime(count)),
      span('editor-shortcut', T('Ctrl+S · Сохранить', 'Ctrl+S · Save'))
    )
  );
  return div(
    'author-editor' + (S.inspectorHidden ? ' inspector-hidden' : ''),
    head(
      T('Рукопись', 'Manuscript'),
      S.p.title,
      null,
      div(
        'actions',
        btn(
          S.focus ? T('Выйти из фокуса', 'Leave focus') : T('Фокус', 'Focus'),
          () => toggleFocusMode(),
          {icon: 'focus', title: 'Alt + Shift + F'}
        ),
        btn(T('Помощь ИИ','Writing AI'), writingHelp,
          {icon:'spark',class:'soft',title:T('Выделите фрагмент для правки или продолжите сцену · Alt+Shift+J','Select text to edit or continue the scene · Alt+Shift+J')}),
        !S.focus && btn(t('newScene'), () => sceneDlg(), {icon: 'plus', class: 'primary'})
      )
    ),
    div(
      'editor-grid editorial-grid',
      writerPanel,
      !S.inspectorHidden &&
        !S.focus &&
        writingInspector(sc, {
          scene: detailsPanel,
          outline: div(
            'mini-panel white',
            h('h3', {}, T('Оглавление', 'Contents')),
            div('editor-outline', structureOutline()),
            btn(T('Управлять структурой', 'Manage structure'), () => go('book'), {
              icon: 'board',
              class: 'quiet slim',
            })
          ),
          proof: div(
            'mini-panel white',
            h('h3', {}, T('Проверить текст', 'Proof this scene')),
            h(
              'p',
              {},
              T(
                'Локальные инструменты не отправляют рукопись модели.',
                'Local tools do not send the manuscript to a model.'
              )
            ),
            div(
              'actions',
              btn(T('Лупа текста', 'Word radar'), qualityDlg, {icon: 'search', class: 'slim'}),
              btn(T('Озвучить', 'Read aloud'), ttsDlg, {icon: 'sound', class: 'slim'})
            )
          ),
        })
    )
  );
}

async function qualityDlg() {
  const permitted = overlayTicket(), sc = scene(),
    t0 = S.draft?.text ?? sc.text,
    stop = S.p.stoplist || [],
    result = await api('analyze', {project_id: S.p.id, scene_id: sc.id, text: t0}),
    m = result.metrics || result,
    hits = (m.repetitions || []).map((r) => [r.word, r.count]),
    phrases = [...new Set((m.highlights || []).filter((r) => r.kind === 'cliche').map((r) => r.phrase))];
  if (!permitted() || scene()?.id !== sc.id || S.draft?.text !== t0) return;
  const choose = (w,kind) => {
    const hit = (m.highlights || []).find(x => x.kind === kind && x.phrase.toLowerCase() === w.toLowerCase());
    const n = $('#manuscript-text');
    if (!n || n.value !== t0) return;
    const i = hit?.start_utf16 ?? t0.toLocaleLowerCase().indexOf(w.toLocaleLowerCase());
    if (i < 0) return;
    d.close();
    n.focus();
    n.setSelectionRange(i, hit?.end_utf16 ?? i + w.length);
  };
  const editor = area(stop.join('\n'), {
    rows: 3,
    placeholder: T('Одна фраза на строку', 'One phrase per line'),
  });
  const d = dlg(
    T('Лупа текста', 'Word radar'),
    div(
      'stack',
      notice(
        T(
          'Локальный подсчёт. Повтор не обязательно ошибка. Нажмите слово, чтобы выделить первое вхождение в рукописи.',
          'Offline counts. Repetition isn’t always a mistake. Select a word to highlight its first occurrence.'
        )
      ),
      div(
        'grid3',
        metric(T('Слов', 'Words'), fmt(m.words)),
        metric(T('Слов во фразе', 'Words per sentence'), fmt(m.avg_sentence_words)),
        metric(T('Диалог', 'Dialogue'), Math.round(100 * (m.dialogue_ratio || 0)) + '%')
      ),
      div(
        '',
        span('labelcap', T('Повторы', 'Repetitions')),
        div(
          'chiprow',
          hits.length
            ? hits.map(([w, c]) => btn(w + ' · ' + c, () => choose(w,'repetition'), {class: 'slim'}))
            : h('p', {class: 'note'}, T('Заметных повторов нет.', 'No repeated terms found.'))
        )
      ),
      div(
        '',
        span('labelcap', T('Фразы на проверку', 'Phrases to review')),
        div(
          'chiprow',
          phrases.length
            ? phrases.map((w) => btn(w, () => choose(w,'cliche'), {class: 'slim'}))
            : h('p', {class: 'note'}, T('Совпадений со стоп-листом нет.', 'No stop-list matches.'))
        )
      ),
      details(
        T('Изменить стоп-лист книги', 'Edit the book’s stop-list'),
        field(T('Дополнительные слова и фразы', 'Additional words and phrases'), editor)
      )
    ),
    {
      ok: T('Сохранить стоп-лист', 'Save stop-list'),
      save: async () => {
        await saveMeta({
          stoplist: editor.value
            .split(/\r?\n/)
            .map((x) => x.trim())
            .filter(Boolean),
        });
        draw();
      },
    }
  );
  return d;
}
function ttsDlg() {
  const sy = window.speechSynthesis,
    list = sy?.getVoices().filter((v) => v.localService) || [];
  if (!list.length)
    return dlg(
      T('Чтение вслух', 'Read aloud'),
      notice(
        T(
          'Локальные голоса недоступны. Установите голос в параметрах речи Windows и снова откройте это окно. Облачные голоса студия не использует.',
          'No local voices are available. Install a voice in Windows speech settings and reopen this dialog. The studio does not use cloud voices.'
        )
      )
    );
  const choose = select(
    list.map((v, i) => [String(i), v.name + ' · ' + v.lang]),
    String(
      Math.max(
        0,
        list.findIndex((v) => v.lang.toLowerCase().startsWith(S.p?.language || S.lang))
      )
    )
  );
  const text = S.draft?.text || scene()?.text || '';
  return dlg(
    T('Чтение вслух', 'Read aloud'),
    div(
      'stack',
      field(T('Локальный голос', 'Local voice'), choose),
      div(
        'actions',
        btn(
          T('Читать', 'Play'),
          () => {
            stopSpeech();
            if (!text.trim()) throw Error(T('Сцена пуста.', 'The scene is empty.'));
            for (const part of text.match(/[^.!?\n]{1,220}[.!?…]*|[.!?…]+/gu) || [text]) {
              const u = new SpeechSynthesisUtterance(part);
              u.voice = list[Number(choose.value)];
              u.lang = u.voice.lang;
              sy.speak(u);
            }
          },
          {icon: 'play', class: 'primary'}
        ),
        btn(T('Стоп', 'Stop'), stopSpeech, {icon: 'stop'})
      )
    ),
    {onclose: stopSpeech}
  );
}

function readerPage() {
  const p = S.p,
    sc = scene();
  if (!sc)
    return div(
      '',
      head(t('write'), p.title),
      guidance(
        T('Нет сцен для чтения', 'No scenes to read'),
        T('Создайте сцену в плане книги.', 'Create a scene in the book plan.'),
        btn(T('План книги', 'Book plan'), () => go('book'))
      )
    );
  const scope = S.readScope || 'scene',
    byScope = (s) =>
      scope === 'book' ||
      (scope === 'volume' && s.volume === sc.volume) ||
      (scope === 'chapter' && s.volume === sc.volume && s.chapter === sc.chapter) ||
      (scope === 'scene' && s.id === sc.id);
  const active = scenes().filter((s) => byScope(s) && (!S.readFinal || s.status === 'final')),
    show = active.slice(0, S.readerLimit || 6);
  const labels = [
    ['scene', T('Эта сцена', 'This scene')],
    ['chapter', T('Эта глава', 'This chapter')],
    ['volume', T('Этот том', 'This volume')],
    ['book', T('Вся книга', 'Whole book')],
  ];
  const scopeChoice = select(
    labels,
    scope,
    (v) => {
      S.readScope = v;
      S.readerLimit = 6;
      draw();
      $('#reading-scope')?.focus();
      window.scrollTo(0, 0);
    },
    {id: 'reading-scope', 'aria-label': T('Объём чтения', 'Reading scope')}
  );
  const final = tick(T('Только чистовики', 'Final scenes only'), S.readFinal, (v) => {
    S.readFinal = v;
    S.readerLimit = 6;
    draw();
    $('#reader-final')?.focus();
  });
  final.n.id = 'reader-final';
  const switchToEdit = btn(T('Писать', 'Write'), () => openManuscript(visibleParagraph()?.scene_id || sc.id, true), {icon: 'edit'});
  const words = active.reduce((sum,z)=>sum+wc(z.text),0);
  const stats = span(
    'chip',
    fmt(active.length) +
      ' ' +
      T('сц.', 'scenes') +
      ' · ' +
      wordCount(words) + ' · ' + readingTime(words)
  );
  const groups = [];
  let currentV = null,
    currentC = null;
  for (const s of show) {
    if (currentV?.key !== s.volume) {
      currentV = {key: s.volume, chapters: []};
      groups.push(currentV);
      currentC = null;
    }
    if (currentC?.key !== s.chapter) {
      currentC = {key: s.chapter, items: []};
      currentV.chapters.push(currentC);
    }
    currentC.items.push(s);
  }
  const textPage = groups.map((v) =>
    h(
      'section',
      {class: 'reader-volume'},
      (scope === 'book' || scope === 'volume') && h('h2', {}, labelPart('volume', v.key)),
      v.chapters.map((c) =>
        h(
          'section',
          {class: 'reader-chapter'},
          scope !== 'scene' && h(scope === 'chapter' ? 'h2' : 'h3', {}, labelPart('chapter', c.key)),
          c.items.map((s) =>
            h(
              'article',
              {class: 'reader-scene','data-scene-id':s.id,lang:p.language},
              div(
                'reader-scene-head',
                h(scope === 'scene' ? 'h2' : scope === 'chapter' ? 'h3' : 'h4', {}, s.title),
                div(
                  'actions',
                  badge(s.status),
                  btn(T('Редактировать сцену', 'Edit scene'), () => openManuscript(s.id, true), {
                    icon: 'edit',
                    class: 'slim quiet',
                  })
                )
              ),
              div(
                'read-text',
                norm(s.text)
                  ? String(s.text)
                      .split(/\n[\t ]*\n+/)
                      .map((v0) => h('p', {}, v0))
                  : h(
                      'p',
                      {class: 'reader-empty'},
                      T(
                        'Здесь пока нет текста. Карточка сцены не попадёт в чистовой фильтр.',
                        'No text here yet. This scene does not belong in a final manuscript.'
                      )
                    )
              )
            )
          )
        )
      )
    )
  );
  const more =
    show.length < active.length
      ? btn(
          T('Показать следующие сцены', 'Show more scenes'),
          () => {
            const original = show.length;
            S.readerLimit = (S.readerLimit || 6) + 6;
            draw();
            const n = $$('.reader-scene')[original];
            if (n) {
              n.tabIndex = -1;
              n.focus();
            }
          },
          {icon: 'next', class: 'primary'}
        )
      : null;
  return div(
    'reader-page',
    head(
      T('Режим чтения', 'Reading desk'),
      p.title,
      null,
      div(
        'actions',
        btn(
          S.focus ? T('Выйти из фокуса', 'Leave focus') : T('Фокус', 'Focus'),
          () => toggleFocusMode(),
          {icon: 'focus'}
        ),
        !S.focus && btn(T('Экспорт', 'Export'), exportDlg, {icon: 'export'})
      )
    ),
    h(
      'div',
      {class: 'reading-toolbar', id: 'read-toolbar', tabindex: '-1'},
      div(
        'actions',
        switchToEdit,
        btn(T('Оглавление', 'Contents'), outlineDlg, {icon: 'list'}),
        scopeChoice,
        scope === 'scene' && readerNavigation(sc)
      ),
      div('actions', final.el, stats, fontControls(), bookmarkControls(active.length>0)),
      active.length>0 && h('div',{id:'reading-progress','aria-hidden':'true'})
    ),
    active.length
      ? div('reader-folio', textPage)
      : guidance(
          T('Нет сцен по этому фильтру', 'No scenes match this filter'),
          T(
            'Снимите отметку «Только чистовики» или выберите другой раздел.',
            'Turn off Final scenes only or try another scope.'
          ),
          btn(
            T('Показать черновики', 'Show drafts'),
            () => {
              S.readFinal = false;
              draw();
            },
            {icon: 'eye'}
          )
        ),
    more &&
      div('reader-load actions', span('small', fmt(show.length) + ' / ' + fmt(active.length)), more)
  );
}
