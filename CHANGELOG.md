# Changelog

## 0.12.1 (2026-12-21)

`--scope` sessions may write to their own memory, plan and temp folders, and git writes that take paths are held to the scope path by path.

A running session keeps the lane write guard of the plugin version it started with, so reopen running sessions (hub and workers) after the update to apply this version ([Updating](https://github.com/holiday0726/lanekeeper/blob/main/README.md#updating), [한국어](https://github.com/holiday0726/lanekeeper/blob/main/README.ko.md#업데이트)). One change can block commands that passed before: a session whose `--scope` is a subfolder can no longer run `git checkout -- .` or `git restore .` from the repository root, because `.` now means the whole repository instead of passing as a repository-wide git write. Run them from inside the scope folder or name the paths. The same holds for `git apply`, which is judged by the folder it runs in.

- `--scope` sessions may write outside the scope to Claude memory (`~/.claude/projects/*/memory/`), plan files (`~/.claude/plans/`) and their own temp folders: the `claude --bg` job folder `~/.claude/jobs/<id>/tmp/` and the per-session folder `<CLAUDE_CODE_TMPDIR or system temp>/claude-<uid>/<project>/<sessionId>/`. The rest of `/tmp`, other sessions' temp folders and the rest of `~/.claude` stay blocked, and `--read-only` still blocks all of them.
- `--scope` now holds git writes that take paths. The guard compares the paths after `--` in `git checkout`, the path arguments of `git rm` and `git restore`, and the folder `git apply` runs in. Git writes without paths (`commit`, `push`, branch `checkout`) are still checked per repository. Unknown paths, such as a variable, `:/` pathspec magic or `--pathspec-from-file`, also fall back to the per-repository check.

## 0.12.0 (2026-12-21)

`--task` alone no longer picks a worker group, and the lane write guard runs again on PCs where it had silently stopped.

Update soon if you never saved `lane_message_hub_only` in the plugin settings: before this version Claude Code skipped the lane write guard on those PCs, so lane rules, hub folder protection, `--scope` and `--read-only` were all off. Callers that passed `--task` without `--category` or `--skill` must now name the group, as `lk spawn` refuses the call and lists the groups. The hub templates (`CLAUDE.md`, `COORDINATION.md`, `AGENTS.md`) change; call `/lanekeeper:update` in the hub session to bring them in ([Updating](https://github.com/holiday0726/lanekeeper/blob/main/README.md#updating), [한국어](https://github.com/holiday0726/lanekeeper/blob/main/README.ko.md#업데이트)). Right after the update, `lk doctor` and the dashboard may warn that the lane guard record is missing while only sessions started with the old hook are running; reopening the hub session clears it.

- `--task` no longer selects a group. `lk spawn` and `lk skills explain` refuse `--task` without `--category` or `--skill` and list the available groups. Callers that relied on automatic selection must pass `--category`.
- Remove the local embedding classifier and the compound request split (`kind=compound`, `execution_mode` `orchestrated`). The hub splits requests with several tasks and chooses each group. `lk doctor` no longer checks the embedding server, and an `embedding` entry left in `skill-profiles.json` is ignored.
- Combine `--skill` with `--category` to add required skills to the group's defaults. The group's engine, model and effort still apply unless `--model` or `--effort` is given. `--skill` without `--category` still selects only the named skills and now also accepts `--task`.
- `lk skills route --cwd` is still accepted but no longer affects the selection. `tests/check_skill_catalog.py` now passes the expected group with `--category` for all 100 requests.
- Fix the lane write guard not running at all for anyone who had not set `lane_message_hub_only`. `hooks/hooks.json` passed `${user_config.lane_message_hub_only}` as an argument, and Claude Code (seen in 2.1.353) skips a hook that substitutes an unset optional option instead of using its `default`, reporting only a non-blocking error. Lane rules, hub folder protection, `--scope` and `--read-only` were all off. The hook now reads the option only from `CLAUDE_PLUGIN_OPTION_LANE_MESSAGE_HUB_ONLY`, and a test fails when `hooks.json` substitutes an option that is not `required`.
- The lane write guard records each check in `.lanekeeper/lane_guard.json` in the hub folder (`at`, `session`, `tool`). `lk doctor` (on stderr) and the dashboard (a banner above the session list) warn when a Claude task session is in a turn and the record is missing or older than 30 minutes. Set `LANEKEEPER_GUARD_STALE_MINUTES` to change the limit.
- `templates/hub/CLAUDE.md`: the `.lanekeeper/` row lists `lane_guard.json` and the lane write guard as a writer.

## 0.11.2 (2026-12-16)

- Put common worker instructions first in a fixed order. In direct Codex sessions, shorten repeated instructions only after verifying the previous turn in the same thread and checking that settings and skills still match.
- Show a summary, failure excerpts and raw log paths with `lk verify`. Use `--verbose` for full output after each command finishes.
- Add `tests/check_skill_catalog.py` to check skill selection and prompt contents for 100 requests across 16 catalog groups without starting workers.
- Import skill files from a trusted public GitHub repository or a local folder with `lk skills init --catalog`. Use `lk skills sync --catalog` with existing settings and `lk skills sync` for later updates. Locally installed skills take precedence.
- Select `execution_mode` automatically from the `--task` summary. Preview compound requests with `lk skills explain` and assign each task separately.
- Include selected `hub-*` bundles in worker prompts with their paths and SHA256 hashes, up to 4096 bytes per bundle and 8192 bytes total. `lk skills explain` shows only metadata in `inline_bundles`.
- Set `optional_triggers` in group settings to select optional skills. `lk skills sync` removes stale catalog keywords and dependencies while preserving user settings.
- Block resume before calling the model if an assigned skill file is missing. Count cumulative Codex usage only once across resumes.
- Account for particles, negation and task type when selecting skills for Korean requests.

## 0.11.1 (2026-12-16)

- Split compound Korean development requests into separate tasks and mark analysis and planning tasks as read-only.
- Track which verified results each follow-up document needs. Skip hub delivery when users prohibit sharing or say they will deliver the documents themselves.

## 0.11.0 (2026-12-15)

- Start a management session with `lk hub` or `lk hub --engine codex`. Preview worker skills with `lk skills route` and select them with `--category`, `--skill` or `--task`.
- Set the model, effort and instructions for each group in `~/.lanekeeper/groups/`. Korean prose supports Codex and Antigravity. Groups containing scene-video always use Codex.
- Route required and conditional skills separately. Preview the selection with `lk skills explain` and refresh the catalog with `lk skills sync`.
- Bind checks to session IDs and enforce the Codex concurrency limit on resume. Add `lk doctor`, `lk list`, `lk wait`, `lk recover`, `lk usage` and dashboard tracking for direct workers.
- `lk spawn --engine codex` now starts Codex CLI directly. Use `lk status`, `lk send` and `lk close` to manage the thread. Existing Paseo callers must switch to `--engine paseo-codex`.
- Direct Codex workers support `--read-only` and reject Claude's `--scope`. See the [usage guide](README.md#start-with-codex) or [한국어 사용법](README.ko.md#codex로-시작하기).

## 0.10.1 (2026-12-15)

The hub template calls the `chan-humanizer:chan-humanizer` skill from the [chan-humanizer](https://github.com/holiday0726/chan-humanizer) plugin in place of `addy-skills:humanizer`. Install it with `claude plugin install chan-humanizer --marketplace holiday0726/chan-humanizer`, then call `/lanekeeper:update` in the hub session to pull in the new template lines ([Updating](https://github.com/holiday0726/lanekeeper/blob/main/README.md#updating), [한국어](https://github.com/holiday0726/lanekeeper/blob/main/README.ko.md#업데이트)). If you already changed those two lines in the hub folder by hand, the update shows `CLAUDE.md` for you to merge by hand.

### Changed

- `templates/hub/CLAUDE.md`: the `decisions.json` and `STATUS.md` rules use `chan-humanizer:chan-humanizer` when that plugin is installed. Before, they used `addy-skills:humanizer` when Addy-skills was installed.
- README: a new "chan-humanizer (optional)" section with the install command, and "Addy-skills (optional)" no longer lists `humanizer`.

## 0.10.0 (2026-12-15)

Assignments get a fixed five-field form, a task session can be held to the paths it was started with, and `lk verify` runs a task's check commands where the session worked.

The hub templates (`CLAUDE.md`, `COORDINATION.md`) and both settings examples change. Call `/lanekeeper:update` in the hub session to bring them in ([Updating](https://github.com/holiday0726/lanekeeper/blob/main/README.md#updating), [한국어](https://github.com/holiday0726/lanekeeper/blob/main/README.ko.md#업데이트)). The new permission line `Bash(lk verify *)` is nested under `permissions.allow`, so the update only shows it; add it by hand to `.claude/settings.json` and `supervisor.settings.json`. The dashboard does not change.

### Added

- `lk spawn --scope <path>` (repeatable) and `--read-only` save a write limit in that session's entry of the T record, in the hub copy and the repository copy. A relative `--scope` is taken from `--cwd`; the two together are refused, and so is either one with `--resident`. The lane write guard hook finds the entry by the hook input's `session_id` (the entry's `id` is the 8-character short id `claude --bg` prints, which is the start of the `sessionId`) in the hub copy only, which workers cannot write. With `--scope`, a write that passed the lane rules must also be inside one of the paths; a target under `<repo>/.claude/worktrees/<name>/` is also compared as the same path under `<repo>`, and a git write passes when the repository it runs in holds a scope path, so the session can still commit and push (`git clone` and `git init` are checked against the folder they create). With `--read-only` every write the hook sees is blocked, `/tmp` included. Temporary folders and `~/.claude` are not exempt from `--scope` either; add them when a session needs them. Git writes that take paths (`git checkout -- <path>`, `git rm`, `git restore`, `git apply`) count as repository-wide and are not held to the scope, and a repository-level scope also allows the same path in other worktrees of that repository. Entries without these keys, sessions without an entry, Paseo entries, entries with an empty id and record files that do not read as UTF-8 are checked as before. Codex and Antigravity sessions run without lanekeeper hooks, and a Claude session whose id `lk spawn` could not read from `claude --bg` cannot be found by the hook, so in both cases `lk spawn` warns and only records the limit.
- `lk verify <T>` runs the T record's `--verify` commands through the shell in the folder the session worked in, found from its transcript as `lk close` finds it (a Paseo session uses its start folder; a session already removed from `claude agents` is found by its short id in the transcript file names). Each command adds `{"task", "cmd", "exit", "head", "at"}` to `lanekeeper/verify.jsonl` under that folder's git dir. `--session` picks one when the record has several; the default is the last one that is not `--read-only`. Commands run in the platform shell (`cmd.exe` on Windows). It exits 1 when a command fails.
- `closed.jsonl` lines get `verified` and `verify_note`. `verified` is true when, for every check command, the last `lk verify` for that T exited 0 on the commit being closed. Otherwise `lk close` prints a warning and still closes.
- `README.md` and `README.ko.md`: a Write scope section, the new options and command, and a limit of three hooks for lanekeeper (two now, SessionStart and PreToolUse).

### Changed

- `templates/hub/COORDINATION.md` section 5: the assignment opens with two fixed sentences ("SCOPE 를 벗어나지 마라." and "막혔으면 막혔다고 말하고, 끝났다고 보고하지 마라.") and has five fixed fields, `TASK` (with `사용자 원문` and `허브 해석` as two lines inside it), `DELIVERABLE`, `SCOPE`, `VERIFY` and `STOP WHEN`. No field is left empty. The report gets a `[질문]` line for questions only a person can answer; the hub does not answer it and puts it in `decisions.json` as `open`, and the lane stops that branch until the answer comes.
- `templates/hub/CLAUDE.md`: names the fixed form, maps `--verify` to the `VERIFY` field and `--scope` and `--read-only` to `SCOPE`, has the hub run `lk verify <T>` on a report before `lk close`, notes `verified` in `closed.jsonl`, and routes `[질문]` to `decisions.json`.
- `examples/hub.settings.json`, `examples/supervisor.settings.json`: allow `Bash(lk verify *)`.
- `lk` retries writing a T record for up to two seconds when Windows refuses to replace it because another process (the hook) has it open.

### Fixed

- The lane write guard no longer takes the value of a `git clone` or `git init` option (`-b main`, `--depth 1`) as the repository URL or folder, so `git clone -b main <url>` targets the current folder as it should.

## 0.9.1 (2026-11-30)

`lk spawn` no longer counts finished Paseo sessions (`idle` or `closed`) toward the task cap or duplicate check, matching how `claude agents --json` leaves out `done`.

`templates/hub/CLAUDE.md` updates its task cap note to match; call `/lanekeeper:update` in the hub session to pull that wording in, or just update the plugin ([Updating](https://github.com/holiday0726/lanekeeper/blob/main/README.md#updating), [한국어](https://github.com/holiday0726/lanekeeper/blob/main/README.ko.md#업데이트)).

### Changed

- `lk spawn` leaves finished Paseo sessions out of the cap (`LANEKEEPER_MAX_TASKS`) and the duplicate check, as `claude agents --json` leaves out `done`. A Paseo session that is not archived is finished when its `status` is `idle` (its turn ended) or `closed` (not loaded in the daemon), the two Paseo 0.15.1 itself treats as finished. `running`, `initializing`, `error` and a missing or unknown status still count. A Paseo session that has finished the one-line wait prompt from `lk spawn` is therefore not counted until the hub sends its first assignment. `lk close` still finds finished sessions, and still asks for an id when a name is listed twice.
- `templates/hub/CLAUDE.md`: updates the task session cap description to state that `lk spawn` counts `claude agents --json` and `paseo ls --global --json` together excluding finished sessions.

## 0.9.0 (2026-11-26)

`lk spawn` and `lk close` can start and close Codex and Antigravity task sessions through the Paseo CLI, next to Claude sessions. `lk close` cannot see a worktree that a Paseo session makes by itself, so when the work goes into a worktree, the hub makes it first and passes it as `--cwd`.

The hub templates and settings examples do not change in this version, so updating the plugin is enough. The dashboard server changes, so stop a dashboard still running from 0.8.0; the hub session's start message says so when it finds one ([Updating](https://github.com/holiday0726/lanekeeper/blob/main/README.md#updating), [한국어](https://github.com/holiday0726/lanekeeper/blob/main/README.ko.md#업데이트)).

### Added

- `lk spawn --engine codex|antigravity [--model <id>]` starts a Codex or Antigravity task session through the Paseo CLI (checked with Paseo 0.15.1): `paseo run --no-wait --json --title <name> --provider <engine> [--model <id>] --mode full-access --cwd <repo>`, plus `--workspace <id>` when the folder already has a local Paseo workspace, because a bare `paseo run` makes a new workspace every time. The only prompt is one line telling the session to wait; the hub sends the assignment with `paseo send`, and messages and conversation history stay with Paseo. The naming rule, the cap, the duplicate check and the T record are the same as for Claude, and the record keeps `engine` and `model`. Codex gets `--effort` as `--thinking`; Antigravity has no thinking levels and refuses `--effort`. Options after `--` that move or rename the session (`--title`, `--cwd`, `--workspace`, `--new-workspace`, `--worktree`) are refused, and if Paseo still reports another folder, the record keeps that folder and no start snapshot. `--resident` stays Claude only. The default engine is still `claude`, and its `claude --bg` arguments do not change unless `--model` is given, which is passed on as `--model`.
- The cap (`LANEKEEPER_MAX_TASKS`) and the duplicate check count `claude agents --json` and `paseo ls --global --json` (archived sessions left out) together: Claude rows as before, plus Paseo names not already listed by Claude. Without `paseo` installed nothing changes for Claude. If `paseo ls` fails, a Claude spawn goes ahead and says Paseo sessions were not counted, and a Paseo spawn exits 1.
- `lk close` closes a session found in `paseo ls --global` by name, id or short id. It runs the git check on the start folder (`Cwd` in `paseo inspect`) minus the `lk spawn` snapshot, then `paseo stop`, the check again, the `closed.jsonl` line, `paseo archive --force`, and `paseo inspect` must then show it archived. `paseo stop` returns 0 even when the cancel fails, so `lk close` waits up to 30 seconds for the session to stop running and exits 1 without a record if it still runs. Agent archive in Paseo keeps the folder; the line is still written first, as before `claude rm`. The line has `via: "paseo"`, `engine`, `provider` and the Paseo id as `sessionId`; `tokens`, `messages_in`, `from_caller` and `redirects` are `null`, and `paseo_last_usage` keeps `LastUsage` from `paseo inspect` as Paseo reports it. A name listed by both Claude and Paseo is refused until closed by id.

### Changed

- `lk` runs `paseo` without `PASEO_AGENT_ID` and `PASEO_WORKSPACE_ID`. A hub running inside Paseo passes them on to its shells, and with them `paseo run` puts the new session in the hub's folder instead of `--cwd` and labels it a child of the hub, so archiving the hub would archive it too.

### Fixed

- Claude token counts (`claude_tokens()`, used by the dashboard and by `lk close`) now include workflow transcripts, and a copy of a session no longer counts the original's messages again. The main transcript, subagents and workflows are merged by assistant message id; copies with the same `sessionId` count each id once, and an id that a resumed session inherited under another `sessionId` counts only for the session that started first. `total` is still input + output + cache writes with cache reads apart, and a `workflows` field gives the number of workflow transcript files. The dashboard runs the full count in the background, so `tokens` is `null` until the first count finishes and then shows the last finished one; `lk close` waits for the count.

## 0.8.0 (2026-11-16)

Lanes move out of `agents.json` into their own file, and starting and closing sessions goes through a command instead of a rule in the hub template.

To bring an existing hub folder up to it, call `/lanekeeper:update` in the hub session. It makes `lanes.json` from the `lanes` in `agents.json`; after that `agents.json` keeps only `resident`, and lanes are read from `lanes.json` alone. `.claude/settings.json` and `supervisor.settings.json` change in nested permission lines and in `env`, so the update shows them for you to merge by hand: in `permissions`, `claude --bg` and `claude rm` move from `allow` to `deny` and `Bash(lk spawn *)` and `Bash(lk close *)` are allowed; in `env`, put the hub folder into `LANEKEEPER_HUB_DIR` in both files. `python3 scripts/lane_deny.py <hub folder>` prints `Edit(...)` lines for the hub's `deny` from `lanes.json`.

### Added

- `bin/lk` (on the Bash tool's `PATH` while the plugin is enabled) and `scripts/lk.py`. `lk spawn --name task-T<YYYYMMDD>-<NN>-<topic> --cwd <repo> [--effort high] [--verify "<cmd>"]... [-- <claude args>]` refuses other names, refuses when `LANEKEEPER_MAX_TASKS` (default 8) sessions named `task-` are already running in `claude agents --json` (residents are not named `task-` and do not count), runs `claude --bg` and passes its output through. `--verify` and the git state of the start folder (HEAD and `git status --porcelain` lines) go to `<hub>/.lanekeeper/tasks/<T>.json` and to the repository's `git rev-parse --git-common-dir`, where the coming `lk verify` will find them. Nothing is registered in `agents.json`.
- `lk spawn --resident <name> [--cwd <folder>]` starts a resident. The name must be under `resident` in `agents.json`, in the same case, and must not be a `task-` name or the hub, so the option is not a way around the naming rule and the cap. It skips both, writes no T record, and opens in the entry's `cwd` when `--cwd` is not given (a different `--cwd` is allowed and noted). It refuses while a session with that name is listed in `claude agents --json`; a session stopped with `claude stop` is listed only with `--all`, so a hub can stop an old resident and start it again.
- `lk close <name or id>` looks for where the session worked in its transcript (`worktree-state`, `relocated` and `EnterWorktree` results), because the `cwd` in `claude agents --json` cannot be trusted: a live session showed the start folder and later the worktree, and a stopped one shows the start folder. Every worktree it moved into must have no uncommitted changes (untracked files that are not ignored count; other sessions' `.claude/worktrees` do not) and its HEAD on a remote tracking branch or in `main` or `master`. A worktree whose folder is gone is checked through its branch if the branch is still there. The start folder is checked only when the session never moved into a worktree or came back to that repository, and then what `lk spawn` saw there at the start is left out (another repository the shell ended in is not checked), so user files in a repository root (`.orca/`, `settings.local.json.bak-*`) do not block a session. Without a transcript, or when git is missing, fails or times out, it refuses. Then `claude stop`, the same check again, one line in `<hub>/.lanekeeper/closed.jsonl` and `claude rm`, which is never given `--discard-unpushed`. The line holds the T number, the folder the session last worked in with its branch, HEAD and verify records from `<git dir>/lanekeeper/verify.jsonl`, every folder checked under `places`, tokens from the dashboard's `claude_tokens()` with cache reads apart, start and close time, and the messages the closing session sent to it minus the first assignment. It is written before `claude rm` removes the worktree, and once per session. If `claude rm` returns 0 and the session is still in `claude agents --json --all`, `lk close` says so and exits 1.
- `templates/hub/lanes.json`. A hub session's start message says when lanes are missing, still read from `agents.json`, or unreadable.
- Lane paths may use `*` and `?` within one folder name, for example `"~/projects/worktrees/web-*"`; `[` is a plain character. A session opened under a matching folder belongs to that lane, and deleting a folder that holds a match is blocked like for any lane path. When paths overlap the deepest wins, and at the same depth a path without wildcards wins. `lane_deny.py` passes the pattern on to `Edit(...)`, which reads it the same way.

### Changed

- Lanes are read from `<hub>/lanes.json`. Without it, from `agents.json` as before. If `lanes.json` does not parse or has the wrong shape, the lane write guard blocks every write outside the hub folder, in every session on the PC since the hook runs everywhere, and the hub can still fix the file. Without `lanes.json`, a broken `agents.json` does the same only when `"lanes":` shows in it; one with no lanes keeps only the hub folder protected, as before. Before, a broken `agents.json` silently left only the hub folder protected.
- Lane write guard, Bash: also `rm`, `rmdir`, `unlink`, `touch`, `mkdir`, `truncate`, `ln`, `chmod`, `dd of=`, `patch` (`-d`, the file, or the folder it runs in), `find -delete`, the source of `mv`, and git commands that write, at `-C`, `--work-tree` or the folder after `cd` (reads such as `status`, `log`, `diff`, `fetch`, `branch -a`, `credential`, `diff-tree` pass). `rm`, `mv` and `find -delete` on a folder that holds another lane are blocked too. `pushd` is followed, a `cd` inside parentheses ends there, joined operators such as `);` now split commands, commands after `if`, `then`, `do`, `{` and `!` are checked, and the `2` of `2>/dev/null` is no longer read as an argument (before, `cp a <lane>/b 2>/dev/null` got through). A target with a variable or command substitution (`$X`, `${X}`, `$(...)`, backticks) is judged only by the folder written before it and passes when there is none, and relative targets after `cd $X` or `cd -` pass. Variables are not expanded from the hook's environment, which does not see `S=...` set earlier in the same command. `bash -c` and scripts still get through.
- Dashboard: a session whose name starts with `task-` is a task session and its T number comes from the name; residents still come from `agents.json`; the lane is `HUB` inside the hub folder, else the `agents.json` entry, else the `lanes.json` lane its folder is in. `task` entries written up to 0.7.1 are still read. A session started with `lk spawn` sits under its starter like one started with `claude --bg`. The hub's place goes to a resident in the hub folder first, then the session the server names as hub, then another session in the hub folder, and a task session started there last.
- `examples/hub.settings.json` and `examples/supervisor.settings.json`: `claude --bg` and `claude rm` move from `allow` to `deny` (with the `--background` and flag-later forms), `lk spawn` and `lk close` are allowed, and `env` sets `LANEKEEPER_MAX_TASKS` and `LANEKEEPER_HUB_DIR`. With `LANEKEEPER_HUB_DIR` set, `lk` finds the hub when a hub session runs it after `cd <repo>`; before, it refused there.
- Hub templates: start and close with `lk`, name task sessions `task-T<YYYYMMDD>-<NN>-<topic>`, and stop registering them in `agents.json`; to refresh a resident, `claude stop` the old one and start it with `lk spawn --resident`. The `agents.json` template keeps `resident` only.

### Fixed

- `lk close` refusal text now distinguishes the session's changes from unrelated user files, and the hub template stops the session and tells the user when files belonging to others in the start folder block closing. The resident restart message no longer requires `claude rm`, and both READMEs clarify that user files in the start folder can block closing.
- The hub lane is matched in any case. `lane_message_hub_only` found no hub in an `agents.json` that says `"lane": "hub"` and blocked every message to it; now `hub`, `Hub` and `HUB` all mark the hub, message recipients are matched in any case, and a `lanes.json` key `hub` is the hub lane. The dashboard reads such an entry as `HUB` even when the hub session is not running.
- Lane write guard on Windows: a bare drive such as `/c` was read as a path relative to the shell folder.

## 0.7.1 (2026-11-14)

Hub template rules that keep context from getting lost on hand-off, and README wording. 0.7.0 was not published on its own, so coming from 0.6.0 read the 0.7.0 section below as well. To bring an existing hub folder up to the new templates, call `/lanekeeper:update` in the hub session.

### Changed

- Hub templates, rules that keep context from getting lost on hand-off. `COORDINATION.md` section 5: the `[배정]` assignment gets two new fields, `사용자 원문` (the user's words, quoted as said) and `허브 해석` (what the hub added: option names, summaries, advice), and a lane asks the hub back when the two disagree; lanes ask each other directly with `SendMessage`, and only decisions, changes to another lane's paths and shared resources go through the hub (all of it when `lane_message_hub_only` is on); work with many rounds with the user goes on in the lane session itself (`claude attach <name>`). `CLAUDE.md` "세션 다루기": the hub keeps its own words out of the user's quote and checks with the user first when it only half understands; it puts where the original report is under each summary it gives the user; before closing a session it checks that no other session relies on that session's temporary files or branch; the supervisor's assignment follows the format in `COORDINATION.md`. `CLAUDE.md` "decisions.json 갱신": a question waiting for the user's answer goes into `decisions.json` as `open` when asked, with the hub's advice in `detail`, so a new hub session knows what "as you advised" refers to.
- README "From assignment to report": the user talks to the hub by default, and for work with many rounds goes into the lane session itself (`claude attach <name>`), as `COORDINATION.md` section 5 says. Before, it said the user talks only to the hub.
- Hub template `CLAUDE.md`: `claude rm` removes the session's worktree folder and its work branch, so the hub does not close a session whose work is not merged or pushed yet. Before, it said only the folder.

## 0.7.0 (2026-11-14)

A new skill `/lanekeeper:update` gets a new version and brings an existing hub folder up to the new templates, so you no longer compare files with `templates/hub/` by hand. The dashboard now shows which session started which, and the 3D office can be resized by dragging the line under it.

The skill itself comes with this version. The first time, run `claude plugin marketplace update lanekeeper` and `claude plugin update lanekeeper@lanekeeper`, type `/reload-plugins`, and then call `/lanekeeper:update` in the hub session ([Updating](https://github.com/holiday0726/lanekeeper/blob/main/README.md#updating), [한국어](https://github.com/holiday0726/lanekeeper/blob/main/README.ko.md#업데이트)).

### Added

- `skills/update` and `scripts/update_hub.py <hub folder>`. The skill updates the plugin, shows the old and new version with the CHANGELOG in between, and previews what would change in the hub folder. Nothing is written until you say yes; then `--apply` backs up to `<hub folder>/.lanekeeper/backup-<time>/` first.
- Rule documents (`CLAUDE.md`, `COORDINATION.md`) get a three way merge with `git merge-file`: your lines stay and only template changes go in. Settings JSON (`.claude/settings.json`, `supervisor.settings.json`) gets only top level keys that are new since the template copy, so a key you deleted is not added back. Without a template copy nothing is added. Where both sides changed the same place, or for nested settings such as new permission lines, the file is left alone and shown for you to merge by hand. `--accept <file>` marks it as reviewed.
- `STATUS.md`, `agents.json`, `decisions.json` and `dev-occupancy.json` are your data. They are created when missing and otherwise never changed. A data JSON file that lacks a top level key of the new template gets a note (for example `lanes` in `agents.json` from 0.6.0).
- User settings get the same "add missing keys only" merge as in `/lanekeeper:setup`.
- `--restore <backup folder>` puts the hub folder back as it was before `--apply`, including hand merges done after it, files it created and the template copies.

### Changed

- README "Manual install" and "Updating": a local marketplace also runs from a copy under `~/.claude/plugins/cache/`, so after `git pull` run the two update commands as well. Before, it said `git pull` and `/reload-plugins` were enough.
- Dashboard, Agents tab: a session started by another session with `claude --bg` sits under it in the flow chart, indented away from the hub and joined to it instead of to the hub, so the hub, a supervisor and the sessions the supervisor started show as three levels (and deeper). A branch goes to the busy side when anyone in it is busy. List cards say `상위 <name>` (parent), and a card whose starter has closed says `띄운 세션 <name> 닫힘` (started by, closed) when that starter was itself started with `claude --bg`, so a hub session that was opened again is not reported. The link comes from the starter's own transcript: a Bash call whose command runs `claude --bg` and the job id in that call's output (`backgrounded · <id>`, `claude attach <id>` or `started a copy as <id>`). Starters are matched by session id only, never by name, so nothing is guessed. Sessions without such a record stay right under the hub, as before. The first read of all transcripts runs in the background, so the hierarchy shows from the next refresh.
- Dashboard, 3D office: drag the line under the office (mouse or touch), or focus it and press the up and down arrows, to change the office height. Below 120px it folds away and stops drawing, and the line stays to pull it back. The height is kept in the browser and the room is framed again at each size. It grows up to 85% of the window or the height where the room fills the width, whichever is smaller.
- `/lanekeeper:setup` also keeps a copy of each file it copies in `<hub folder>/.lanekeeper/base/`. The update compares against these copies. A hub folder made with 0.6.0 or earlier has none, so its first update shows the full difference between your files and the new templates.

## 0.6.0

Lanes are now enforced, the writing skills moved out, tests run in CI, and the 3D office is optional.

If you used `humanizer`, `git-message` or the git message check, install [Addy-skills](https://github.com/holiday0726/Addy-skills) 1.1.0 or later and turn on `git_message_check` there again (`claude plugin configure addy-skills@addy-skills`). To enforce lanes in an existing hub folder, add `"lanes"` to its `agents.json` (see `templates/hub/agents.json`). Without it only the hub folder is protected, as before.

### Added

- Lane write guard `hooks/lane_guard.py`, replacing `hub_only_write.py`. The hub's `agents.json` gets `"lanes": {"<lane>": ["<path>", ...]}`. The hub folder always belongs to the hub. A session's lane comes from the folder it was opened in, and a worktree under `<repo>/.claude/worktrees/` counts as that repository. Edit, Write, MultiEdit and NotebookEdit outside the session's own lane are blocked with a message to ask the hub. The deepest path wins when lanes overlap, and a session in no lane may not write to any owned path.
- The same hook checks Bash on a best effort basis only: redirects (`>`, `>>`), `tee`, `sed -i`, `cp`, `mv`, `install` and a plain `cd`. Variables, scripts, `git` and PowerShell get through. It catches mistakes and is not a security boundary.
- Setting `lane_message_hub_only` (default off): workers may `SendMessage` only to the hub (a name whose `lane` is `HUB` in `agents.json`) and to `main`. Replies to a `uds:` address still go through.
- `scripts/lane_deny.py <hub folder>` prints `permissions.deny` lines (`Edit(//<path>/**)`) for the hub session from the lanes.
- Optional dashboard token: set `LANEKEEPER_TOKEN` and the server answers only a browser that opened `/?token=<value>` once (HttpOnly cookie). It keeps other accounts on the same PC out. The session start message shows that address.
- GitHub Actions runs the tests on Linux and Windows and `claude plugin validate --strict` on every push.

### Changed

- The 3D office is off by default. The Agents tab opens with the flow chart or card list, and the `3D 오피스` (3D office) button turns the office on and only then loads three.js and `js/office.js`. The choice is kept in the browser.
- `dashboard/index.html` is split into `app.css` and ten files under `dashboard/js/` by feature.
- All tests are pytest tests now (`python3 -m pytest -q`).
- `/api/transcript` answers 400 instead of 500 when `from` is not an integer.
- README: shorter "Moving from the old name" and "Manual install" sections, and "Addy-skills (optional)" and "Settings" as their own sections.
- The architecture diagram shows two hooks.

### Removed

- `skills/humanizer`, `skills/git-message`, the git message check hook and the setting `git_message_check`. They are in Addy-skills 1.1.0.

## 0.5.1

Updates to the hub rule templates and the humanizer skill. An update does not touch your hub folder, so copy the lines you want from `templates/hub/CLAUDE.md` and `templates/hub/COORDINATION.md` into it by hand.

### Changed

- `templates/hub/CLAUDE.md`: up to 8 task sessions may run at once (was 4). A new line says the user sets this cap and that changing it means changing the subsession sentence in `supervisor.settings.json` too. The example `examples/supervisor.settings.json` now says subsessions count toward the cap of 8.
- `skills/humanizer/SKILL.md`: a new rule at the top. Never use middle dots, dashes, arrows or a hyphen that joins two words. Keep a hyphen only where an ID, path, URL, command, code, branch name or date already has one. Two grep lines check the result. The rule comes before a writing sample and before the exceptions in §8 and §10.

### Added

- `templates/hub/CLAUDE.md`, optional merge delegation. When the user allows it, the hub has the lane session merge an MR that was verified in dev. Release and production still need the user's confirmation. A repository whose own rules say the user merges stays an exception, and the hub gives the user the MR link instead.
- `templates/hub/CLAUDE.md`: a restarted hub session gets a new address, so lane reports can fail to arrive. After a restart the hub sends each running lane session one message saying the hub is back and reports go to the same name.
- `templates/hub/COORDINATION.md`: when a worker's message to the hub fails, it saves the report to a file in its workspace and sends it again with the next hub message.
- README step 6 under [Set up the hub folder](https://github.com/holiday0726/lanekeeper/blob/main/README.md#set-up-the-hub-folder) ([한국어](https://github.com/holiday0726/lanekeeper/blob/main/README.ko.md#허브-폴더-만들기)): set the session cap and decide on merge delegation.

## 0.5.0

A new dashboard design. Nothing to change in your settings or your hub folder. After updating, stop the dashboard that is already running so the new one can start ([Updating](https://github.com/holiday0726/lanekeeper/blob/main/README.md#updating), [한국어](https://github.com/holiday0726/lanekeeper/blob/main/README.ko.md#업데이트)).

### Changed

- The Agents tab opens with an isometric 3D office. Each session has a desk and the hub has its own seat. A working session sits at a lit screen, a waiting one shows an orange `!`, and a resting one walks to the lounge. A new `[배정]` (assignment) from the hub flies a sheet to that desk and a `[보고]` (report) flies one back. Drag to turn the room, click a person to open the session. Without WebGL the office is hidden and the page starts at the flow chart.
- Below the office, a flow chart puts the hub in the middle and links each session to it, with message counts from the last 24 hours. The card list is still there as the second view.
- The Flow tab graph is tilted 3D by default, with arcs for the edges. Drag or use the arrow keys to turn it, or switch back to the flat view.
- At 1000px or wider the tabs move to a sidebar, and the usage meters become rings at its foot.
- New colours: near-black surfaces in steps with one orange accent (#E2560B). The state "입력 필요" (needs input) is now "대기 중" (waiting) and is orange in both themes. Card outlines are gone.
- `#/demo` adds buttons that change a session's scene in your browser only, to try the scenes. Nothing is sent to the sessions.
- Internal names are cleaned out of the examples and test data. The git message examples, the dashboard tests and the notes in `dashboard/README.md` now use neutral sample names and no readings from one machine.

### Added

- three.js r128 (`dashboard/vendor/three.min.js`, `OrbitControls.js`, MIT, `dashboard/vendor/three-LICENSE`), bundled so the page still needs no CDN.
- README section [Updating](https://github.com/holiday0726/lanekeeper/blob/main/README.md#updating) ([한국어](https://github.com/holiday0726/lanekeeper/blob/main/README.ko.md#업데이트)): the two update commands, turning on auto-update in the Marketplaces screen of `/plugin`, stopping the old dashboard, and what an update leaves alone (hub folder, settings, logs).
- The dashboard server sends its plugin version in an `X-Lanekeeper-Version` header. When a hub session opens and the running server is from another version, the session start message says to stop it and open the session again. It checks only the local server and never goes online.
- New screenshots and a short demo GIF in both READMEs, taken with sample data.

## 0.4.1

### Changed

- The session start message no longer assumes SSH. When opening the Orca tab fails, it no longer points to Orca's SSH settings and instead says to allow the orca CLI in Orca or turn off the `orca` setting. Without the `orca` command there is still no Orca text at all.
- The session start message now always ends with a pointer to the README section "다른 PC 에서 보기" (Viewing from another PC). It does not guess whether the session is remote.

### Added

- README section [Viewing from another PC](https://github.com/holiday0726/lanekeeper/blob/main/README.md#viewing-from-another-pc) ([한국어](https://github.com/holiday0726/lanekeeper/blob/main/README.ko.md#다른-pc-에서-보기)): same PC, clients that forward ports (VS Code/Cursor Remote, Orca), and clients without port forwarding such as Paseo (`ssh -N -L <port>:127.0.0.1:<port> <user>@<host>`). The dashboard still listens only on `127.0.0.1`.
- `/lanekeeper:setup` gives the same guidance at the end instead of assuming an SSH client.

## 0.4.0

This release renames the plugin. Existing users need to reinstall.

### Changed

- Renamed the plugin and the marketplace from `agent-hub` to `lanekeeper`, and the repository from `claude-hub-plugin` to `lanekeeper`. Commands are now `/lanekeeper:setup`, `/lanekeeper:humanizer`, `/lanekeeper:git-message` and `claude plugin install lanekeeper@lanekeeper`.
- The git message check hook (`git-message-style.py`) is now off by default. Turn it on with the new setting `git_message_check=true`.
- Installing the Addy-skills plugin is now optional. `/lanekeeper:setup` asks first and does not install it by default, and the hub template uses those skills only when the plugin is installed.

### Added

- English `README.md`. The Korean text moved to `README.ko.md`. The hub rule templates and the skill documents stay in Korean.
- Setting `git_message_check` (boolean, default `false`).
- Dashboard demo GIF at the top of both READMEs.

### Moving from agent-hub

Settings do not carry over, because they are stored per plugin name and removed together with the old plugin. Write them down, uninstall `agent-hub@agent-hub`, remove the `agent-hub` marketplace, install `lanekeeper`, and enter the settings again. If you used the git message check, set `git_message_check` to `true`. Step by step: [Moving from the old name](https://github.com/holiday0726/lanekeeper/blob/main/README.md#moving-from-the-old-name) ([한국어](https://github.com/holiday0726/lanekeeper/blob/main/README.ko.md#옛-이름에서-옮기기)).
