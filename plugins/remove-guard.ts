import type { Plugin } from "@opencode-ai/plugin"
import * as fs from "fs"
import * as path from "path"

// remove-guard — hard safety net for destructive deletions.
// Installed 2026-09-29 after a recursive-deletion incident on drive K:.
// The permission patterns in opencode.jsonc match the command string and can
// be evaded (cmd /c del, quoting, wrappers, case variants); this plugin scans
// the actual bash command and hard-blocks (throws) the most dangerous shapes
// even when permission rules already allowed them.
//
// Policy:
// - Destructive command mentioning drive K: → always blocked. Permanent
//   deletion on K: is done manually by the user, never by an agent.
// - Relative deletion target while the call's working directory sits on K: →
//   also blocked. Such a target necessarily resolves onto K:, so the absence of
//   a literal "K:" in the command is not evidence that K: is untouched.
// - Recursive deletion is forbidden EVERYWHERE (owner directive 2026-11-14),
//   including tmp/Temp paths, other drives and relative targets. Agents move
//   items to tmp/quarantine/ instead; permanent deletion is done manually.
// - Scripts referenced by interpreter commands are content-scanned (including
//   nested scripts, depth ≤ 2): deletion constructs inside a script file →
//   blocked, so wrappers cannot smuggle recursive deletion past the scan.
// - Drive-root targets (X:\* / X:\") in any deletion command → blocked.
// - format / diskpart / clear-disk → always blocked (belt and braces; the
//   permission layer already denies them).
// - Unrecoverable git operations on K: → blocked. `git checkout -- .` throws
//   away uncommitted work that no quarantine manifest can recover (incident
//   2026-09-29 19:30, before these rules existed).
// - Interpreter/script indirection that hides the command body from this scan
//   → blocked when the script lives on K:. See SCRIPT_RUNNER.

type Verdict = { kind: "ok" } | { kind: "block"; reason: string }

const DELETE_VERB = new RegExp(
  [
    String.raw`\brm\b`,
    String.raw`\bdel\b`,
    String.raw`\berase\b`,
    String.raw`\brd\b`,
    String.raw`\brmdir\b`,
    String.raw`\bdeltree\b`,
    String.raw`remove-item`,
    String.raw`remove-itemproperty`,
    String.raw`\bunlink\b`,
    String.raw`\bshred\b`,
    String.raw`git\s+clean`,
    String.raw`shutil\.rmtree`,
    String.raw`\brmtree\b`,
    String.raw`\brimraf\b`,
  ].join("|"),
  "i",
)

const RECURSIVE_FLAG = new RegExp(
  [
    String.raw`-recurse`,
    String.raw`(^|\s)-{1,2}(r|rf|fr)(\s|$|\b)`,
    String.raw`deltree`,
    String.raw`(^|\s)\/s(\s|\/|$)`,
  ].join("|"),
  "i",
)

// Drive root as a *target*, e.g. `K:\*`, `Remove-Item D:\`, `del /s /q E:*`
const DRIVE_ROOT_TARGET = /(^|[\s"'(=])([a-z]:\\?\*|[a-z]:\\?\s*$|[a-z]:\\$|[a-z]:$)/i

// Quoted / bare drive-root with wildcard or ending at the root
const ROOT_STAR = /([a-z]:)\*|"([a-z]:)\\*"|'([a-z]:)\\*'/i

const UNC_ROOT_TARGET = /\\\\[^\s/"']+\\(\*|"\s*|'\s*$|\s*$)/i

const CATASTROPHIC = new RegExp(
  [String.raw`\bdiskpart\b`, String.raw`format(-volume)?\s+[a-z]:`, String.raw`\bclear-disk\b`, String.raw`\bmkfs\b`].join(
    "|",
  ),
  "i",
)

// Git operations whose loss is unrecoverable from the working copy alone.
// `git checkout <branch>` (branch switch) is deliberately NOT matched.
const DESTRUCTIVE_GIT = new RegExp(
  [
    String.raw`\bgit\s+checkout\s+(--\s*\S|\.\s*$)`,
    String.raw`\bgit\s+restore\b`,
    String.raw`\bgit\s+reset\b[^|;&\n]*--hard`,
    String.raw`\bgit\s+stash\s+(drop|clear|pop)\b`,
    String.raw`\bgit\s+push\b[^|;&\n]*(--force\b|-f\b)`,
  ].join("|"),
  "i",
)

/**
 * Interpreter invocation that runs a script FILE: the real command body is then
 * invisible both to this scan and to the permission patterns (which see only the
 * wrapper, e.g. `powershell *`). Inline code (`-c`, `-Command`) is deliberately
 * NOT matched — its text is in the command and is judged by the rules above.
 */
const INTERPRETER =
  /(?:^|[\s"'=(;&|])(?:cmd\.exe|cmd|powershell|pwsh|bash|zsh|python3|python|py|node|perl|ruby|sh)(?=$|[\s"'=])/i

const SCRIPT_FILE_ANYWHERE = /[^\s"';|()]+\.(?:ps1|bat|cmd|sh|py|pl|rb|mjs|cjs|js)\b/gi

const K_DRIVE_ANY = /[Kk]:[\\/]/i

// Absolute filesystem path anywhere in the command (drive-letter or UNC)
const ABS_PATH = /(?:[a-z]:|\\\\)[\\/]([^\s"']|"[^"]*")+/i

// tmp/Temp no longer exempts anything: recursive deletion is banned globally.

/** True when `p` is a drive-rooted path on drive K. */
function isKPath(p: string): boolean {
  return /^[Kk]:(\\?$|[\\/])/.test(p.trim())
}

/** True when `p` has no drive letter and no UNC prefix (so it follows the workdir). */
function isRelativePath(p: string): boolean {
  return !/^[A-Za-z]:/.test(p) && !p.startsWith("\\\\")
}

/**
 * Unrecoverable git operation, judged against the location it runs in.
 * Fails closed when the working directory is unknown: an irreversible operation
 * is not worth guessing about.
 */
function judgeGit(command: string, workdir?: string): Verdict {
  if (!DESTRUCTIVE_GIT.test(command)) return { kind: "ok" }
  if (K_DRIVE_ANY.test(command) || (workdir !== undefined && isKPath(workdir))) {
    return {
      kind: "block",
      reason:
        "remove-guard: this git operation permanently throws away uncommitted work on drive K: (${command.slice(0, 120)}). No quarantine entry can recover it. Re-apply the edit, or ask the user to run it themselves.",
    }
  }
  if (!workdir) {
    return {
      kind: "block",
      reason:
        "remove-guard: no working directory is known for a destructive git command (${command.slice(0, 120)}). Re-run it with an explicit workdir, or ask the user.",
    }
  }
  return { kind: "ok" }
}

/**
 * A script file on K: hides its body from every guard rail here. Block it and
 * point at the scratch directory on C:, where the same script is allowed.
 * A script on any OTHER location is allowed to run, but its content — and the
 * content of scripts it references (depth ≤ 2) — is scanned for file/recursive
 * deletion constructs (owner directive 2026-11-14: agents must not delete,
 * the user deletes manually).
 */
const SCRIPT_DELETION_CONTENT =
  /shutil\.rmtree|os\.rmtree|\brmtree\b|rimraf|\bdeltree\b|git\s+clean|remove-item|\bos\.unlink\b|\bos\.remove\b|\.unlink\s*\(|fs\.unlink|fs\.rm\b|\brm\s+-[a-z]*[ra]|del\s+\/[sqf]/i

function scanScriptFile(abs: string, depth: number, seen: Set<string>): string | null {
  const key = abs.toLowerCase()
  if (seen.has(key) || depth > 2) return null
  seen.add(key)
  let content: string
  try {
    if (!fs.existsSync(abs) || !fs.statSync(abs).isFile()) return null
    content = fs.readFileSync(abs, "utf-8")
  } catch {
    return null
  }
  if (SCRIPT_DELETION_CONTENT.test(content)) {
    return `script "${abs}" contains file/recursive deletion constructs (Remove-Item/rmtree/unlink/…)`
  }
  for (const hit of content.matchAll(SCRIPT_FILE_ANYWHERE)) {
    const inner = hit[0]
    const innerAbs = path.isAbsolute(inner) ? inner : path.join(path.dirname(abs), inner)
    const nested = scanScriptFile(innerAbs, depth + 1, seen)
    if (nested) return nested
  }
  return null
}

function judgeScript(command: string, workdir?: string): Verdict {
  if (!INTERPRETER.test(command)) return { kind: "ok" }
  SCRIPT_FILE_ANYWHERE.lastIndex = 0
  for (const hit of command.matchAll(SCRIPT_FILE_ANYWHERE)) {
    const target = hit[0]
    const onK = isKPath(target) || (isRelativePath(target) && (!workdir || isKPath(workdir)))
    if (onK) {
      return {
        kind: "block",
        reason: `remove-guard: "${target}" runs on drive K: through an interpreter, so its real commands cannot be inspected before execution. Put generated helper scripts in C:\\Users\\kchip\\AppData\\Local\\Temp\\opencode, pass the commands inline instead, or ask the user to run the script.`,
      }
    }
    // Content scan for scripts outside K:: deletion constructs inside a script
    // would bypass every command-level rule above.
    const abs = path.isAbsolute(target) ? target : workdir ? path.join(workdir, target) : target
    const nested = scanScriptFile(abs, 0, new Set())
    if (nested) {
      return {
        kind: "block",
        reason: `remove-guard: ${nested}. Agents do not delete files — deletion is performed manually by the user.`,
      }
    }
  }
  return { kind: "ok" }
}

export function judge(command: string, workdir?: string): Verdict {
  // Script indirection hides the body from every other rule, so it is judged first.
  const scriptVerdict = judgeScript(command, workdir)
  if (scriptVerdict.kind === "block") return scriptVerdict

  if (!DELETE_VERB.test(command) && !CATASTROPHIC.test(command) && !DESTRUCTIVE_GIT.test(command)) {
    return { kind: "ok" }
  }

  if (CATASTROPHIC.test(command)) {
    return {
      kind: "block",
      reason: "remove-guard: disk-level utility (format/diskpart/mkfs) is forbidden for agents.",
    }
  }

  const gitVerdict = judgeGit(command, workdir)
  if (gitVerdict.kind === "block") return gitVerdict

  const isRec = RECURSIVE_FLAG.test(command)

  // Recursive deletion is forbidden EVERYWHERE (owner directive 2026-11-14) —
  // including tmp/Temp, other drives and relative targets. Agents move items
  // to tmp/quarantine/ with a manifest entry instead; permanent deletion is
  // performed manually by the user.
  if (isRec) {
    return {
      kind: "block",
      reason:
        "remove-guard: recursive deletion is forbidden everywhere, regardless of the target path (including tmp/Temp). Move the items to tmp/quarantine/ (with a manifest entry) or ask the user to delete them.",
    }
  }

  if (K_DRIVE_ANY.test(command) && DELETE_VERB.test(command)) {
    return {
      kind: "block",
      reason:
        "remove-guard: deletion command touching drive K: is forbidden. Permanent deletion on K: is done manually by the user.",
    }
  }

  // A relative target plus a working directory on K: deletes from K: even though
  // the command never names the drive. Incident 2026-10-01 10:57: a relative
  // `Remove-Item` of four project files passed this plugin untouched and only
  // reached the "ask" permission pattern.
  const hasAbsPath = ABS_PATH.test(command)
  if (!hasAbsPath && workdir && isKPath(workdir)) {
    return {
      kind: "block",
      reason: `remove-guard: deletion with a relative target resolves inside the working directory "${workdir}" on drive K:, where permanent deletion is done manually by the user. Move the files to tmp/quarantine/ and append a line to tmp/quarantine/manifest.jsonl, or ask the user to delete them.`,
    }
  }

  if (DELETE_VERB.test(command)) {
    // Root targets are judged before the absolute-path gate: "Remove-Item D:\" has
    // no path body after the slash but must still be blocked.
    if (ROOT_STAR.test(command) || DRIVE_ROOT_TARGET.test(command) || UNC_ROOT_TARGET.test(command)) {
      return {
        kind: "block",
        reason: `remove-guard: deletion of a drive/UNC ROOT is forbidden (${command.slice(0, 160)}).`,
      }
    }
    // Relative rm/git-clean with an unknown (non-K:) base dir is left to the
    // permission layer ("rm *" = ask); the plugin blocks absolute-path dangers.
    if (!hasAbsPath) return { kind: "ok" }
  }

  return { kind: "ok" }
}

export const RemoveGuard: Plugin = async (input) => {
  // Fallback base directory for calls that do not pass workdir: the session root
  // opencode itself reports. Without it, relative targets would be unjudgeable.
  const sessionDir = [input.directory, input.worktree].find((v): v is string => typeof v === "string" && v.length > 0)
  return {
    "tool.execute.before": async (hookInput, output) => {
      // The shell tool is reported as "shell" in this OpenCode build (router
      // and subagent sessions alike); older builds/agents may still report
      // "bash". Guard both — otherwise the guard silently never runs.
      const toolName = String(hookInput.tool ?? "")
      if (!/^(bash|shell|powershell|cmd|terminal)$/i.test(toolName)) return
      const args = (output.args ?? {}) as { command?: unknown; workdir?: unknown; cwd?: unknown }
      const command = String(args.command ?? "")
      if (!command) return
      const base = [args.workdir, args.cwd, sessionDir].find(
        (v): v is string => typeof v === "string" && v.length > 0,
      )
      const verdict = judge(command, base)
      if (verdict.kind === "block") {
        throw new Error(verdict.reason)
      }
    },
  }
}

export default RemoveGuard
