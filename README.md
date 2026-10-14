# skill-graph

Плагін для Claude, який показує, як ваші skills повʼязані між собою. Він сканує встановлені skills, команди й агентів, а потім будує одну HTML-сторінку з двома розділами:

- **Огляд**: скільки skills і звідки вони, які проблеми знайдено, каталог з пошуком.
- **Залежності**: граф "хто кого викликає, радить чи згадує", черга проблем і доказ для кожної (файл, рядок, цитата).

Біля кожної проблеми є кнопка "Скопіювати завдання для агента". Текст починається з `/skill-graph:skill-graph`, тож вставляєте його в чат, і Claude спершу перевіряє проблему в живих файлах, а потім виправляє її або пропонує варіанти.

Проблеми, які шукає плагін:

1. Биті посилання: skill радить чи викликає skill, якого немає.
2. Скрипти поза папкою: skill запускає файл, що лежить деінде на диску. На іншій машині цей крок зламається.
3. Скрипти без згадки: файл лежить у skill, але інструкції ніде не кажуть, коли його запускати.

Окремим розділом, не як проблему, "Огляд" показує skills з `disable-model-invocation: true`: Claude сам їх не підхопить, вони запускаються тільки командою `/назва`.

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

Репозиторій приватний, тому Claude Code має бачити GitHub під вашим акаунтом: досить `gh auth login` або налаштованого git credential helper.

1. Додайте маркетплейс з цього репозиторію:

   ```
   claude plugin marketplace add turovskiy/graph-skills
   ```

2. Встановіть плагін:

   ```
   claude plugin install skill-graph@graph-skills
   ```

3. Перезапустіть Claude Code.

Те саме можна зробити зсередини сесії: `/plugin marketplace add ...` і `/plugin install ...`. WSL і Windows - два окремі Claude Code зі своїми `~/.claude`, тому плагін ставиться в кожен окремо.

Оновлення після нового push: `claude plugin marketplace update graph-skills`, потім `claude plugin update skill-graph@graph-skills`.

### Claude Desktop

Доступ до репозиторію не потрібен: zip плагіна лежить у самому репозиторії.

1. Візьміть файл `release/skill-graph-plugin.zip`.
2. У Claude Desktop завантажте його як власний плагін, так само як інші плагіни з zip.
3. Якщо в акаунті вже є окремий skill `skill-graph` (стара версія, завантажена як `.skill`), вимкніть або видаліть його, щоб не було двох копій.

Для claude.ai у браузері є окремий архів лише зі skill: `python3 tools/package.py` кладе його в `dist/skill-graph.skill`, а завантажується він у налаштуваннях акаунта, розділ Skills.

Потрібен Python 3.8 або новіший, сторонні пакети не потрібні. На Windows замість `python3` використовуйте `py -3` або `python`, бо `python3` там часто відкриває Microsoft Store.

## Як користуватись

Skill запускається тільки явно, сам Claude його не підхопить (`disable-model-invocation: true`). Наберіть `/skill-graph:skill-graph` і, якщо треба, уточнення: `/skill-graph:skill-graph що зламається, якщо видалю skill X`. Далі Claude сам:

1. Сканує skills вашого середовища (5-25 секунд, з `/mnt/c` довше).
2. Переглядає сумнівні збіги й записує вердикти в `overrides.json`. Евристики плутають CSS-властивості, назви пакетів і приклади з іменами skills, тому без цього кроку на сторінці були б хибні тривоги.
3. Збирає сторінку і відкриває її: як артефакт, якщо він доступний, або в браузері. У WSL сторінка відкривається в браузері Windows.

Вердикти зберігаються між запусками, тож наступного разу Claude переглядатиме тільки нове. Тека з ними:

- WSL, Linux, macOS: `~/.cache/skill-graph`
- Windows: `%LOCALAPPDATA%\skill-graph`
- будь-де: змінна `SKILL_GRAPH_WORK` або параметр `--work`

## Запуск вручну

Скрипти лежать у `plugins/skill-graph/skills/skill-graph/scripts/`:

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
python3 tools/package.py                   # release/skill-graph-plugin.zip і dist/skill-graph.skill
```

Деталі для агента (профілі, формат даних, правила вердиктів, протокол виправлення) лежать у `plugins/skill-graph/skills/skill-graph/references/`.

## Ліцензія

MIT. Вбудовані бібліотеки (React, React Flow, dagre) теж під MIT, перелік у `plugins/skill-graph/skills/skill-graph/assets/vendor/THIRD-PARTY-NOTICES.md`.
