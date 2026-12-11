## 自构建

oss:自构建
- What:
  - 自维护 fork：[laaaaaaaaaxxxx/codex-warp](https://github.com/laaaaaaaaaxxxx/codex-warp)，本机克隆 `~/agentic/projects/codex-warp`。
- Why:
  - human: 一定要改 CodeX fork 吗？改。如果我们愿意 fork 这个 CodeX 的插件，通知插件会不会更好一点？
- tests:
  - agent: 批准前已启动的会话：只走 `config/batchWrite` 时 `Stop` 仍 Failed；再把 `.hook-trust` 基线写成新内容哈希后，`Stop` 3 个全部 Completed 并发出 `stop`。
  - agent: 批准后启动的 `codex exec`：3 类 hook 全部 Completed，发出 `session_start`、`prompt_submit`、`stop`。
- How:
  - agent: 安装时
    -- 插件市场 `codex-warp` 为本地来源 → `codex plugin add` 把 `plugins/warp` 复制进插件缓存
    -- 非 Git 来源 → Warp 不判需要更新，也不重加官方市场
  - agent: `custom` 上的补丁改动后
    -- 重跑 `codex plugin add warp@codex-warp` → 缓存刷新
    -- 插件内容一变，全部 hook 转 `modified`，执行时显示 `Failed`
    -- `config/batchWrite` 写入 `hooks.state` → 新启动的会话恢复
    -- 运行中的会话沿用启动时读入的信任状态 → 刷新缓存后其 warp hook 不再送达 Warp，改写 `.hook-trust` 基线也恢复不了，只能重开会话（EPY-1067 实测）
- status:
  - agent: 2026-11-06 fork 已建，本机仍装官方 `warp@codex-warp`
  - agent: 2026-11-06 本机市场切到本地克隆，待 `/hooks` 批准
  - agent: 2026-11-06 6 个 hook 已批准，`.hook-trust` 基线已更新
  - agent: 2026-11-07 真实回合前压缩验收通过

oss:分支
- What:
  - 镜像分支为 `main`，补丁分支为 `custom`（默认），维护规则同 claude-code-warp 仓库的 `mirai.md`。
- Rules:
  - agent: 同步基线为 `upstream/main`——上游无 tag、无 release

---

## 补丁

commit:回合前压缩显示进行中
- title:
  - ✨ feat(EPY-1022): 回合前压缩时让 Warp 显示进行中
- What:
  - agent: 回合前压缩开始时向 Warp 补发 `prompt_submit`，回合中压缩与手动 `/compact` 不发。
- Why:
  - human: 在压缩上下文时 warp 通知是 is done
- tests:
  - agent: `pre_compact_test.py` 4 个全过；`test-hooks.sh` 65 个全过。
  - agent: `notification_tty_test.py` 5 个在 macOS 上超时失败，未打补丁的 `main` 同样 5 个失败。
  - agent: 真实 Codex 0.166.0 接假 provider，回合前压缩：无 `query` 的 `prompt_submit` 与压缩请求同刻发出，压缩 2.5 秒结束后才到带 `query` 的那条。
  - agent: 同一环境回合中压缩：`PreCompact` 与 `UserPromptSubmit` 的回合号相同，整轮只发 1 次 `prompt_submit`。
  - agent: 真实 Warp 加真实 provider，以 `model_auto_compact_token_limit=1000` 触发回合前压缩：压缩 9.2 秒，`cli_agent_status` 全程 `in_progress`。
- How:
  - agent: `PreCompact`（`auto`）到达时
    -- 回合号与记录相同 → 回合中压缩 → 不发，保留 Warp 显示的提问
    -- 回合号不同 → 回合前压缩 → 发无 `query` 的 `prompt_submit`
  - agent: `UserPromptSubmit` 通知发完后
    -- 回合号写进 `$PLUGIN_DATA/<session_id>.turn`
- must never:
  - agent: 让 `PreCompact` 匹配 `manual`——手动 `/compact` 不跑 `Stop`，面板会卡在进行中

commit:嵌套在 Claude 里不发通知
- title:
  - 🐛 fix(EPY-1067): 在 Claude Code 里嵌套运行时不向 Warp 发通知
- What:
  - agent: `warp-notify.sh` 检测到 `CLAUDECODE` 就退出。
- Why:
  - agent: Claude 在 Bash 里跑 `codex exec` 时，沿父进程链找到的是外层 Claude 的终端，codex 的 `stop` 把外层 pane 切成了完成。
- tests:
  - agent: 带 `CLAUDECODE=1` 新起 `codex exec`：3 类 hook 全部 Completed，Warp 收到 0 条事件，外层 pane 保持 `in_progress`。

commit:分号转义
- title:
  - 🐛 fix(EPY-1206): 消息正文里的分号改写成 \u003b
- What:
  - agent: `warp-notify.sh` 发送前把正文里的 `;` 全部换成 `\u003b`，缘由见 claude-code-warp 仓库的 `mirai.md` `commit:分号转义`。
- tests:
  - agent: 带 20 个分号的命令按 Warp 的 16 段上限解出来与原文一致；去掉替换后该测试失败。

commit:后台 shell 列表上报
- title:
  - ✨ feat(EPY-1206): 上报后台 shell 列表，并随 shell 退出更新
- What:
  - agent: `stop` 始终带 `background_shells`，没有时报 `[]`；之后有 shell 退出，插件自己重报剩下的。
- Why:
  - human: 我们手上不只用了 Claude，还用了 Codex 和 Antigravity
  - human: 还有规则是 Codex 开放能力，我们的 Warp 通知的那个工具，或者是插件来做编排
  - agent: 后台 shell 退出时 Codex 不跑任何 hook，也不像 Claude、agy 那样自己开新一轮，列表没人更新就一直停在旧的。
- How:
  - agent: `Stop` 到达 → 读输入里的 `background_terminals`（codex 仓库的 `mirai.md` `commit:Stop 输入带后台终端`）→ `os_pid` 及其后代里有监听 TCP 端口的标 `is_service`
  - agent: 列表不为空 → 留一个观察进程，每秒看一次这些 `os_pid`
    -- 有退出的 → 发 `background_shells_changed` 带剩下的；Warp 不认识这个事件名，只换列表，不动状态
    -- 列表清空、下一次 `Stop` 接手或 Codex 退出 → 结束
- Rules:
  - agent: 观察进程不能占着 hook 的 stdout / stderr——Codex 等它们关闭才算 hook 结束
  - agent: 要配带 `background_terminals` 的 Codex；旧版 Codex 没有这个字段，`on-stop.sh` 直接报错，不去猜进程表
- 取舍:
  - agent: 服务标记只在列表变化时重算，答完之后才开的端口要到下一次变化才标上。
- tests:
  - agent: `background_shells_test.py` 4 个在 macOS 与 Linux 全过，用真实进程、端口与伪终端：逐个退出、没有 shell、下一次 `Stop` 接手、Codex 退出后观察进程结束。
  - agent: [[MiniPC]] 真实 warp-oss 加补丁版 Codex 与假模型服务，起两个普通命令和一个 http 服务：竖排 tab 为闪电加 3，悬停列出三条命令原文；发新消息时不消失；一个自己退出后变 2；`/stop` 后清空；全程状态为 `success`。
  - agent: 2026-12-10 [[mac]] 换装后真实模型实测：`sleep 25` 与 http 服务各一条，服务带标记；发新消息时列表不丢；`sleep` 结束后只剩服务；关掉 tab 后观察进程没有残留。
  - human: 看了一眼，没什么问题
