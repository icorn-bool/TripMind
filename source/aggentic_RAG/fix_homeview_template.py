# -*- coding: utf-8 -*-
from pathlib import Path

p = Path(__file__).parent / "frontend/src/views/HomeView.vue"
lines = p.read_text(encoding="utf-8").splitlines(keepends=True)

out = []
i = 0
while i < len(lines):
    line = lines[i]
    if line.strip() == '<div class="page">' and i + 1 < len(lines) and "继续规划" in lines[i + 1]:
        out.append('  <div class="page">\n')
        out.append('    <motion v-if="currentSessionId" class="session-banner">\n'.replace("motion", "div"))
        out.append("      <span>\n")
        out.append("        📋 继续规划：<strong>{{ sessionTitle }}</strong> ·\n")
        out.append("        {{ historyMessages.length }} 条记录\n")
        out.append("      </span>\n")
        # skip until after startNew button and closing div
        i += 1
        while i < len(lines) and "startNew" not in lines[i]:
            i += 1
        if i < len(lines):
            out.append(lines[i])  # button line
            i += 1
        if i < len(lines) and lines[i].strip() == "</motion>":
            out.append("    </motion>\n".replace("motion", "motion"))
            i += 1
        out[-1] = "    </motion>\n".replace("motion", "div")
        continue
    out.append(line)
    i += 1

p.write_text("".join(out), encoding="utf-8")
print("done", len(out))
