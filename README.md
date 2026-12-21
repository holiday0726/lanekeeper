# lanekeeper

English | [한국어](README.ko.md)

LaneKeeper lets one hub delegate work to Claude Code and Codex. Ask the hub to edit a DOCX proposal and check its tables, for example, and it can start a Codex session with the `document` group. Only that session receives the paths to `chan-humanizer` and `officecli`.

[Update to 0.12.1](#updating) | [Start with Codex](#start-with-codex) | [Choose skills](#choose-skills-for-a-session) | [Install the Claude Code plugin](#quick-start) | [Dashboard](#dashboard)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/en/architecture-dark.png">
  <img alt="The hub uses lk spawn to read group defaults, start Claude or Codex and record the task." src="docs/images/en/architecture-light.png" width="800">
</picture>

## Start with Codex

You need Git, Python 3.8 or later and Codex CLI. Sign in to Codex before you start. Run these commands in Bash. `lk` starts Codex directly, so you can skip Claude Code and Paseo.

```sh
git clone https://github.com/holiday0726/lanekeeper.git
cd lanekeeper
export PATH="$PWD/bin:$PATH"
export LANEKEEPER_HUB_DIR="$HOME/lanekeeper-hub"
mkdir -p "$LANEKEEPER_HUB_DIR"
```

Try a review of the README in the repository you just cloned. This example needs no extra skills and gives Codex read access only.

```sh
name=task-T20261215-01-readme
lk spawn --name "$name" --cwd "$PWD" --engine codex --read-only \
  --message "Which installation steps might a new reader miss?"
lk status "$name"
```

When `lk status` shows `idle`, read the latest answer in `reply`. Ask another question in the same thread.

```sh
lk send "$name" "Rewrite the first of those steps in one sentence."
lk status "$name"
```

### When to resume or split a session

Use `lk send` to keep investigating the same error or revise a previous answer. Split tasks when you need to verify or resume them independently. When a review session has read access only, start a new session with write access to make edits.

For direct Codex sessions, find the name or ID with `lk list` and read that session's report with `lk status NAME`. Save any report you need before sending another request, which clears `reply`. When the review is complete and the session is `idle` again, run `lk close "$name"`. Codex keeps the transcript. Use a new name for any further work.

LaneKeeper shortens repeated instructions only when local records confirm that the previous turn finished in the same thread and that the settings and skills still match. Cache hits are not guaranteed. See [session examples and measurements](docs/session-strategy.ko.md) (in Korean).

## Choose skills for a session

LaneKeeper's [default profile](scripts/skill-profiles.json) defines 7 groups. To create user settings without a catalog, run `lk skills init`. You'll need to supply the skill files those groups require.

### Install the optional chan-skills catalog

[chan-skills](https://github.com/holiday0726/chan-skills) brings the total to 16 groups, including the default groups. Install Git and use only an HTTPS URL for a public GitHub repository you trust. Keep credentials out of the URL.

If you already have user settings, register the catalog with this command. It preserves your group JSON files.

```sh
lk skills sync --catalog https://github.com/holiday0726/chan-skills.git
```

On a new machine without user settings, create the settings and install the catalog in one step.

```sh
lk skills init --catalog https://github.com/holiday0726/chan-skills.git
```

In either case, run `lk skills explain --category document --task "문장 교정"` in the hub folder and check the path to `chan-humanizer` under `skills`. Run `lk skills sync` for later updates. LaneKeeper prefers a locally installed skill with the same name. Install any required plugins and tools separately.

### Preview a selection

To delegate in plain language, run `lk hub --engine codex` in the same terminal. For a Claude hub, use `lk hub`. Both hubs receive only management skills. When starting a worker, select a group with `--category`, name skills with `--skill`, or combine both. Use `lk skills explain` to preview the execution mode, model and skill paths before starting a session.

```sh
lk skills explain --category document --engine antigravity
lk skills explain --category document --task "PPTX"
lk skills explain --category web-design --skill chan-humanizer
lk skills route --skill officecli
```

Pass a short summary without sensitive details to `--task` along with `--category` or `--skill`. LaneKeeper uses it to add conditional skills and to select the `execution_mode`. `--task` never chooses a group: without `--category` or `--skill` the request is refused with the list of groups. When a request contains several tasks, the hub splits it and assigns each task separately. The preview starts no workers. Pass the actual Codex assignment with `--message`.

`--skill` with `--category` adds the named skills to the group's defaults. The session keeps the group's engine, model and effort unless you pass `--model` or `--effort`. `--skill` without `--category` selects only the named skills. Routing needs no embedding server. LaneKeeper ignores an `embedding` entry left in `skill-profiles.json`.

| Group | Default engine | What the worker does |
|---|---|---|
| [document](scripts/groups/document.json) | Codex by default, Antigravity optional for Korean prose | Edit prose with `chan-humanizer` and check Office files with `officecli`. |
| [scene-video](scripts/groups/scene-video.json) | Codex only | Render scenes with `scene-video` and use `officecli` for PPTX and PPSX exports. |
| [hyperframes](scripts/groups/hyperframes.json) | Claude | Render HTML video in a separate session from `scene-video`. |
| [web-design](scripts/groups/web-design.json) | Claude | Use Claude Design or an existing Claude Design export. |

Groups that depend on `scene-video` also require Codex, as does `officecli` when selected on its own. With the document skills installed, try this review.

```sh
lk spawn --name task-T20261215-02-doc --cwd "$PWD" --category document \
  --read-only --message "Suggest edits for three awkward sentences in README.md."
```

For Korean prose, you can choose Antigravity. This uses the existing Paseo integration with full access. Use Codex for tasks that require read access only or Office file creation.

```sh
lk spawn --name task-T20261215-04-prose --cwd "$PWD" --category document \
  --engine antigravity --message "README.ko.md의 첫 문단을 다듬어 답변으로 보여 줘."
```

Group settings and catalog updates apply to new assignments. To switch skills, preview the new selection and start a new session. If an assigned skill file disappears from its original path, `lk send` refuses to resume even if the skill was optional. Notify the hub, restore any required files, check the paths with `lk skills explain` and start a new session.

See [group settings and changes to assigned skills](docs/session-skills.md#카탈로그를-바꾼-뒤) (in Korean). Set [write permissions](#write-scope) separately.

## What is in it

| Part | Where | What it does |
|---|---|---|
| Hub rule templates | `templates/hub/` | The hub role and when to use which skill (`CLAUDE.md`), agreements between sessions and the report format (`COORDINATION.md`), a status board (`STATUS.md`) and four empty data files |
| Dashboard | `dashboard/` | A web page that only reads. It shows running sessions, user decisions, status and messages between sessions. It uses only the Python standard library |
| Hooks | `hooks/` | Start the dashboard when a session opens in the hub folder, and stop a session from writing to the hub folder, to another lane's paths, or outside the paths it was started with (`lk spawn --scope`, `--read-only`) |
| Session command | `bin/lk` | `lk spawn`, `lk verify` and `lk close`: start a task session (Claude, native Codex or Antigravity through Paseo) under the naming rule and the session limit, run its check commands where it worked, and close it only when its branch is safe, keeping a record of tokens, time and whether it was verified |
| Skills | `skills/` | `setup` to finish the install, `update` to get a new version and bring the hub folder up to date |
| Install scripts | `scripts/` | `setup_hub.py`, called by the `setup` skill, copies the hub folder and merges settings. `update_hub.py`, called by the `update` skill, brings the hub folder up to the new templates |
| Settings examples | `examples/` | Sample settings for the hub and supervisor sessions, such as permissions and the default model |

## From assignment to report

The hub starts a worker and sends an assignment marked `[배정]`. The opening lines tell the worker to stay within scope and report blockers without claiming completion. In `TASK`, the hub records the original request and its interpretation on separate lines. The remaining fields are `DELIVERABLE`, `SCOPE`, `VERIFY` and `STOP WHEN`.

When the worker sends a report marked `[보고]`, the hub records the outcome in `STATUS.md`. It forwards any `[질문]` line to `decisions.json` for the user to answer. Both appear on the dashboard.

For a Claude session like the one in the diagram, read recent output with `claude logs NAME` or join with `claude attach NAME` to refine a draft. The worker includes your decisions in its report. For Codex, continue the conversation with `lk send`.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/en/flow-dark.png">
  <img alt="Sequence from assignment to report: the user gives the hub a job, the hub starts a task session with lk spawn and sends the assignment. The task session commits in a worktree, and the lane write guard hook blocks its writes to other lanes. For work with many rounds, such as a draft, the user goes into the task session with claude attach and talks there. When it reports, the hub closes it with lk close and updates STATUS.md and the dashboard reads the hub folder and shows it to the user." src="docs/images/en/flow-light.png" width="800">
</picture>

## Quick start

### Install the Claude Code plugin

You need Claude Code and Python 3.8 or later.
The steps are the same on Windows, Linux and macOS.

The hub rule templates (`templates/hub`) and the skill documents are written in Korean. The hub session reads them as they are, so the hub follows Korean rules and writes Korean messages unless you translate the templates.

In a terminal (PowerShell on Windows), install the plugin from the GitHub marketplace.

```sh
claude plugin install lanekeeper --marketplace holiday0726/lanekeeper
```

When the install finishes you will see a note that the settings `python` and `hub_dir` are empty.
The next step fills them in.

Open `claude` in any folder and call the setup skill.

```
/lanekeeper:setup
```

The skill goes through these steps.
Running it again gives the same result.

1. Finds Python 3.8 or later.
   On Windows it tries `py -3` first, then `python`.
   Hooks run without a shell, so on Windows the setting is the absolute path to `python.exe`.
2. Asks for the hub folder.
   The default is `hub` under your home folder.
   You can also pass it directly, as in `/lanekeeper:setup C:/Users/<you>/hub`.
3. Creates the hub folder and copies the rule templates and settings examples.
   Files that already exist are not overwritten.
4. Adds `crossSessionInbound: "accept"` to your user settings (`~/.claude/settings.json`) if it is missing (`examples/user.settings.json`).
   Other settings such as the model are left alone.
   Existing values stay, and the file is backed up to `settings.json.bak-<time>` before writing.
5. Puts the hub folder path into `agents.json`, and sets the plugin settings `python` and `hub_dir`.
6. Asks whether to install the [Addy-skills](https://github.com/holiday0726/Addy-skills) plugin if it is missing. The default is not to install it.

When the skill is done, close the session and open a new one in the hub folder.
Settings take effect only after Claude Code is opened again.

```sh
cd ~/hub
claude
```

When the session opens and shows a line starting with `대시보드 http://127.0.0.1:4990 떠 있음` (dashboard is up), open that address in a browser.
To view it from a browser on another PC, see [Viewing from another PC](#viewing-from-another-pc). The hook message points to the Korean heading of the same section, "다른 PC 에서 보기".
In the hub session, type `/rename hub`.
Then fill in the `<...>` spots as in steps 1, 2, 4, 5 and 6 of [Set up the hub folder](#set-up-the-hub-folder).

To get a new version, see [Updating](#updating).

## Updating

If you run `bin/lk` directly from a clone for Codex, run `git pull` in that clone. For the Claude Code plugin, run both commands below in a terminal. If you registered a local clone as your marketplace, run `git pull` in that clone first.

```sh
claude plugin marketplace update lanekeeper
claude plugin update lanekeeper@lanekeeper
```

Run `/reload-plugins` in your open Claude Code session or restart Claude Code. Update the [optional skill catalog](#choose-skills-for-a-session) separately.

### Apply template changes to the hub folder

Call the update skill in the hub session. Version 0.6.0 lacks this skill, so update the plugin first using the commands above.

```
/lanekeeper:update
```

1. The skill checks for plugin updates and reports the old and new versions. For a local clone, it asks before running `git pull`.
2. It compares the hub folder with the new templates, shows what would change, and sums up the CHANGELOG since your version. This step changes nothing.
3. If you say yes, it backs up to `<hub folder>/.lanekeeper/backup-<time>/` and then makes the changes.
   - Rule documents (`CLAUDE.md`, `COORDINATION.md`) and settings (`.claude/settings.json`, `supervisor.settings.json`): your lines stay and only what changed in the templates goes in. Where you and the template changed the same place, the file is left alone and the skill suggests what to add. For settings JSON it adds only new top level keys and only shows nested changes such as new permission lines.
   - Status board, roster, lanes, decisions and dev occupancy (`STATUS.md`, `agents.json`, `lanes.json`, `decisions.json`, `dev-occupancy.json`): created only when missing, never changed. A hub without `lanes.json` gets one made from the `lanes` in its `agents.json` (`migrate`).
   - User settings (`~/.claude/settings.json`): missing keys are added, as `/lanekeeper:setup` does.
4. It tells you how to undo: `update_hub.py <hub folder> --restore <backup folder>` puts the hub folder back as it was.

It compares against the template copies that `/lanekeeper:setup` or the last update left in `<hub folder>/.lanekeeper/base/`.
A hub folder made with 0.6.0 or earlier has no such copies, so the first update shows the full difference between your files and the new templates and you pick what to take. After that only template changes show up.

### Automatic updates and the dashboard

Claude Code disables automatic updates by default for GitHub marketplaces. To enable them, open `/plugin`, go to **Marketplaces**, select `lanekeeper` and choose **Enable auto-update**. Claude Code checks within ten minutes of your first message in a session. When you see an update notification, run `/reload-plugins`.

A dashboard that is already running keeps showing the old version, because the hook only starts a server when none is running. Stop it with the pid on the first line of its log (see [Dashboard](#dashboard)), then open the hub session again. From 0.5.0 the session start message says so when the running server is from another version. That message points to the Korean heading of this section, "업데이트".

The two commands above and automatic updates replace only the plugin's own copy under `~/.claude/plugins/cache/`. These stay as they are:

- The hub folder: the rule documents and data files that `/lanekeeper:setup` copied, `.claude/settings.json` and `supervisor.settings.json`. Template changes in a new version go in only when you say yes in `/lanekeeper:update`.
- Your user settings (`~/.claude/settings.json`) and the plugin settings (`python`, `hub_dir` and the rest), which are stored under the plugin name.
- The dashboard logs in `~/.claude/plugins/data/lanekeeper-lanekeeper/`.

## Moving from the old name

Up to 0.3.0 the plugin was called `agent-hub`. Remove it with `claude plugin uninstall agent-hub@agent-hub` and `claude plugin marketplace remove agent-hub`, install as in [Quick start](#quick-start), and run `/lanekeeper:setup <hub folder>` to enter the settings again. The hub folder stays as it is. Details are in the [CHANGELOG](CHANGELOG.md) under 0.4.0.

## Manual install

To change the code, clone the repository and add the folder as a local marketplace. Then run `/lanekeeper:setup` as in [Quick start](#quick-start). It fills in `python` and `hub_dir`.

```sh
git clone https://github.com/holiday0726/lanekeeper.git ~/lanekeeper
claude plugin marketplace add ~/lanekeeper      # Windows: C:/Users/<you>/lanekeeper
claude plugin install lanekeeper@lanekeeper
claude plugin details lanekeeper@lanekeeper     # installed if it shows Skills (2), Hooks (2)
```

Keep the clone in place. The marketplace points to it, and Claude Code runs a copy under `~/.claude/plugins/cache/`. Follow the [update steps for a local clone](#updating). For a PC without internet access, carry over `git bundle create ../lanekeeper.bundle HEAD main` and clone the bundle there.

## Addy-skills (optional)

The "스킬 쓰는 때" (when to use skills) section of the hub template `CLAUDE.md` calls skills from the [Addy-skills](https://github.com/holiday0726/Addy-skills) plugin: seven skills that oversee assignments and reports (`addy-skills:agent-oversight` and the skills under it), and `git-message` with an optional git message check hook. `git-message` lived in lanekeeper until 0.5.1. Without the plugin the hub skips that section.

```sh
claude plugin install addy-skills --marketplace holiday0726/Addy-skills
```

## chan-humanizer (optional)

The hub template `CLAUDE.md` uses the `chan-humanizer:chan-humanizer` skill from the [chan-humanizer](https://github.com/holiday0726/chan-humanizer) plugin when it writes decisions and `STATUS.md`. That skill was `humanizer` in lanekeeper until 0.5.1 and `humanizer` in Addy-skills until 0.9.1. chan-humanizer builds on blader/humanizer and adds rules for Korean translationese. Without the plugin the hub writes without it.

```sh
claude plugin install chan-humanizer --marketplace holiday0726/chan-humanizer
```

## Settings

`/lanekeeper:setup` fills in the first two. Change any of them with `claude plugin configure lanekeeper@lanekeeper`, or `/plugin configure lanekeeper@lanekeeper` in a session.

| Key | Required | Meaning | Default |
|---|---|---|---|
| `python` | Yes | Python 3 command that runs the hooks. `python3` on Linux and macOS, the absolute path to `python.exe` with `/` on Windows (hooks run it without a shell) | none |
| `hub_dir` | Yes | Absolute path to the hub folder. On Windows write it with `/`, as in `C:/Users/<you>/hub` | none |
| `dashboard_port` | No | Dashboard port. The address is always `127.0.0.1` | `4990` |
| `orca` | No | Whether to open the dashboard in an Orca browser tab when the hub session opens | on (only if the `orca` command exists) |
| `lane_message_hub_only` | No | Whether workers may `SendMessage` only to the hub ([Hooks](#hooks)) | off |

## Set up the hub folder

The hub folder is where you open the hub session, and it must be the same path as the `hub_dir` setting. Copy the rule templates and settings examples into it.
If you used `/lanekeeper:setup`, the copy below and steps 3 and 4 are already done.

Linux, macOS:

```sh
mkdir -p ~/hub/.claude
cp ~/lanekeeper/templates/hub/* ~/hub/
cp ~/lanekeeper/examples/hub.settings.json ~/hub/.claude/settings.json
cp ~/lanekeeper/examples/supervisor.settings.json ~/hub/supervisor.settings.json
```

Windows PowerShell:

```powershell
$hub = "C:\Users\<you>\hub"; $src = "C:\Users\<you>\lanekeeper"
New-Item -ItemType Directory -Force "$hub\.claude" | Out-Null
Copy-Item "$src\templates\hub\*" $hub
Copy-Item "$src\examples\hub.settings.json" "$hub\.claude\settings.json"
Copy-Item "$src\examples\supervisor.settings.json" "$hub\supervisor.settings.json"
```

After copying, fill them in for your project. A plugin cannot set permissions or the default model, so they come as example files.

1. `.claude/settings.json`: model and permissions of the hub session. Put the repositories the hub must not edit directly into the `<레인 저장소>` (lane repository) spot under `deny`, and their parent folders into `additionalDirectories`.
2. `supervisor.settings.json`: the file the hub attaches with `--settings` when it starts a supervisor session. Write what the supervisor is allowed to do as sentences in `autoMode.allow`.
3. Merge the keys of `examples/user.settings.json` into your user settings (`~/.claude/settings.json`, on Windows `%USERPROFILE%\.claude\settings.json`) by hand. `crossSessionInbound: "accept"` lets messages between sessions arrive without waiting for approval.
4. Put the hub folder path into `resident.hub.cwd` in `agents.json`, and match the name with `/rename hub` inside the hub session. The dashboard treats the session whose `lane` is `HUB` (any case) in this file as the hub. In `lanes.json`, list the paths each lane owns under `lanes`, for example `"WEB": ["~/projects/web"]`. `*` and `?` match within one folder name (`"~/projects/worktrees/web-*"`). The bracket `[` is a plain character. The lane write guard hook and the dashboard read it. If `lanes.json` does not parse, the hook blocks every write outside the hub folder until it is fixed. Task sessions are not listed anywhere: the dashboard reads them from `claude agents --json` and their `task-T<YYYYMMDD>-<NN>-<topic>` names. `python3 ~/lanekeeper/scripts/lane_deny.py ~/hub` prints matching `deny` lines for step 1.
5. Fill in lanes, repositories and interfaces at the `<...>` spots in `CLAUDE.md` and `COORDINATION.md`.
6. Decide two things. Change the cap on task sessions running at once (8 by default) to fit your PC and plan: it is `env.LANEKEEPER_MAX_TASKS` in `.claude/settings.json` and `supervisor.settings.json`, and `lk spawn` enforces it. Also put the hub folder into `env.LANEKEEPER_HUB_DIR` in both files, so `lk` finds the hub even when it runs from a repository folder. In `CLAUDE.md`, merge delegation under "하지 않는 것" (what the hub does not do) is optional: delete that line if you do not use it, or write below it whether you allow it and which repositories are exceptions.

## Dashboard

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/dashboard-dark.png">
  <img alt="Dashboard Agents tab: a sidebar with the tabs and usage rings on the left, the optional 3D office turned on at the top, where each session has a desk and the hub has its own seat, and below it a flow chart of the sessions around the hub" src="docs/images/dashboard-light.png" width="800">
</picture>

The dashboard labels are in Korean.

Every few seconds it reads `agents.json`, `lanes.json`, `decisions.json`, `STATUS.md` and `dev-occupancy.json` in the hub folder, plus the session records under `~/.claude`, and shows them. It only reads. It does not send input to sessions or stop them.

<img alt="Dashboard office scene: the hub sends an assignment, an orange sheet flies from the hub's seat to a session's desk, and a working session types at its lit screen while a resting one sits in the lounge" src="docs/images/demo.gif" width="800">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/dashboard-flow-dark.png">
  <img alt="Dashboard Flow tab: a tilted 3D graph with the hub in the middle and arcs for the assignments and reports exchanged between sessions, and the message list below" src="docs/images/dashboard-flow-light.png" width="800">
</picture>

The sessions and data on screen are samples for illustration.

| Tab | What it shows |
|---|---|
| 에이전트 (Agents) | A flow chart with the hub in the middle, or a card list. Click a session for its conversation and the `claude logs` screen. The `3D 오피스` (3D office) button turns on an optional isometric office above it and only then loads three.js. Each session has a desk: it sits and types while it works, shows an orange `!` when it waits for you, and walks to the lounge when it rests. Assignment and report sheets fly between the hub and the desks. Drag to turn the room, click a person to open that session. Drag the line under the office, or use the arrow keys on it, to change its height. Pull it all the way up to fold it away. Without WebGL the office and the line stay hidden. A session that another one started with `lk spawn` or `claude --bg` (for example one a supervisor started) sits under that session in the flow chart, and its card in the list names it. This comes from the `claude --bg` output kept in the starting session's transcript, not from a guess |
| 결정 (Decisions) | Decision items from `decisions.json` and sessions waiting for user input right now |
| 현황 (Status) | `STATUS.md` |
| 흐름 (Flow) | `SendMessage` between sessions as a graph and a list. The graph is tilted 3D by default (drag or arrow keys to turn it) and can be switched to flat. The prefixes `[배정]`, `[보고]` and `[알림]` tell the kinds apart |
| 할 일 (To do) | To do list per session |

When the window is 1000px or wider, the tabs move to a sidebar on the left and the usage rings sit at its foot.

When you open a session in the hub folder, the hook starts the dashboard for you, so there is nothing else to run. To start it by hand, pass the hub folder and port as environment variables.

```sh
HUB_DIR=~/hub PORT=4990 python3 ~/lanekeeper/dashboard/server.py
```

```powershell
$env:HUB_DIR = "C:\Users\<you>\hub"; $env:PORT = "4990"; py -3 C:\Users\<you>\lanekeeper\dashboard\server.py
```

The log of a server started by the hook is at `~/.claude/plugins/data/lanekeeper-lanekeeper/dashboard-<port>.log`, and its first line has the server pid. To stop it, run `kill <pid>` (on Windows `Stop-Process -Id <pid>`). Each screen is described in [dashboard/README.md](dashboard/README.md) (Korean).

### Viewing from another PC

The dashboard listens only on `127.0.0.1`, so it opens only on the computer where Claude Code runs. To view it in a browser on another PC, it depends on your client.

- Same PC: open `http://127.0.0.1:<port>` as is.
- A client that forwards ports (VS Code or Cursor Remote, Orca): open the forwarded `http://127.0.0.1:<port>`. The dashboard answers only requests addressed to `127.0.0.1:<port>` or `localhost:<port>`, so the port on your PC must be the same number. If it is forwarded to a different number you get `bad host`.
- A client that does not forward ports, such as Paseo: keep the command below running on your PC and open `http://127.0.0.1:<port>`. The same command works in Windows PowerShell. If you changed the port, replace both 4990s with it. Your PC must be able to SSH to that host, and closing the window ends the tunnel.

  ```sh
  ssh -N -L 4990:127.0.0.1:4990 <user>@<host>
  ```

Do not bind it to `0.0.0.0` or put it behind a public tunnel service. Anyone who can reach the address can read session conversations and logs. If other accounts log in to the same PC, set the environment variable `LANEKEEPER_TOKEN` to a long random value before opening the hub session. The server then answers only to a browser that opened `http://127.0.0.1:<port>/?token=<value>` once (kept in a cookie), and the session start message shows that address.

## Hooks

`hooks/hooks.json` uses the form that does not go through a shell, so it works the same on Windows with Git Bash or PowerShell. All hook scripts are Python.

| Hook | When | What it does |
|---|---|---|
| Open dashboard (`open_dashboard.py`) | Session start (SessionStart) | Acts only when the project folder is `hub_dir` or inside it. Starts the dashboard if it is not running, and opens it in an Orca tab if `orca` is on. If the running server is from another version, it says to stop it ([Updating](#updating)) |
| Lane write guard (`lane_guard.py`) | Before Edit, Write, NotebookEdit, Bash, SendMessage | Blocks Claude sessions from writing to the hub or another lane. |

<details>
<summary>How the hook checks paths and Bash commands</summary>

The hub folder belongs to the hub, and each path under `lanes` in the hub's `lanes.json` (up to 0.7.1, `agents.json`) belongs to that lane.
If `lanes.json` does not parse, or without it an `agents.json` that holds `lanes` does not, every write outside the hub folder is blocked in every session on the PC until the file is fixed.
A broken `agents.json` with no `lanes` in it keeps only the hub folder protected, as before. A session may write only to its own lane, decided by the folder it was opened in (a worktree under `<repo>/.claude/worktrees/` counts as the repository). Other writes are blocked with a message to ask the hub. Windows paths with different case, backslashes or the `/c/` form count as the same path. Bash is checked on a best effort basis only: redirects (`>`, `>>`), `tee`, `sed -i`, `cp`, `mv`, `rm`, `touch`, `mkdir`, `ln`, `dd of=`, `patch`, `find -delete`, and git commands that write (`git -C <path>`, or after `cd`. Commands such as `status`, `log`, `diff`, `fetch`, `credential` and other reads pass). A target with a variable or command substitution (`$X/out`, `$(pwd)/x`) is judged only by the folder written before it and passes when there is none, as do relative targets after `cd $X`. `bash -c`, scripts and other commands get through, so this catches mistakes and is not a security boundary. With `lane_message_hub_only` on, workers may `SendMessage` only to the hub (the `agents.json` entries whose `lane` is `HUB` in any case). A session started with `lk spawn --scope` or `--read-only` is held to that too ([Write scope](#write-scope))

</details>

lanekeeper keeps to three hooks at most. It has two now, one SessionStart and one PreToolUse. New checks go into these before another hook is added.

Each time the lane write guard finishes a check, blocked or not, it writes the time, the first 8 characters of the session id and the tool name to `.lanekeeper/lane_guard.json` in the hub folder. When Claude Code skips the hook altogether, nothing is blocked and the command runs, so `lk doctor` and the dashboard read this file instead. They warn when a Claude task session is in a turn (`status` is `busy` in `claude agents --json`) and the record is missing or older than 30 minutes. Set `LANEKEEPER_GUARD_STALE_MINUTES` to change the limit. A session running one long command, or using only tools the hook does not watch (Read, Grep, MCP tools), calls no hook meanwhile, so the warning asks you to check the session transcript for PreToolUse hook errors and the plugin settings.

### Write scope

`lk spawn --scope <path>` (repeatable) and `--read-only` save the limit in that session's entry of the T record. The lane write guard finds the entry by the hook input's `session_id`: the entry's `id` is the short id `claude --bg` prints, the first 8 characters of the `sessionId`. It reads only the hub's copy (`<hub>/.lanekeeper/tasks/*.json`), which workers cannot write.

- `--scope`: after the lane rules pass, every write target must be one of the paths or under one. A relative `--scope` is taken from `--cwd`. A target in `<repo>/.claude/worktrees/<name>/` is also compared as the same path under `<repo>`, so a scope given for the repository holds after the session moves into a worktree. A git write targets the whole repository, so it passes when the repository it runs in (the nearest folder with `.git`) holds a scope path or sits inside one. The session can commit and push with a scope on a subfolder. `git clone` and `git init` write a new folder, so that folder is what gets compared. Git writes that take paths compare those paths with the scope: the paths after `--` in `git checkout -- <path>`, the path arguments of `git rm` and `git restore` (relative to `-C` or `cd`), and the folder `git apply` runs in (git skips patch paths outside it when run from a subfolder). `git checkout` without `--`, paths that start with a variable, pathspec magic such as `:/`, and `--pathspec-from-file` leave the paths unknown, so those are checked per repository as before. A scope given for the repository also allows the same path in the main checkout and in other worktrees. To hold a session to one worktree, give that worktree's path.
- A `--scope` session may write to its own working places outside the scope: Claude memory (`~/.claude/projects/*/memory/`), plan files (`~/.claude/plans/`), the `claude --bg` job temp folder (`~/.claude/jobs/<first 8 characters of sessionId>/tmp/`) and the temp folder Claude Code creates for each session (`<CLAUDE_CODE_TMPDIR or the system temp folder>/claude-<uid>/<project>/<sessionId>/`, which holds the scratchpad). `~/.claude` means `CLAUDE_CONFIG_DIR` when that is set. The rest of `/tmp`, other sessions' temp folders and the rest of `~/.claude` stay blocked outside the scope. If the session needs another temp folder, add it with `--scope`.
- `--read-only`: every write target is blocked, `/tmp` and the working places above included.
- `/dev/` and targets that start with a variable pass, as in the lane check. A session with no entry, an entry without these keys, or a `sessionId` that does not start with the recorded id (if it ever changes) is checked as before.
- Direct Codex sessions use `workspace-write` by default. Codex enforces `--read-only` and rejects `--scope`. For a separate worktree, create it first and pass its path with `--cwd`.
- Claude hooks do not run in Paseo sessions. If you specify a write limit, `lk` records it and prints a warning.

## Session commands (`lk`)

The plugin adds `bin/lk` to the Bash tool’s `PATH`. To find the hub, `lk` checks `--hub`, then `LANEKEEPER_HUB_DIR`, then the current directory and its parents.

| Command | When to use it |
|---|---|
| `lk spawn --name task-T20261215-03-fix --cwd "$PWD" --verify "python3 -m pytest -q"` | Start a Claude worker from a regular shell and register a check. Inside `lk hub`, also specify a category, skill or task summary. |
| `lk spawn --resident NAME` | Start a resident listed in `agents.json`. |
| `lk status NAME` | Read the status and latest reply from Codex. Check `usage` for the latest request and `total_usage` for the session. |
| `lk send NAME - < followup.md` | Send a file to an idle Codex thread. For the first turn, use `--message - < assignment.md` with `spawn`. |
| `lk verify T-20261215-03` | Run the registered checks in the working directory and record each exit code and HEAD. |
| `lk close NAME` | Check Git state and append the result to `.lanekeeper/closed.jsonl`. Missing verification for the current commit produces a warning. |

`lk verify` prints a summary, excerpts from failed checks and the path to the raw logs. Open the logs to inspect the same run. To see full output after each command finishes, run `lk verify T-20261215-03 --verbose`.

Use `lk doctor` to check prerequisites and authentication. It also warns on stderr when the lane write guard stops leaving its record ([Hooks](#hooks)). For direct Codex sessions, `lk wait NAME --timeout 300` waits up to 300 seconds and leaves the job running on timeout. If the process has exited but the status is still `running`, run `lk recover NAME` to mark it as `error` and inspect any remaining changes. Use `lk usage` for token counts and verification results from closed sessions.

`LANEKEEPER_MAX_TASKS` defaults to 8. Direct Codex launches count only direct sessions in the same hub. To use Paseo explicitly, select `--engine paseo-codex` or `--engine antigravity`. [Claude and Paseo command reference](docs/session-commands.en.md)

## Skills

| Skill | How to call | Use |
|---|---|---|
| setup | `/lanekeeper:setup [hub folder]` | Finishes the install. Creates the hub folder and fills in user settings and plugin settings. See [Quick start](#quick-start) |
| update | `/lanekeeper:update [hub folder]` | Gets a new version and brings the hub folder up to the new templates. It previews first and backs up before it changes anything. See [Updating](#updating) |

## Repository layout

```
.claude-plugin/   plugin.json, marketplace.json
dashboard/        server.py, index.html, app.css, js/, test_server.py, vendor/
docs/             README images (images/en, images/ko) and their sources (diagrams/en, diagrams/ko)
examples/         hub.settings.json, supervisor.settings.json, user.settings.json
bin/              lk
hooks/            hooks.json, open_dashboard.py, lane_guard.py, hubpath.py
scripts/          lk.py, lk_codex.py, lk_skills.py, groups/, skill-profiles.json, setup_hub.py, update_hub.py, lane_deny.py
skills/           setup/, update/
templates/hub/    AGENTS.md, CLAUDE.md, COORDINATION.md, STATUS.md, agents.json, lanes.json, decisions.json, dev-occupancy.json
tests/            tests for the hooks and the install and update scripts
```

## Running the tests

```sh
python3 -m pip install pytest
python3 -m pytest -q                    # hooks, install and update scripts, dashboard server (tests/, dashboard/)
claude plugin validate --strict .       # manifest check
```

On Windows use `py -3` in place of `python3`. The hook tests run under the same conditions as a Korean Windows locale (standard I/O default cp949). GitHub Actions runs the same tests on Linux and Windows for every push ([.github/workflows/test.yml](.github/workflows/test.yml)).

### Check skill selection against the GitHub catalog

Run this in Bash from the repository root. The subshell uses a temporary `HOME` for both the GitHub catalog and the check.

```sh
(
  set -e
  unset LANEKEEPER_HUB_DIR
  HOME=$(mktemp -d)
  export HOME
  mkdir "$HOME/hub"
  bin/lk skills init --catalog https://github.com/holiday0726/chan-skills.git
  python3 tests/check_skill_catalog.py --hub "$HOME/hub" --output "$HOME/report.json"
)
```

The script checks 100 requests across 16 groups. Each case passes its expected group with `--category` and the request as `--task`. It checks the selected group, engine and skills, then compares the paths and bundle text in the prompt with the catalog files. It starts no workers and runs no external skill tools. Open the JSON file at the printed path to inspect `failed_ids` and each case's `errors`.

## License and credits

MIT license ([LICENSE](LICENSE)). Bundled parts follow their own licenses.

- `dashboard/vendor/three.min.js`, `OrbitControls.js`: [three.js](https://github.com/mrdoob/three.js) r128 (npm 0.128.0, unchanged), MIT, `dashboard/vendor/three-LICENSE`
- `dashboard/vendor/xterm.js`, `xterm.css`: [xterm.js](https://github.com/xtermjs/xterm.js) 5.5.0, MIT, `dashboard/vendor/xterm-LICENSE`
- `dashboard/vendor/WantedSansVariable.woff2`: [Wanted Sans](https://github.com/wanteddev/wanted-sans) 1.0.3, SIL OFL 1.1, `dashboard/vendor/WantedSans-OFL.txt`

The optional skill ranking uses code from [Graph of Skills](scripts/vendor/graph_of_skills/README.md) under the MIT license.

We used Archify for the [architecture diagram](docs/diagrams/en/architecture.json) and diagram-design for the [sequence diagram](docs/diagrams/en/flow.html).
