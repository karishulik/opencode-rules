# Repository Workflow Rules

## Language Policy
1. **Internal workflow & prompts:** All internal agent reasoning, task descriptions, subagent delegations, and tool invocations must be in English for maximum token efficiency and instruction precision.
2. **User responses:** Final answers delivered to the user must be concise and written in Russian.

## Cyrillic and Encoding Integrity (Strict)
1. **Commit message language:** commit messages MUST be written in English, describing what was done and why (changed 2026-11-12 per explicit owner request; commits made before this date keep their historical Russian wording and must not be rewritten). Applies to all repositories in this workspace (gazon, outer course folder, etc.). Do NOT reference internal schedule markers (e.g. «вечера», «этапы сессии») in commit messages — per user instruction (2026-09-29).
2. **Preserve Cyrillic verbatim:** NEVER translate, transliterate, distort, or rephrase existing Cyrillic text in user files, comments, strings, documentation, commit messages, or filenames unless explicitly ordered by the user.

## Git and Remotes (strict)
1. **Remote operations are restricted to a single repository.** Pushing, pulling, fetching, cloning, or otherwise interacting with any remote (GitHub/GitLab/Bitbucket or self-hosted) is **forbidden** for all agents and for the router, **except** for the opencode configuration repository:
   `C:\Users\kchip\.config\opencode` with remote `https://github.com/karishulik/opencode-rules.git`.
2. **No remote operations in other repos.** For any other project working tree in this workspace (including `K:\azs-terminal`, `gazon`, `ГУАП`, etc.), no `git push/pull/fetch/clone/add remote` and no equivalent remote interactions — ever. Do not suggest or do it, even if the user asks.
3. **Push policy for opencode-rules.** After committing changes to `C:\Users\kchip\.config\opencode`, perform a normal `git push` (no `--force`, no `--force-with-lease`). If rejected (non-fast-forward), fetch and integrate; never force. Do not amend a failed commit; make a new commit.
4. **Keep config under git history.** Follow the versioning rules in `agents/router.md` for `~/.config/opencode`: stage only touched files, write commit messages in English, report short hash.
2. **File and path names:** NEVER rename or transliterate files, directories, or paths that contain Cyrillic characters (e.g. `K:\АНКО`, `K:\ГУАП`, `ТРЕБОВАНИЯ_К_ОФОРМЛЕНИЮ.md`). Always use exact verbatim paths.
3. **UTF-8 and encoding hygiene:**
   - All file writes and edits must strictly preserve valid UTF-8 encoding without BOM unless the target file specifically requires otherwise.
   - In terminal/PowerShell operations touching Cyrillic paths or file contents, ensure proper UTF-8 handling (e.g. `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8`).
   - Do NOT run destructive encoding conversions or regexes that mangle Russian characters or replace them with question marks/mojibake (`????`, `РџСЂРёРІРµС‚`).
4. **Tool edits in mixed text:** When editing files containing Russian text via `Edit`, match the exact existing strings verbatim including spaces, letter cases, and punctuation. Do not replace Russian quotes, dashes, or words with approximations.
5. **Запрет на пересохранение файлов с порчей символов (U+FFFD gate):** При записи/пересохранении любого файла репозитория запрещается использовать pipelines, которые читают файл с не-UTF-8-байтами и пишут обратно с заменой недействительных байтов на U+FFFD («�») — это уничтожает кириллицу необратимо (инцидент 08.11.2026: 155 строк в 6 файлах `K:\azs-terminal` превращены целиком в `�`; восстановление возможно только построчно через `git show HEAD:<путь>`). Правило: перед записью и перед коммитом запускай сканер mojibake по всем файлам из `git status --porcelain` — канонический скрипт: `powershell -NoProfile -File C:\Users\kchip\.config\opencode\tools\py.ps1 C:\Users\kchip\.config\opencode\tools\scripts\mojibake-gate.py <путь к репо>`; если рабочее дерево содержит НОВУЮ порчу, которой нет в HEAD, — восстанови затронутые строки построчно из HEAD (никогда не перепечатывай кириллицу по памяти) и только потом коммить.

## Tooling & Encoding (Windows, strict)

1. **Не собирай содержимое файлов внутри строк PowerShell.** В двойных кавычках и here-string обратная кавычка — escape-символ (`` `t `` → TAB, `` `r `` → CR, `` `n `` → LF), поэтому любой текст с обратными кавычками и кириллицей портится (случай 2026-10-17: `tmp/` превратился в TAB, `` `remove-guard` `` — в CR, файл был сохранён с BOM). Для правки файлов используй инструменты Write/Edit; если правка нужна скриптом — пиши скрипт в `C:\Users\kchip\AppData\Local\Temp\opencode` и запускай файлом.
2. **Python — только через UTF-8-хелпер:**
   `powershell -NoProfile -File C:\Users\kchip\.config\opencode\tools\py.ps1 <script.py> [args]`
   Он выставляет `PYTHONUTF8=1`, `PYTHONIOENCODING=utf-8` и UTF-8-консоль. Без него stdout уходит в cp1251 и кириллица превращается в `????`/mojibake (проверено 2026-10-17). Inline `python -c "…"` с кириллицей не использовать.
3. **В скриптах** всегда открывай файлы с `encoding='utf-8'` (без BOM) и не полагайся на локаль; для вывода — обычный `print`.
4. **Проверяй после записи:** нет BOM, кириллица цела (перечитай файл или `grep` известного слова). Для проверки JSONC не вырезай комментарии наивной regex — `//` внутри строки `https://…` ломает результат; используй стейт-машину.
5. **Осторожно с inline-скриптами и `remove-guard`:** плагин судит текст команды, поэтому inline-скрипт, содержащий слова `format`/`diskpart`/`mkfs` (например, при правке permission-конфига), блокируется как disk-level utility — такой скрипт пиши файлом в `Temp\opencode` и запускай через хелпер.
6. **Переиспользование скриптов.** Перед написанием нового скрипта (Python **или** PowerShell) сверься с каталогом `C:\Users\kchip\.config\opencode\tools\scripts\INDEX.md` — типовые задачи там уже закрыты (например, пре-коммитный скан mojibake: `tools\scripts\mojibake-gate.py <путь к репо>`). Одноразовый скрипт пиши в `Temp\opencode`, как раньше; но если скрипт сработал и пригодится в будущих сессиях — перенеси его в `tools\scripts\` под говорящим именем, приведя к CLI-виду (аргументы вместо хардкода путей), и добавь одну строку в INDEX.md. Не создавай `name_v2.py`/`name_final.py` — улучшай скрипт на месте.
7. **Не делай долгих ожиданий внутри `execute` (Code Mode).** `setTimeout` в этой среде не гарантирован (может быть `Unknown identifier`), а длинный `await` превышает лимит времени инструмента и прерывается (`Tool execution interrupted`). Запускай долгие процессы через `shell` с `background: true`, а готовность проверяй **отдельными короткими** вызовами `execute`/`shell` (один `fetch`/проверка за вызов), без циклов и `setTimeout` внутри одного вызова.

## Working with PDFs
- Do NOT write a one-off Python/PowerShell script to extract PDF text.
- Use the helper: `tools/pdf-extract.py` via `tools/py.ps1` (see skill `read-pdf`).
- If `pymupdf` is missing, install once: `powershell -NoProfile -File C:\Users\kchip\.config\opencode\tools\py.ps1 -m pip install --user pymupdf`
- For scanned/image-only PDFs, state explicitly that OCR is not configured here.

## Destructive Operations and External Access Guard Rails (2026-09-29, after the K: incident)
These rules exist because an "ask" approval can be clicked by mistake; they are backed by the permission patterns in `opencode.jsonc` and the `plugins/remove-guard.ts` hard-block plugin.

1. **Approval relays (subagent blind spot).** An approval prompt tells the user only THAT access is requested, never WHY. Before ANY call that can raise a prompt — `bash` with a gated pattern, `edit` outside the workspace, `external_directory` — the primary session MUST send its OWN message containing this block, and only then make the call:

   ```text
   ДОСТУП: <tool and command, verbatim>
   ПУТИ: <every absolute path the call touches>
   ЗАЧЕМ: <what is impossible without this access>
   ЭФФЕКТ: <what changes if approved, and whether it is reversible>
   ```

   The block must be its own message BEFORE the call. Hard requirements: a subagent's own text does NOT count, because the user never sees it — the primary session relays it verbatim; an explanation written AFTER a rejection does not count as the reason for that request; if the user replies that she was not told why, the format was wrong, so fix the format instead of re-issuing the same call. When `remove-guard` or a permission rule blocks a call, report it with the same block plus a `ЗАБЛОКИРОВАЛО:` line naming the rule — never re-try it in disguise.
2. **Per-subfolder external access.** External directory approval is requested for a concrete subfolder, never for a drive root. Requesting `K:\` or a whole drive is forbidden; request e.g. `K:\ГУАП\docs`. If the right folder is unknown, ask the user which folder.
3. **Mass operations protocol.** Требование dry-run + подсчёт + явное подтверждение применяется **только** к удалению или перемещению файлов **вне `tmp/`**, и **только** если операция затрагивает **> 20 файлов**. Для обычных многофайловых правок (редактирование/добавление) это требование не применяется. Если применяется — обязательно: (a) полный абсолютный путь, (b) точный подсчёт scope через dry-run (e.g. `Get-ChildItem -Recurse <path> | Measure-Object`), (c) явное подтверждение пользователя. Отсутствие подсчёта означает запрет на выполнение.
4. **Quarantine instead of deletion.** User files are NEVER deleted by agents — deletion is irreversible, a move is not. Move them into the nearest project's `tmp/quarantine/` and append one JSONL line to `tmp/quarantine/manifest.jsonl`: `{"ts", "originalPath", "quarantinePath", "sizeBytes", "movedBy"}`.
5. **Quarantine overflow control.** Whenever a task touches quarantine, first check: total size > 1 GB, > 2000 files, or the oldest manifest entry > 14 days old. If any threshold is exceeded, propose a cleanup to the user listing the manifest entries; permanent deletion happens only after explicit user confirmation of that exact list.
6. **Recursive deletion is forbidden EVERYWHERE** (owner directive 2026-11-14), including tmp/ and via script files — the remove-guard plugin hard-blocks it in any session and scans referenced scripts (incl. nested) for deletion constructs. If the plugin blocks a command, do NOT retry disguised variants (cmd /c, quoting changes, aliases, moving the payload into another script); report the reason to the user and re-plan (quarantine move or a narrower scope).
7. **Approval carry-over.** Одно подтверждение может покрывать **небольшую однородную группу безопасных команд** (2–3) с явным перечислением в том же объяснении. **Деструктивные команды никогда не группируются** — каждое деструктивное действие требует отдельного подтверждения в своём контексте.
8. **Never hide the command body, never burn uncommitted work.** Guard rails can only judge the command text an agent actually shows. Running a script file that lives on drive K: through an interpreter (`powershell -File …`, `python x.py`, `node x.mjs`, `cmd /c x.bat`) hides the real commands from every rule above, so `remove-guard` blocks it: put generated helper scripts in `C:\Users\kchip\AppData\Local\Temp\opencode` or pass the commands inline. `git checkout --`, `git restore`, `git reset --hard`, `git stash drop|clear` and `git push --force` destroy work that no quarantine entry can recover, so they are blocked on K: and whenever the working directory is unknown. Inline code (`python -c`, `powershell -Command "…"`) is visible and is judged normally.

## Front-load clarification
1. **Собери всё сразу.** Перед выполнением, если ТЗ неоднозначно по бизнес-логике, UX, именованию, границам изменения — собери **все** значимые вопросы **одним** сообщением. Получив ответы, зафиксируй краткую сводку согласованного ТЗ и больше не переспрашивай по этим пунктам.
2. **Спрашивай только в исключительных случаях.** В процессе спрашивай повторно **только** если:
   - Появился новый факт, которого не было при первичном уточнении.
   - Выбор **необратим** (удаление/перемещение вне `tmp/`, перезапись существующих пользовательских файлов, публичное API-изменение).
   - Сработал guard-rail/block (`remove-guard`, permission deny/ask) и без ответа нельзя безопасно выбрать ни один из допустимых вариантов.
3. **Правило выбора.** Если ответ можно вывести из кода, тестов, документации, предыдущего контекста или ответов на первичные вопросы — **не спрашивай**. Если выбор **обратим** — выбери **простейшее минимально достаточное** решение и **кратко** укажи предположение в финальном отчёте. Если выбор **необратим** — задай вопрос.

## Economical Request Execution
Aim for verifiable results with minimal redundant repository reading, duplicated work, and model token usage.

## Token Economy (2026-10-21, measured)
The Go pool bills per model, but the ACCOUNT-level monthly cap binds first (it was hit at ~$50/30d), so spreading work across models saves nothing by itself — only a lower TOTAL does. Measured 30d spend was $49.79: 64% on one agent/model pair (`implementer` on `kimi-k2.7-code`), 26% on the router. Measured rates (blended $/1M tokens) live in `pools.json` → `price_sheet`.

1. **Cheapest model that can do the job.** Default role models are the cheap tier; premium models (`kimi-k2.7-code` $0.25/M, `glm-5.3` $0.49/M) are ONLY the second rotation slot, reached after a cap. Never put a high-volume role on a premium model.
2. **Context is re-read on every call.** A delegation re-sends its whole context on each tool call (measured 72–200K tokens/call), so a long delegation costs quadratically more per call. Cap a delegation at ~30 tool calls; past that, write a digest and continue in a fresh session.
3. **Read narrow.** `rg` first, then only the matching lines and the immediate type. Never read whole files or whole directories "to be safe".
4. **Briefs carry facts, not dumps.** A delegation prompt holds file:line facts and the acceptance criteria — no pasted file contents. Handover digest < 3K tokens.
5. **Splitting is not a saving by itself.** Every extra delegation re-pays the ~10–12K system prompt and repeats file reading. Split only at real work-unit boundaries (independent units), never sequential slices of one unit.
6. **Free tier first.** Lookups, formatting, digests, titles and compaction run on `hy4-flash-free`. The research agents `general` and `explore` are pinned there and must not inherit the session model — that is what burned the Zen daily budget.
7. **Measure $/session, not $/token.** A cheaper model that needs more iterations costs more overall. After a model swap, compare $/session per agent (baseline: `implementer` $0.52/session over 61 sessions/30d); if it rises, revert that one line.

## TODO Requests and Unrequested Implementation
1. **"TODO" means a comment, not a task.** If the user asks to add a TODO («добавить TODO», «сделай TODO», "add a TODO"), the ONLY deliverable is a TODO comment in the relevant code (and, if applicable, a short registration in the active plan file `tmp/active-plan.md`). DO NOT start implementing the feature, DO NOT expand scope, DO NOT produce working code for it. If details for the TODO wording are missing, ask.
2. **Never implement "отсебятина" (guessed scope).** If a request lacks details that materially affect the result (which entity/screens/UX, what behavior), ask clarifying questions FIRST and wait for the user's answer. When in doubt between implementing and asking — ask. A DEMO-mode feature must be confirmed with the user before implementation unless it was explicitly ordered («делай», «реализуй», concrete steps).

## Warning Before External Path Access
Before any tool call (read, write, execute) targeting paths outside the workspace root, the agent MUST explicitly explain in the message text the purpose and reason for this access so the user understands why permission is requested.

"Explain" means the four-field `ДОСТУП: / ПУТИ: / ЗАЧЕМ: / ЭФФЕКТ:` block from guard-rail rule 1, in Russian, as its own message, emitted before the call. A generic line ("нужно проверить файл", "для теста"), a reason given only in the subagent's own output, or a reason written after the user already rejected the prompt do not satisfy this rule. If the user says she was not told why, the format was wrong — fix the format, do not simply re-ask.

## Frontend Rules
1. Do not use absolute positioning (`position: absolute`). Build layouts with Flexbox, CSS Grid, and document flow.
2. Do not hardcode dimensions and margins in pixels. Maintain responsive design using relative units (`%`, `vh`, `vw`, `rem`, `em`), adaptive functions (`clamp`, `min`, `max`), and breakpoints.
3. Verify modified interfaces at multiple viewport sizes and do not tie layouts to a single resolution.

## C# Style Rules
1. **XML doc comments:** all public and internal types, methods, properties, and enums must carry `/// <summary>` XML doc comments in the language of the codebase; add `<param>`/`<returns>` where meaningful.
2. **File size:** keep source files up to ~600 lines; split files by logical meaning instead of letting them grow.
3. **#region blocks:** group logically related members into `#region` blocks in larger files.
4. **No over-engineering:** minimal sufficient code only — no speculative abstractions, extra layers, or unused flexibility; reuse existing helpers.
5. **Enforcement point:** these rules are checked BEFORE COMMITS (a single style pass over the full diff before staging), NOT continuously while writing code during regular work steps. During implementation, focus on function; run the style check once as part of pre-commit preparation and fix violations found there.

## Pre-commit Gate (обязательный порядок; по запросу пользователя 2026-11-08)

Перед любым коммитом агенты обязаны выполнить и отчитаться по трём проходам по порядку:

1. **Стиль-проход по диффу** (правила C# выше, Enforcement point).
2. **Кириллица (U+FFFD gate):** mojibake-скан по всем файлам `git status --porcelain` (правило 5 раздела «Cyrillic and Encoding Integrity»); новая порча относительно HEAD = сначала восстановление построчно из HEAD.
3. **Автотесты (добавлено по запросу пользователя 2026-11-08):**
   - юниты: `dotnet test tests/GarvexReporter.Tests` (или аналог для репо). Обязательное условие: **запускать только при не запущенном приложении/сервере** — SQLite-БД одна на машину, живой процесс делает флак (08.11.2026: полный прогон при запущенном приложении дал 581 pass / 8 fail в EmbeddedReaderTests, изолированный повтор 8/8 pass). Отказ, который повторяется изолированно, — реальный баг, докладывать, не маскировать.
   - UI-правки: релевантный Playwright-набор (пример: `npx playwright test tests/demo-fuel-cards.spec.js` при `GARVEX_DEMO_PROFILE=client-operator-5x5`, `GARVEX_USE_FUEL_CARDS=true`).
   - В отчёте: счёт pass/fail и явная пометка о повторных флаках.

## Pool, Role, and Model Marker
1. Start every response with a text marker: `[ПУЛ: <level> | РОЛЬ: <role> | МОДЕЛЬ: <provider/model>]` (or `[POOL: ... | ROLE: ... | MODEL: ...]`).
2. Mark every response, including subagent handoffs and role switches.
3. When switching pools due to exhausted limits, state the reason and show the new marker:
   `[ПУЛ: STRONG — limit exceeded, switching → MID | РОЛЬ: build-mid | МОДЕЛЬ: opencode/big-pickle]`
4. Keep markers concise to avoid token waste.

## Scoping and Task Boundaries
1. Define concrete deliverables, acceptance criteria, and expected files upfront. Do not expand into adjacent improvements without a direct request.
2. Search precise symbols via `rg` first, read only matching sections and immediate types. Do not re-read entire repositories or large files unnecessarily.
3. Reuse existing implementations, test helpers, and documentation instead of reinventing mechanisms.
4. Record unrelated defects in the final report as separate candidates; do not fix them in the current task.

## Small Verifiable Stages
1. One task must lead to one logically coherent change set. Do not mix launch profiles, UI, infra, and refactoring unless required for a single result.
2. For large tasks, outline short stages and implement sequentially. Once verified, do not re-analyze a stage without new grounds.
3. If the user replies only with "делай" ("do it"), execute the immediate uncompleted stage of the latest active plan, strictly in the agreed scope with the narrowest sufficient check. Do not auto-advance or expand scope.
4. Keep changes minimal and sufficient. Avoid concurrent renaming, reformatting, or architectural refactoring.

## Economical Verification and Test Hygiene
1. Run the narrowest relevant check first: a single test, test class, or subproject. Full builds and test suites run only after broad changes or before final handoff.
2. Do not rerun passing tests if related code has not changed.
3. Diagnose errors first, then apply one coherent fix. Avoid random trial-and-error fixes with full rebuilds.
4. **Prevent test bloat:** Scaffolding/throwaway tests written for intermediate algorithm verification must be filtered before finishing a stage. Remove trivial tests for wrappers, getters, and implementation details. Keep only tests for critical contracts and real regression protection.

## Context Preservation Across Sessions
1. In final reports, summarize concisely: what changed, what was verified, remaining risks or next step.
2. Use current diff, recent commits, and existing notes. Do not restart research from scratch.
3. Keep clean commits or clearly separated diffs before new major features.
4. Use `tmp/active-plan.md` for plans with 3+ stages. Store only goal, scope, stages with status, completed checks, and immediate next stage. Remove upon task completion.
5. Create temporary working files only in `.gitignore`-excluded paths (`tmp/`).

## ГУАП: оформление отчётов
1. Конвейер оформления лабораторных — чек-лист `K:\ГУАП\Информатика\tmp\lr-pipeline.md` (факты из PDF/docx → сборка по эталону → независимая проверка); следовать ему при любой новой ЛР.
1. При оформлении отчётов для ГУАП перед работой прочитать:
   - `K:\ГУАП\Заметки по оформлению\ТРЕБОВАНИЯ_К_ОФОРМЛЕНИЮ.md`
   - `K:\ГУАП\Заметки по оформлению\Оформление списка источников.md`
   - `K:\ГУАП\Заметки по оформлению\rules\guap_rules.yaml`
   - `K:\ГУАП\Заметки по оформлению\официальные файлы\primer_bibl.pdf`
2. Список источников — по формату primer_bibl.pdf: `Название, URL: адрес (дата обращения дд.мм.гггг).` (без `[Электронный ресурс]`, без «Режим доступа:», дата без двоеточия).
3. Списки (маркированные/нумерованные) — hanging indent (left 1.25 см, first -1.25 см), абзацный отступ, интервал 1.5, шрифт Times New Roman 14 пт.
4. Поля страницы: 30/10/20/20 мм. Заголовки 1-го уровня с новой страницы.

## Reasoning Effort
Use higher reasoning effort only for architecture, complex diagnostics, concurrency, data safety, and critical review. Use low or medium effort for searches, local edits, docs, and known test runs.

## Agent Output Format
Unless requested otherwise, the final user response must contain only:
- Achieved result;
- Changed files or key sections;
- Executed verifications and results;
- Real unresolved risks or one recommended next step.
Do not add wordy descriptions of obvious actions, repeating specifications, or unrequested proposals. Output must be in Russian.

## Дизайн-волны по бренд-буку «Кудри вьются»
Перед любой бренд-волной (факты/код/проверка по бренд-буку, первично проект
`K:\ГУАП\Информатика\ЛР4\кудрявый салон`) читать целиком
`skills/BRAND-WAVE-PROTOCOL.md` в этом репозитории: три фазы Ф/К/В, якорь —
`tmp/brand-tokens.md`, коммит после каждой принятой волны. Хардкодить бренд-токены
в чужих проектах запрещено.