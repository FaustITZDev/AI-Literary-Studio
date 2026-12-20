'use strict';
const words = {
  book: ['План книги', 'Book plan'],
  library: ['Библиотека', 'Library'],
  write: ['Рукопись', 'Manuscript'],
  board: ['Доска сцен', 'Scene board'],
  bible: ['Библия истории', 'Story bible'],
  mentor: ['Наставник', 'Mentor'],
  studio: ['Оркестратор', 'Orchestrator'],
  skills: ['Навыки ИИ', 'AI skills'],
  history: ['Версии', 'Versions'],
  jobs: ['Запросы ИИ', 'AI jobs'],
  settings: ['Подключения', 'Connections'],
  export: ['Экспорт', 'Export'],
  save: ['Сохранить', 'Save'],
  close: ['Закрыть', 'Close'],
  cancel: ['Отмена', 'Cancel'],
  create: ['Создать', 'Create'],
  edit: ['Изменить', 'Edit'],
  remove: ['Удалить', 'Delete'],
  title: ['Название', 'Title'],
  idea: ['Замысел', 'Premise'],
  chapter: ['Глава', 'Chapter'],
  volume: ['Том', 'Volume'],
  scene: ['Сцена', 'Scene'],
  text: ['Текст', 'Text'],
  status: ['Статус', 'Status'],
  none: ['Нет', 'None'],
  newBook: ['Новая книга', 'New book'],
  newScene: ['Новая сцена', 'New scene'],
  local: ['Локально', 'Local'],
  cloud: ['Облако', 'Cloud'],
  demo: ['Репетиция', 'Rehearsal'],
  approved: ['Утверждено', 'Approved'],
  pending: ['На рассмотрении', 'Pending'],
  rejected: ['Отклонено', 'Rejected'],
  accepted: ['Принято', 'Accepted'],
  partial: ['Частично принято', 'Partly accepted'],
  draft: ['Черновик', 'Draft'],
  outline: ['План', 'Outline'],
  review: ['На проверке', 'Review'],
  final: ['Чистовик', 'Final'],
  proposed: ['Предложение', 'Proposal'],
  question: ['Вопрос', 'Question'],
  writer: ['Прозаик', 'Prose writer'],
  outliner: ['Архитектор сюжета', 'Outliner'],
  worldbuilder: ['Автор мира', 'Worldbuilder'],
  character: ['Автор персонажей', 'Character designer'],
  screenwriter: ['Сценарист', 'Screenwriter'],
  editor: ['Редактор стиля', 'Style editor'],
  proofreader: ['Корректор', 'Proofreader'],
  critic: ['Критик', 'Literary critic'],
  continuity: ['Аналитик связности', 'Continuity analyst'],
  research: ['Исследователь', 'Research assistant'],
  global: ['Для всех книг', 'Across books'],
  project: ['Для книги', 'This book'],
  role: ['Роль', 'Role'],
  enabled: ['Включено', 'Enabled'],
  disabled: ['Отключено', 'Disabled'],
  before: ['До', 'Before'],
  after: ['После', 'After'],
  whole: ['Вся книга', 'Whole book'],
  words: ['слов', 'words'],
  projects: ['Книги', 'Books'],
  open: ['Открыть', 'Open'],
  add: ['Добавить', 'Add'],
  preview: ['Предпросмотр', 'Preview'],
  provider: ['Подключение', 'Connection'],
  test: ['Проверить', 'Test'],
  change: ['Изменить', 'Change'],
  notes: ['Заметки', 'Notes'],
  summary: ['Сводка', 'Summary'],
  canon: ['Канон', 'Canon'],
  sceneIdea: ['Идея', 'Idea'],
  branch: ['Ветвь', 'Branch'],
  apply: ['Принять', 'Accept'],
  reject: ['Отклонить', 'Reject'],
  all: ['Все', 'All'],
  working: ['Обработка…', 'Working…'],
};
const keysStatus = ['idea', 'outline', 'draft', 'review', 'final'],
  keysCanon = ['draft', 'approved', 'proposed', 'question', 'rejected'];
function T(ru, en) {
  return S.lang === 'en' ? en : ru;
}
function t(k) {
  return words[k] ? T(...words[k]) : String(k || '');
}
function stat(k) {
  return k === 'idea' ? t('sceneIdea') : t(k);
}
function localName(x, f = 'name') {
  if (!x) return '';
  let v = x[f];
  if (v && typeof v === 'object') return v[S.lang] || v.en || v.ru || '';
  return x[f + '_' + S.lang] || v || '';
}
function roleName(key) {
  const r = [...(S.p?.custom_roles || []), ...S.roles].find(
    (x) => (typeof x === 'string' ? x : x.id) === key
  );
  return words[key] ? t(key) : localName(r) || key;
}
