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
  - agent: `main` 上的补丁改动后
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
  - `main` 是唯一的长期分支，承载全部自有补丁（默认），维护规则同 claude-code-warp 仓库的 `mirai.md`。
- Rules:
  - agent: 同步基线为 `upstream/main`——上游无 tag、无 release
