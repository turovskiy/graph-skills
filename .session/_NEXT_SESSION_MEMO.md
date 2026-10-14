# Next session memo - graph-skills

Сесія 2026-10-14 (друга).

## Shipped

- 1.2.0 (`b0c249b`): `disable-model-invocation: true`, запуск `/skill-graph:skill-graph`; завдання зі сторінки починається з цієї команди; `release/skill-graph-plugin.zip` у репо, `package.py --check` ловить застарілий zip.
- 1.2.1-1.2.2: шлях до скриптів у SKILL.md через `${CLAUDE_PLUGIN_ROOT}`, `find` як запасний варіант.
- 1.3.0 (`7544ed7`): плагін у `plugins/skill-graph/` (маркетплейс `source: ./plugins/skill-graph`), `scan_skills.py --plugin-root`, поля підсумку `install` і `duplicates`.
- 1.3.1 (`7869771`): профіль `sandbox` під перевірену розкладку чату Claude Desktop, склеювання однакових копій, скан `~/.claude/plugins/synced`.
- 1.4.0 (`8e34cc1`): «Лише явний виклик» - окремий розділ «Огляду», не проблема.
- 1.4.1 (`06621ee`): скрипти з крапкою в імені (`hitl-loop.template.sh`) розпізнаються як згадка.
- 1.4.2 (`798b3fe`): вбудовані skills Anthropic не дають проблем (сканер і сторінка).
- Плагін встановлено у WSL з GitHub (`claude plugin marketplace add turovskiy/graph-skills`), зараз 1.4.2.
- Поза репо: рядок про `verify-signature.mjs` у `~/.claude/skills/identity-anchor/SKILL.md` (не закомічено, у `~/.claude` є чужі незакомічені зміни); архів `C:\temp\identity-anchor.skill` для заміни skill в акаунті.

## Key decisions

- Шлях до плагіна передається скрипту аргументом: за plugins-reference `${CLAUDE_PLUGIN_ROOT}` підставляється в текст SKILL.md, але не потрапляє в оточення Bash агента.
- Номер версії піднімається на кожну правку: Claude Code оновлює плагін лише за зміною `version`.
- Розкладку чату Desktop узято з живого прогону користувача, а не з вихідного skill: builtins у `/mnt/skills/public`, skills акаунта в `~/.claude/skills/synced/<bucket>` і дзеркалах `/mnt/skills/{user,private,organization}`, плагіни в `~/.claude/plugins/synced/<bucket>/<плагін>`.
- Однакові копії (імʼя + хеш SKILL.md) у пісочниці рахуються один раз; skill плагіна ніколи не склеюється з власним - це справжній дубль.

## State

- Гілка `master`, синхронна з `origin/master`. Тести: 33, усі проходять. `package.py --check` і `claude plugin validate` (маркетплейс і плагін) пройшли.
- У Claude Desktop на момент закриття стояла 1.3.1 (локальний `rpm/plugin_014GNJ...`), правки 1.4.x туди ще не дійшли.

## In progress

- Користувач має оновити плагін у Desktop до 1.4.2 і перевірити «Скрипти без згадки» (очікувано 3: `impeccable` x2, `identity-anchor`).
- Користувач має завантажити `C:\temp\identity-anchor.skill` в акаунт Claude (видалити старий, якщо не замінюється).
- Не перевірено: чи Claude Desktop враховує `disable-model-invocation` у плагіні з zip; Claude Code на Windows - плагін не встановлено.
- Невідомо, звідки агент у Desktop бере шлях `/mnt/skills/plugins/skill-graph:skill-graph` (двічі пробував його першим); запасний `find` рятує.

## Next priorities

1. Отримати від користувача результат 1.4.2 у Desktop; якщо щось зайве лишилось - розбирати за `install`/`duplicates`.
2. Розпізнавати згадку скрипту без розширення (`python scripts/check_fillable_fields` у `pdf/FORMS.md`).
3. Встановити плагін у Claude Code на Windows і прогнати там.
4. Вирішити, чи комітити правку `identity-anchor` у репо `claude-code-wsl` (`~/.claude`).
