# AIEO 规范与可复用工具核对

只读核对取自 [AIEO main 固定提交 d73bff436ca8ab21a30d835267cdf7643cc79d8d](https://github.com/damwate/AIEO/tree/d73bff436ca8ab21a30d835267cdf7643cc79d8d)。任务书附录列出的 8 个 blob 与该提交逐一一致。

| 来源 | 核对结论 |
|---|---|
| [Basic v0.3](https://github.com/damwate/AIEO/blob/d73bff436ca8ab21a30d835267cdf7643cc79d8d/basic/WORKFLOW.md) | 独立验收六查及 PASS/REJECT/BLOCKED，ST-01/03/04/05/08/09/12，按同一根因三轮止损，原请求/回复字节与 SHA-256 留在 AIEO，完整 diff 和证据绑定被测 SHA |
| [Standard v0.1](https://github.com/damwate/AIEO/blob/d73bff436ca8ab21a30d835267cdf7643cc79d8d/standard/WORKFLOW.md) 与 [M2](https://github.com/damwate/AIEO/blob/d73bff436ca8ab21a30d835267cdf7643cc79d8d/standard/parallel-governance-draft.md) | M1 默认，M2 是按需启用的生效模式。独立 worktree、分支、开发与验收会话，同文件单写者，派单采集串行与全局 session_lock。Standard 正文 §3 及生效记录比附录表中的历史候选描述更新。DEC-010 的 main 合并、生产发布、数据删除由用户拍板，DEC-017 扩展门禁保留 |
| [冻结 C1–C8](https://github.com/damwate/AIEO/blob/d73bff436ca8ab21a30d835267cdf7643cc79d8d/docs/phase1/platform-contract-v1.0.md) 与 [GitPointer v1.0](https://github.com/damwate/AIEO/blob/d73bff436ca8ab21a30d835267cdf7643cc79d8d/contracts/v1.0/git-pointer.schema.json) | ARG 路由是项目自身接口。材料对象直接接受原 schema，含 `transport/owner/repo/branch/commit_sha/path/artifact_sha256/size_bytes/media_type/contract_version/task_id/execution_id`。被审代码 SHA、材料 SHA、ARG job/dispatch 与 AIEO execution ID 各自保留。源 task 字段可承载普通项目 ID |
| [经验 L-007/008/014/016/018](https://github.com/damwate/AIEO/blob/d73bff436ca8ab21a30d835267cdf7643cc79d8d/docs/AI-DEV-LESSONS.md) | 文件通过固定 Git SHA，短简报 ≤1200B，入站保存完整字节，网络故障走限时工具，已送达或送达未知先对账。换会话遵循迁移评估及自包含简报 |
| [环境清单](https://github.com/damwate/AIEO/blob/d73bff436ca8ab21a30d835267cdf7643cc79d8d/phase0/environment-inventory.md) 与 [SETUP-CHECKLIST](https://github.com/damwate/AIEO/blob/d73bff436ca8ab21a30d835267cdf7643cc79d8d/toolkit/SETUP-CHECKLIST.md) | 已配置代理端口会变化。已配置、端口可连、目标 TLS/授权是不同检查。clone、push 及私库读取各有独立条件 |

## 工具引用

| 工具 | 用途与落点 |
|---|---|
| [check_taskpack.py](https://github.com/damwate/AIEO/blob/d73bff436ca8ab21a30d835267cdf7643cc79d8d/basic/tool/check_taskpack.py) | IDE 用 `python -I basic/tool/check_taskpack.py basic/tasks/<任务ID>` 自检，流程记录留原任务 |
| [check-binding.py](https://github.com/damwate/AIEO/blob/d73bff436ca8ab21a30d835267cdf7643cc79d8d/toolkit/check-binding.py) | IDE 只读核对基线/parent 链及完整 SHA，按工具三态处理。另交实际完整 diff |
| [git_pointer.mjs](https://github.com/damwate/AIEO/blob/d73bff436ca8ab21a30d835267cdf7643cc79d8d/phase0/tools/git_pointer.mjs) | S3 优先在调用端直接引用原工具的构造、schema、指定 SHA 回读和 hash/size 核验。工具可限制大小/路径、拒绝重定向并有限重试。CLI 默认 raw 读取且 `read` 输出至新的空目录，不适合作 ARG 常驻读取或权限系统。S0 未运行 Node 工具，私库访问需另验 |
| [check-push.mjs](https://github.com/damwate/AIEO/blob/d73bff436ca8ab21a30d835267cdf7643cc79d8d/toolkit/check-push.mjs) | 原工具已有只读代理配置探测及 `git push --dry-run`。按授权范围在调用端用于诊断，回传限时失败原因。ARG 无推送、无第二套代理探测器 |
| [gpt_dispatch.mjs](https://github.com/damwate/AIEO/blob/d73bff436ca8ab21a30d835267cdf7643cc79d8d/phase0/tools/gpt_dispatch.mjs) | 已核对单源、session_lock、1200B、发/收分离和原始回复归档原则。S0 仅静态读取，保持既有 AIEO 流程与工具边界 |

S0 核对适配形状和 mock 故障语义。工具复用运行、真实材料和独立审查的验证见 S3/S5。
