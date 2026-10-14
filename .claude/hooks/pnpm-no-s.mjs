#!/usr/bin/env node
// PreToolUse для Bash: pnpm 12 (packageManager у package.json) не знає `-s` і падає
// з `unexpected argument '-s'` - так зламались виклики в дев'яти сесіях (2026-10-02…05).
// Код 2 повертає агенту підказку замість запуску.
let input = '';
process.stdin.on('data', (chunk) => (input += chunk));
process.stdin.on('end', () => {
  let command = '';
  try {
    command = JSON.parse(input).tool_input?.command ?? '';
  } catch {
    process.exit(0);
  }
  if (/(^|[;&|(]|\$\()\s*pnpm(\s+--?[\w-]+(=\S+|\s+[^-\s]\S*)?)*\s+-s(\s|$)/m.test(command)) {
    console.error("pnpm 12 не знає -s: пиши pnpm --silent <команда> або просто pnpm <команда>.");
    process.exit(2);
  }
});
