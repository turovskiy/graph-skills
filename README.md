# skill-graph

Плагін для Claude, який показує, як ваші skills повʼязані між собою. Він сканує встановлені skills, команди й агентів, а потім будує одну HTML-сторінку з двома розділами:

- **Огляд**: скільки skills і звідки вони, які проблеми знайдено, каталог з пошуком.
- **Залежності**: граф "хто кого викликає, радить чи згадує", черга проблем і доказ для кожної (файл, рядок, цитата).

Біля кожної проблеми є кнопка "Скопіювати завдання для агента". Вставляєте текст у чат, і Claude спершу перевіряє проблему в живих файлах, а потім виправляє її або пропонує варіанти.

Проблеми, які шукає плагін:

1. Биті посилання: skill радить чи викликає skill, якого немає.
2. Скрипти поза папкою: skill запускає файл, що лежить деінде на диску. На іншій машині цей крок зламається.
3. Скрипти без згадки: файл лежить у skill, але інструкції ніде не кажуть, коли його запускати.
4. Лише явний виклик: у skill стоїть `disable-model-invocation: true`, і Claude сам його не підхопить.

## Де працює

| Де ви працюєте | Що сканується за замовчуванням |
|---|---|
| Claude Code у терміналі WSL, Linux чи macOS | `~/.claude`, встановлені плагіни, `.claude/` поточного проєкту |
| Claude Code на Windows (термінал або вкладка Code у Claude Desktop) | `C:\Users\<ви>\.claude` і так само плагіни та проєкт |
| claude.ai у браузері або чат Claude Desktop | skills акаунта з пісочниці `/mnt/skills` |

З WSL можна подивитись і на Windows-бік: профіль `windows` читає Claude Code Windows-користувача, а `desktop` показує skills акаунта Claude так, як їх синхронізує Claude Desktop.

Сторінка самодостатня: React Flow, React і dagre вбудовані у файл, тому вона відкривається без інтернету, з `\\wsl.localhost` і як артефакт.

## Встановлення

### Claude Code (WSL, Linux, macOS, Windows)

1. Додайте маркетплейс з цього репозиторію:

   ```
   /plugin marketplace add turovskiy/graph-skills
   ```

   Для локальної копії замість GitHub дайте шлях до теки репозиторію.

2. Встановіть плагін:

   ```
   /plugin install skill-graph@graph-skills
   ```

3. Перезапустіть Claude Code, щоб skill підхопився.

Для WSL і Windows плагін встановлюється окремо: це два різні Claude Code зі своїми `~/.claude`.

### Claude Desktop і claude.ai

1. Зберіть архіви: `python3 tools/package.py`. У теці `dist/` зʼявляться `skill-graph.skill` і `skill-graph-plugin-<версія>.zip`.
2. Завантажте `skill-graph.skill` у налаштуваннях акаунта Claude, розділ Skills. Skill стане доступним і в claude.ai, і в Claude Desktop.
3. Замість окремого skill можна завантажити в Claude Desktop zip плагіна, так само як інші власні плагіни.

Потрібен Python 3.8 або новіший, сторонні пакети не потрібні. На Windows замість `python3` використовуйте `py -3` або `python`, бо `python3` там часто відкриває Microsoft Store.

## Як користуватись

Попросіть Claude: "побудуй граф моїх skills", "що зламається, якщо видалю skill X", "знайди биті посилання в скілах" або "map my skills". Далі він сам:

1. Сканує skills вашого середовища (5-25 секунд, з `/mnt/c` довше).
2. Переглядає сумнівні збіги й записує вердикти в `overrides.json`. Евристики плутають CSS-властивості, назви пакетів і приклади з іменами skills, тому без цього кроку на сторінці були б хибні тривоги.
3. Збирає сторінку і відкриває її: як артефакт, якщо він доступний, або в браузері. У WSL сторінка відкривається в браузері Windows.

Вердикти зберігаються між запусками, тож наступного разу Claude переглядатиме тільки нове. Тека з ними:

- WSL, Linux, macOS: `~/.cache/skill-graph`
- Windows: `%LOCALAPPDATA%\skill-graph`
- будь-де: змінна `SKILL_GRAPH_WORK` або параметр `--work`

## Запуск вручну

Скрипти лежать у `skills/skill-graph/scripts/`:

```bash
python3 scan_skills.py                    # профіль auto: середовище, де запущено
python3 scan_skills.py --profile windows  # з WSL: Claude Code на Windows
python3 scan_skills.py --profile desktop  # skills акаунта Claude з Claude Desktop
python3 scan_skills.py --root ~/my-skills # додати свою теку
python3 build_graph.py --lang uk          # сторінка; --cdn бере бібліотеки з CDN
python3 open_page.py                      # відкрити в браузері
```

Якщо з WSL не знаходиться Windows-тека користувача, задайте її явно: `SKILL_GRAPH_WIN_HOME=/mnt/c/Users/<імʼя>`.

## Розробка

```bash
python3 -m unittest discover -s tests -v   # тести на фікстурах
python3 tools/package.py --check           # перевірка маніфестів і SKILL.md
python3 tools/package.py                   # архіви в dist/
```

Деталі для агента (профілі, формат даних, правила вердиктів, протокол виправлення) лежать у `skills/skill-graph/references/`.

## Ліцензія

MIT. Вбудовані бібліотеки (React, React Flow, dagre) теж під MIT, перелік у `skills/skill-graph/assets/vendor/THIRD-PARTY-NOTICES.md`.
