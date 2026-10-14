# data.json

Пише `scan_skills.py`, читає `build_graph.py`. Усі значення-коди англійські; підписи українською й англійською живуть у сторінці.

```json
{
  "snapshot": "2026-10-14",
  "profile": "code",
  "env": "wsl",
  "project": "/home/me/repo",
  "roots": ["code: /home/me/.claude", "project: /home/me/repo"],
  "agents": ["forge-writer", "general-purpose"],
  "inactive": [{"name": "wp-diagnost", "reason": "plugin wp-toolkit@alexturik-skills is installed but disabled"}],
  "skills": [
    {
      "name": "forge-pipeline",
      "kind": "skill",
      "source": "plugin",
      "origin": "plugin",
      "package": "seo-content-forge",
      "category": "seo-content-forge",
      "invocation": "auto",
      "desc": "frontmatter description",
      "path": "/home/me/.claude/plugins/cache/seo-content-forge/seo-content-forge/0.6.1/skills/forge-pipeline",
      "main": "/home/me/.claude/plugins/cache/seo-content-forge/seo-content-forge/0.6.1/skills/forge-pipeline/SKILL.md",
      "files": 2,
      "kb": 42
    }
  ],
  "links": [
    {
      "id": "forge-pipeline>forge-writer",
      "from": "forge-pipeline",
      "to": "forge-writer",
      "type": "call",
      "target_kind": "agent",
      "location": "",
      "file": "forge-pipeline/SKILL.md",
      "src": "/home/me/.claude/plugins/cache/.../skills/forge-pipeline/SKILL.md",
      "line": 42,
      "evidence": "Запусти агента `forge-writer` з брифом...",
      "count": 3
    }
  ]
}
```

| Поле | Значення |
|---|---|
| `profile` / `env` | профіль скану (`code`, `windows`, `desktop`, `sandbox`, `none`) і де працював скрипт (`wsl`, `windows`, `linux`, `macos`, `sandbox`) |
| `inactive` | імена, що встановлені, але не діють у цьому профілі, з причиною |
| `skills[].name` | унікальне ім'я; якщо два записи мають одне ім'я, другий отримує `плагін:ім'я` (як його показує Claude Code) або `ім'я@origin` |
| `skills[].kind` | `skill` (тека з SKILL.md) або `command` (`commands/*.md` плагіна, `~/.claude/commands`, `.claude/commands` проєкту) |
| `skills[].source` | `own` (свої), `plugin` (з пакета плагіна), `builtin` (Anthropic: `/mnt/skills/public`, manifest `creatorType: anthropic`) |
| `skills[].origin` | звідки взято: `personal` (`~/.claude`), `project`, `synced` (синхронізовано з акаунта в Claude Code), `account` (Claude Desktop), `sandbox`, `plugin`, `custom` (`--root`) |
| `skills[].path` / `main` | абсолютна тека skill і головний файл у форматі ОС, де працював скан; потрапляють у завдання для агента |
| `skills[].invocation` | `manual`, якщо у frontmatter `disable-model-invocation: true`, інакше `auto` |
| `links[].type` | `call`, `recommend`, `mention`, `runs`, `idle` (див. classification.md) |
| `links[].target_kind` | `skill`, `agent`, `missing`, `script`; `runs` і `idle` завжди ведуть на `script` |
| `links[].location` | для скриптів: `in-skill`, `in-plugin` (спільна тека плагіна), `outside`; для інших порожньо |
| `links[].id` | `from>to`, унікальний |
| `links[].src` / `line` | абсолютний шлях файлу з доказом і номер рядка (для `idle` порожні) |
| `links[].count` | скільки рядків дали цей зв'язок; тип береться з найсильнішого |
| `links[].note` | необов'язково: чому відсутня ціль насправді встановлена, але неактивна |

`build_graph.py` відхиляє дані, де `to` зв'язку типу `skill` не є skill, `to` типу `agent` немає в `agents`, `missing` вказує на встановлений skill або `id` не дорівнює `from>to`.

Черга проблем на сторінці рахується з цих полів, лише для skills з `source ≠ builtin` (вбудовані skills Anthropic користувач не змінює):

- биті посилання: `target_kind = missing` і `type ≠ mention`;
- скрипти поза папкою: `type = runs` і `location = outside`;
- скрипти без згадки: `type = idle`.

Skills з `invocation = manual` - не проблема, а вибір автора: «Огляд» показує їх окремим розділом «Лише явний виклик».

Skills без жодного зв'язку з іншими skills, агентами чи відсутніми skills - **не проблема**: сторінка показує їх лише фільтром «Без зв'язків» у вкладці «Усі skills».
