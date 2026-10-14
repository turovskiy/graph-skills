# Changelog

Формат: [Keep a Changelog](https://keepachangelog.com/uk/1.1.0/), версії за [SemVer](https://semver.org/lang/uk/).

## [1.4.2] - 2026-10-14

### Fixed

- Вбудовані skills Anthropic (наприклад, `pdf`) більше не дають проблем. Їхні биті посилання, скрипти поза папкою і скрипти без згадки не входять у чергу: користувач не може змінити ці skills. У Claude Desktop через це в «Скриптах без згадки» стояли `check_fillable_fields.py` і `create_validation_image.py` зі skill `pdf`.

## [1.4.1] - 2026-10-14

### Fixed

- Скрипт з крапкою в імені (`hitl-loop.template.sh`) не розпізнавався як згадка, тому потрапляв у «Скрипти без згадки», хоча SKILL.md його називає.

## [1.4.0] - 2026-10-14

### Changed

- «Лише явний виклик» більше не проблема. Skills з `disable-model-invocation: true` показуються на «Огляді» окремим розділом зі списком (клік відкриває skill у графі) і не входять у чергу проблем, лічильник і завдання для агента. Ручний запуск - вибір автора, а не дефект; сам `skill-graph` позначав проблемою себе.

## [1.3.1] - 2026-10-14

### Fixed

- Чат Claude Desktop: кожен skill акаунта показувався тричі-чотири рази (`teach`, `teach@sandbox`, `teach@sandbox#2`). Desktop кладе його в `~/.claude/skills/synced/<bucket>/` і ще дзеркалить у `/mnt/skills/{user,private,organization}`. Профіль `sandbox` тепер читає skills акаунта з `~/.claude`, дзеркала - лише коли `~/.claude/skills/synced` немає, а однакові копії рахує один раз.
- Чат Claude Desktop: плагіни з `~/.claude/plugins/synced/` не сканувались зовсім. Профіль `sandbox` читає `~/.claude` тим самим кодом, що й `code`.

### Added

- Змінна `SKILL_GRAPH_SANDBOX` задає корінь пісочниці замість `/mnt/skills`: так розкладку Desktop і claude.ai перевіряють тести.

## [1.3.0] - 2026-10-14

### Changed

- Плагін переїхав у `plugins/skill-graph/`, маркетплейс вказує на цю теку. Раніше коренем плагіна був увесь репозиторій, і при встановленні разом з ним копіювались `tests/`, `tools/`, `.session/` і сам `release/skill-graph-plugin.zip`.
- У zip для Claude Desktop більше немає `marketplace.json`: він описує репозиторій, а не плагін.

### Added

- `scan_skills.py --plugin-root`: SKILL.md передає туди `${CLAUDE_PLUGIN_ROOT}`, а підсумок показує в полі `install`, де встановлено плагін і що лежить поруч. Змінну доводиться передавати аргументом, бо команди Bash агента її в оточенні не отримують (так сказано в документації Claude Code).
- Поле `duplicates` у підсумку: кожне імʼя, знайдене кілька разів, з шляхами всіх копій. Звідси видно, звідки беруться ID на кшталт `teach@sandbox#2`.

## [1.2.2] - 2026-10-14

### Fixed

- Запасна умова в SKILL.md згадувала `${CLAUDE_PLUGIN_ROOT}` дослівно, а Claude Code підставляє змінну всюди в тексті, тож умова втрачала сенс. Тепер вона перевіряє, чи шлях починається зі знака долара.

## [1.2.1] - 2026-10-14

### Fixed

- У чаті Claude Desktop агент складав шлях до скриптів з імені skill (`/mnt/skills/plugins/skill-graph:skill-graph`) і падав на `cd`. Шлях до скриптів тепер береться з `${CLAUDE_PLUGIN_ROOT}`, а `find` лишився запасним варіантом для `.skill`, завантаженого окремо.

## [1.2.0] - 2026-10-14

### Changed

- Skill запускається лише явно: `disable-model-invocation: true`, команда `/skill-graph:skill-graph`. Фрази на кшталт «побудуй граф моїх skills» його більше не підхоплюють.
- Завдання, скопійоване зі сторінки, починається з `/skill-graph:skill-graph`, тож після вставки в чат skill запускається сам.
- Zip плагіна для Claude Desktop лежить у репозиторії: `release/skill-graph-plugin.zip`. `tools/package.py --check` падає, якщо zip відстав від коду.

## [1.1.0] - 2026-10-14

### Added

- `build_graph.py --artifact`: сторінка без власних doctype, head і body для інструмента Artifact, який обгортає її сам. Пише `skill-graph-artifact.html`.

### Fixed

- Ноди графа тепер суцільні: відсутній skill, skill без вхідних посилань і skill без звʼязків були прозорими, тож крізь них просвічували ребра й сітка. Роль показує рамка, відсутній skill має темно-червону заливку.
- Generic-збіг, якому виправили тип через `retype`, і далі показувався в `review.md` як нерозглянутий.

## [1.0.0] - 2026-10-14

Перша версія плагіна. За основу взято skill `skill-graph` (архів `.skill`), його код перевірено і переписано там, де він давав неправильний результат.

### Added

- Плагін Claude Code: `.claude-plugin/plugin.json` і маркетплейс `graph-skills` у корені репозиторію.
- Профілі скану `--profile auto|code|windows|desktop|sandbox|none`: Claude Code у WSL, Linux, macOS і Windows, Claude Code Windows-користувача з WSL, skills акаунта Claude з Claude Desktop, пісочниця claude.ai.
- Переклад шляхів між WSL і Windows (`C:\...` і `\\wsl.localhost\...` з `installed_plugins.json`).
- Постійна робоча тека (`~/.cache/skill-graph`, `%LOCALAPPDATA%\skill-graph`, `SKILL_GRAPH_WORK`), `overrides.json` з неї підхоплюється сам.
- Ключ `keep` в `overrides.json`; `review.md` показує тільки рядки без вердикту, підсумок друкує `needs_verdict`.
- Неактивні цілі (вимкнений плагін, плагін іншого проєкту, skill вимкнено в акаунті) позначаються приміткою замість здогадки.
- `open_page.py`: відкриває сторінку в браузері Windows з WSL, на Windows, macOS і Linux.
- Бібліотеки сторінки вбудовуються у файл; `--cdn` підключає їх з CDN із SRI-хешами.
- Команди `~/.claude/commands`, агенти `~/.claude/agents` і `.claude/` проєкту, вбудовані агенти та skills Claude Code.
- Тести на фікстурах і `tools/package.py` для архівів `.skill` і zip плагіна.

### Fixed

- Власні skills з `~/.claude/skills` позначались як плагін `.claude`, коли поруч є `~/.claude/commands` чи `agents`.
- Назвою плагіна ставала тека версії (`0.2.0`, `8bd00f08f0b0`) замість імені з `plugin.json`.
- Скан обходив увесь `~/.claude/plugins`: каталоги маркетплейсів і всі закешовані версії потрапляли в граф як встановлені.
- Регулярні вирази з `/` не працювали з Windows-шляхами; файли читались у кодуванні системи, а вивід падав у консолі cp1252.
- Скан тривав понад 2 хвилини; тепер 5 секунд локально і близько 20 секунд через `/mnt/c`.
- Імʼя в кінці речення (`see forge-run.`) не знаходилось; "call the X skill" вважалось згадкою; слово всередині самого токена (`ready-for-agent`) рахувалось підказкою.
- CSS-властивості (`margin-inline-start`, `grid-template-areas`) масово потрапляли в биті посилання.
- Модуль, який імпортує інший скрипт skill (`from helper import`, `python -m scripts.x`), і `__init__.py` позначались як скрипти без згадки.
- Однакові імена skills тихо перезаписували одне одного; тепер другий отримує `плагін:імʼя`.
- Сторінка не мала `<!doctype html>` і відкривалась у quirks mode; дані з `<!--` могли зламати розбір; битий `%` у посиланні `#...` валив сторінку; фільтр skills ігнорував регістр; копіювання завдання не працювало в пісочниці iframe.
- `--dashboard-url` приймав `javascript:` посилання; валідація не перевіряла, що ціль звʼязку існує.
