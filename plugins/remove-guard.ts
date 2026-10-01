import type { Plugin } from "@opencode-ai/plugin"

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
// - Recursive deletion anywhere outside a tmp/Temp path → blocked (ask-level
//   protection exists, but an accidental "ask" approval must not be enough).
// - Drive-root targets (X:\* / X:\") in any deletion command → blocked.
// - format / diskpart / clear-disk → always blocked (belt and braces; the
//   permission layer already denies them).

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

const K_DRIVE_ANY = /[Kk]:[\\/]/i

// Absolute filesystem path anywhere in the command (drive-letter or UNC)
const ABS_PATH = /(?:[a-z]:|\\\\)[\\/]([^\s"']|"[^"]*")+/i

// tmp/Temp-ish location: recursion is tolerated there
const TMP_ZONE = /[\\/](tmp|temp)([\\/]|$)|(^|[\s"'(=])(tmp|temp)([\\/]|$)/i

/** True when `p` is a drive-rooted path on drive K. */
function isKPath(p: string): boolean {
  return /^[Kk]:(\\?$|[\\/])/.test(p.trim())
}

export function judge(command: string, workdir?: string): Verdict {
  if (!DELETE_VERB.test(command) && !CATASTROPHIC.test(command)) return { kind: "ok" }

  if (CATASTROPHIC.test(command)) {
    return {
      kind: "block",
      reason: "remove-guard: disk-level utility (format/diskpart/mkfs) is forbidden for agents.",
    }
  }

  const isRec = RECURSIVE_FLAG.test(command)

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
  if (!hasAbsPath && workdir && isKPath(workdir) && !TMP_ZONE.test(command)) {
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
    if (isRec && !TMP_ZONE.test(command)) {
      return {
        kind: "block",
        reason:
          'remove-guard: recursive deletion with an absolute path outside tmp/Temp is blocked. Move the items to tmp/quarantine/ (with a manifest entry) or ask the user explicitly; do not retry disguised variants.',
      }
    }
  }

  return { kind: "ok" }
}

export const RemoveGuard: Plugin = async () => {
  return {
    "tool.execute.before": async (input, output) => {
      if (input.tool !== "bash") return
      const args = (output.args ?? {}) as { command?: unknown; workdir?: unknown; cwd?: unknown }
      const command = String(args.command ?? "")
      if (!command) return
      const base = [args.workdir, args.cwd].find((v): v is string => typeof v === "string" && v.length > 0)
      const verdict = judge(command, base)
      if (verdict.kind === "block") {
        throw new Error(verdict.reason)
      }
    },
  }
}

export default RemoveGuard
