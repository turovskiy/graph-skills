# Next session memo - graph-skills

Сесія 2026-10-14.

## Shipped

- Плагін `skill-graph` 1.0.0 (`cc77c99`) на основі скіла `_tmp/skill-graph.skill`: маніфести плагіна й маркетплейсу `graph-skills`, переписані `scan_skills.py` і `build_graph.py`, новий `sgenv.py` (WSL/Windows шляхи, робоча тека, UTF-8), `open_page.py`, вбудовані бібліотеки в `assets/vendor` з SRI для `--cdn`, довідка `references/environments.md`, тести, `tools/package.py`.
- Версія 1.1.0 (`1fa2d33`): `build_graph.py --artifact` (сторінка без власного doctype/head/body для інструмента Artifact), суцільні ноди замість прозорих, `retype` рахується як вердикт.
- Перший справжній прогін на skills користувача (WSL, профіль `code`): 125 skills, 225 зв'язків, 37 проблем. Вердикти в `~/.cache/skill-graph/overrides.json`, артефакт https://claude.ai/artifact/XHCdtC6vf2kJ8EXPnqAXps (версія 2).
- Обидва коміти запушено в `origin/master`.

## Key decisions

- Профілі скану замість одного обходу всіх тек: WSL, Windows, акаунт Claude і пісочниця мають різні інвентарі з різними шляхами, змішування дає хибні дублікати.
- Плагіни читаються з `installed_plugins.json` + `enabledPlugins`, а не обходом `~/.claude/plugins`: там каталоги маркетплейсів і всі закешовані версії.
- Бібліотеки сторінки вбудовуються за замовчуванням (~950 KB): сторінка мусить відкриватись офлайн, з `\\wsl.localhost` і як артефакт; `--cdn` лишено як опцію.
- Робоча тека постійна (`~/.cache/skill-graph`, `%LOCALAPPDATA%\skill-graph`), бо від неї залежить повторне використання вердиктів, а `/tmp` чиститься при падінні WSL.
- Невирішені кандидати на биті посилання лишаються на сторінці до вердикту (в оригіналі зникали, щойно `missing_keep` був непорожній).
- WSL-відкривач сторінки - `explorer.exe`, а не `cmd.exe start`: WSL interop псує порожній аргумент `""`.
- Пуш прямо в `master`, як у сусідніх репозиторіях користувача.

## State

- Гілка `master`, синхронна з `origin/master` після `1fa2d33`.
- Тести: 22 у `tests/test_skill_graph.py`, усі проходять. `tools/package.py --check` і `claude plugin validate` пройшли.
- Паритет перевірено: нативний Windows Python 3.12 і WSL `--profile windows` дають однакові skills і зв'язки.
- `dist/` у `.gitignore`; архіви збираються `python3 tools/package.py`.

## In progress

- Нічого не розпочатого. Не перевірено вживу: встановлення через `/plugin marketplace add turovskiy/graph-skills` з GitHub, завантаження `.skill` у claude.ai/Desktop, прогін у пісочниці claude.ai (`--profile sandbox`) і в Cowork.
- Claude Code відкидає частину описів skills, коли їх понад 120: у тесті `skill-graph:skill-graph` завантажився без опису. Опис скорочено до 558 символів; чи вистачить, не відомо.

## Next priorities

1. Встановити плагін з GitHub у WSL і на Windows, перевірити, що skill підхоплюється за фразою «побудуй граф моїх skills».
2. Завантажити `dist/skill-graph.skill` в акаунт Claude і прогнати в claude.ai (профіль `sandbox`).
3. Виправити знайдене в графі користувача: перевстановити плагіни `alexturik-skills` у WSL (6 записів без тек у кеші, звідси биті посилання на `wp-diagnost` і `spylt-animation-kit`).
4. Окремі робочі теки для профілів `windows` і `desktop` (`--work ~/.cache/skill-graph/<профіль>`) і прогін з вердиктами на кожному.
