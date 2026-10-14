# Середовища: звідки брати skills і як віддати сторінку

Одна й та сама людина часто має кілька наборів skills: Claude Code у WSL, Claude Code на Windows, skills акаунта Claude (claude.ai і Claude Desktop). Це різні інвентарі з різними шляхами, тому граф будується **для одного профілю за раз**. Якщо користувач не уточнив, бери середовище, в якому працюєш (`--profile auto`), і назви його у відповіді.

## Профілі `scan_skills.py`

| Профіль | Коли | Що сканує |
|---|---|---|
| `auto` | за замовчуванням | `sandbox`, якщо є `/mnt/skills`, інакше `code` |
| `code` | Claude Code у терміналі (WSL, Linux, macOS, Windows) або вкладка Code у Claude Desktop | `~/.claude/skills` (разом із `skills/synced/<bucket>/` і їхнім `manifest.json`), `~/.claude/commands`, `~/.claude/agents`; плагіни з `~/.claude/plugins/installed_plugins.json` з урахуванням `enabledPlugins` у `settings.json`; синхронізовані плагіни `~/.claude/plugins/synced/<bucket>/<плагін>`; `.claude/{skills,commands,agents}` проєкту (корінь git від поточної теки) |
| `windows` | з WSL подивитись Claude Code Windows-користувача | те саме, що `code`, але в `C:\Users\<user>\.claude` (через `/mnt/c/...`). Windows-шляхи з `installed_plugins.json` перекладаються в `/mnt/c/...` |
| `desktop` | skills акаунта Claude: те, що бачать claude.ai і Claude Desktop | `%APPDATA%\Claude\local-agent-mode-sessions\skills-plugin\<org>\<user>\skills` з `manifest.json` (`creatorType: anthropic` → вбудований, `enabled: false` → неактивний). З кількох акаунтів бере найсвіжіший, решту називає в `notes` |
| `sandbox` | чат Claude Desktop або claude.ai у браузері з виконанням коду | `/mnt/skills/public` (вбудовані), далі `~/.claude` так само, як `code`: skills акаунта в `skills/synced/<bucket>/`, плагіни в `plugins/synced/<bucket>/<плагін>`. Дзеркала `/mnt/skills/{user,private,organization}` читаються лише тоді, коли `~/.claude/skills/synced` немає (claude.ai у браузері). `examples` - лише з `--include-examples` |
| `none` | тільки явні теки | лише `--root` |

Розкладку чату Claude Desktop перевірено вживу 2026-10-14. Кожен skill акаунта лежить у `~/.claude/skills/synced/<bucket>/` і ще тричі в `/mnt/skills/{user,private,organization}`, а вбудований - ще й у `/mnt/skills/public`. Тому в профілі `sandbox` skill з тим самим імʼям і байт-у-байт тим самим SKILL.md рахується один раз (примітка «identical copies» у `notes`). Копії, різні за вмістом, і skill плагіна з тим самим імʼям лишаються в `duplicates`: це справжні дублікати.

`--root <тека>` додає теку до будь-якого профілю (можна кілька разів). Тека може містити skills, плагіни (`.claude-plugin/plugin.json`) або бути самим плагіном. Шлях можна дати і у Windows-формі (`C:\...`), і у WSL-формі.

Чому не обхід `~/.claude/plugins` цілком: там лежать каталоги маркетплейсів (не встановлене) і кожна закешована версія плагіна. Справжній перелік встановленого - лише `installed_plugins.json`.

## Що робити, коли кількість skills не збігається

- `notes` у підсумку називає теки, яких немає, і плагіни з відсутнім `installPath` (плагін видалено, а запис лишився).
- `inactive` - плагіни, вимкнені в `enabledPlugins`, плагіни, увімкнені лише в іншому проєкті, і skills, вимкнені в акаунті. Вони не входять у граф, але посилання на них позначаються приміткою.
- Вбудовані skills Claude Code без файлів на диску (`/init`, `/review` тощо) на графі не з'являються - це нормальна різниця.
- Cowork чи інша віртуальна машина з невідомим місцем монтування: скрипт сам додає теку, в якій лежить цей skill, якщо поруч є інші skills. Інакше знайди теку з SKILL.md і передай `--root`.
- Windows-тека не знайдена з WSL: `SKILL_GRAPH_WIN_HOME=/mnt/c/Users/<name>`.

## Робоча тека

Вердикти (`overrides.json`) мають пережити сесію, тому робоча тека за замовчуванням постійна:

| Середовище | Тека |
|---|---|
| WSL, Linux, macOS | `$XDG_CACHE_HOME/skill-graph` або `~/.cache/skill-graph` |
| Windows | `%LOCALAPPDATA%\skill-graph` |
| будь-яке | `SKILL_GRAPH_WORK` або `--work <тека>` |

Для кількох профілів на одній машині тримай окремі теки (`--work ~/.cache/skill-graph/windows`), бо вердикти прив'язані до імен конкретного інвентаря. `build_graph.py` і `open_page.py` беруть ту саму `--work`.

`/tmp` і scratchpad сесії для вердиктів не годяться: перезапуск WSL їх стирає.

## Python

| Середовище | Команда |
|---|---|
| WSL, Linux, macOS, пісочниця | `python3` |
| Windows | `py -3`, інакше `python`. `python3` на Windows часто веде в заглушку Microsoft Store і завершується без виводу |

Потрібен Python 3.8+ і лише стандартна бібліотека.

## Як віддати сторінку

| Середовище | Спосіб |
|---|---|
| є інструмент `Artifact` (claude.ai, Claude Desktop, Claude Code з артефактами) | опублікувати `skill-graph.html`; бібліотеки вбудовані, CSP артефактів сторінку пропускає |
| Claude Code у WSL | `open_page.py` відкриває файл у браузері Windows через `explorer.exe` за шляхом `\\wsl.localhost\<distro>\...`; `--copy-to-windows` спершу копіює файл у `%LOCALAPPDATA%\skill-graph` (якщо браузер чи політика не відкривають мережеві шляхи) |
| Claude Code на Windows, macOS, Linux з GUI | `open_page.py` (браузер за замовчуванням) |
| пісочниця без `Artifact`, SSH, CI | віддати файл: `present_files`, `SendUserFile` або `/mnt/user-data/outputs`; `open_page.py --print-only` друкує шляхи |

Сторінка на `file://` зберігає мову й згорнуті панелі в `localStorage`; працює і без мережі (шрифти IBM Plex тоді замінюються системними).
