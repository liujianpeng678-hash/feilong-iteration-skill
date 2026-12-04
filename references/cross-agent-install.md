# Cross-agent installation · 多端安装

Download or clone this repository. Keep the complete skill directory together so
references, scripts, and example inputs travel with it. In the paths below, copy
it as a child directory named `feilong-iteration-skill`. `~/` denotes your home directory.

下载或克隆整个仓库。安装时保持目录完整、使用固定目录名。按使用范围选一个位置，
该位置下应能直接找到 `feilong-iteration-skill/SKILL.md`。

| Client | Project skills root | Personal skills root | Quick discovery check |
| --- | --- | --- | --- |
| Codex CLI | `.agents/skills/` | `~/.agents/skills/` | Start `codex`, then enter `/skills` or open the `$` skill picker. |
| Claude Code | `.claude/skills/` | `~/.claude/skills/` | Start `claude`, then enter `/feilong-iteration-skill`. |
| Gemini CLI | `.gemini/skills/` | `~/.gemini/skills/` | Run `gemini skills list --all` from the target workspace. |
| Cursor | `.cursor/skills/` | `~/.cursor/skills/` | Start a new Agent chat and type `/` to find the Skill. |
| OpenCode | `.opencode/skills/` | `~/.config/opencode/skills/` | Start `opencode` and ask it to load the Skill using the native `skill` tool. |

Sources. [Codex](https://developers.openai.com/codex/skills) · [Claude Code](https://code.claude.com/docs/en/skills) · [Gemini CLI](https://geminicli.com/docs/cli/skills/) · [Cursor](https://cursor.com/changelog/2-4) · [OpenCode](https://opencode.ai/docs/skills/)

## Install from a local checkout · 从本地仓库安装

From the downloaded repository root, paste the matching command. Replace the
skills root with the value from the table. Use an absolute destination in a
different project for a project-scoped install. The commands create a fresh
installation and stop if the target already exists.

在下载后的仓库根目录运行相应命令。按表替换技能目录，可填写另一个项目下的绝对路径。
若同名安装已存在，先在该安装目录更新到目标版本，避免出现重复入口。

### macOS / Linux

```sh
skill_root="$HOME/.agents/skills"
skill_dest="$skill_root/feilong-iteration-skill"
test ! -e "$skill_dest" && test ! -L "$skill_dest" && mkdir -p "$skill_root" && cp -R . "$skill_dest"
```

### Windows PowerShell

```powershell
$skillRoot = Join-Path $HOME '.agents/skills'
$skillDest = Join-Path $skillRoot 'feilong-iteration-skill'
if (Test-Path -LiteralPath $skillDest) { throw 'Skill installation already exists' }
New-Item -ItemType Directory -Force -Path $skillRoot | Out-Null
Copy-Item -LiteralPath (Get-Location).Path -Destination $skillDest -Recurse
```

## Verify and invoke · 验证与调用

Start a new session in the target workspace and run the discovery check above.
Then ask: “Use feilong-iteration-skill to outline the first self-check for a new
Skill. List the evidence you would need.” To verify the installed assets, run
`python scripts/validate_skill.py .` from the installed directory.

在目标工作区新开会话，按表确认客户端已发现技能，再输入“用飞龙迭代 Skill
为这个新 Skill 做首轮自检”。进入安装目录运行相同的 Python 命令验证完整性。
要试跑脚本全流程，见[英文快速体验](../README.md#60-second-quickstart)或
[中文快速体验](../README.zh-CN.md#60-秒快速体验)。
