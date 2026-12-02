# ARG v1 冻结契约

S0 实现下表标为「已运行」的入口。后续卡片实现其余入口及状态语义。调用方以 HTTP 状态和 `error.code` 判断结果。

## 请求与身份

- 请求体为 UTF-8 JSON 对象，最多 16 KiB。必填 `request_id`、`source_task_id`、`source`、`project`、`message`，均为非空白字符串。ID 使用小写、带连字符的非零 UUID。调用方为每个新问题生成一个新 UUID。
- 可选 `step_id`、`correlation_id`、`conversation_ref`、`previous_review_ref`（非空白字符串），`round`（1 至 2147483647 的整数），`reviewed_repository`（owner/repo），`base_sha`、`reviewed_commit`（40 位小写 hex），`material_pointers`（非空 AIEO GitPointer v1.0 对象数组），`material_verification`。后三类材料字段或任一被审代码绑定字段出现即进入正式材料检查。正式材料检查要求 `step_id`、`round`、`correlation_id` 和所有代码及材料绑定字段齐备。
- `material_verification` 是调用方声明 `{"status":"VERIFIED","evidence_pointer":{…}}`，其中 evidence_pointer 为 AIEO GitPointer v1.0，指向包含本轮被审代码 SHA、各材料 SHA/manifest hash/size 及逐文件校验结果的证据。它只证明调用方申报了核验。独立审查另按 AIEO 六查和当前 SHA 取证。S0 接受上述字段的外层形状，有正式材料字段的任务在检查阶段返回 BLOCKED。
- 身份由服务器用 `Authorization: Bearer …` 映射到设备。 `source`、项目名及代理转发来源只用于上下文。读取他人 job 或按 request ID 查不到归属时使用相同 404。客户端及本地管理员独立凭证。Tailscale 转发到回环时同样检查普通授权，管理面使用独立本地监听及管理凭证。
- 幂等作用域为 `(设备身份, request_id)`。未知顶层字段、重复 JSON 键、浮点数、超出 ±9007199254740991 的整数或非 UTF-8 标量拒绝。省略顶层可选 null 值作为规范化。其余字段和嵌套 null 原样保留。所有对象键按 Unicode 码点升序排序，数组保留顺序，无额外空白。字符串使用 JSON 必需转义，保留 Unicode 字符与原始空白，不做 Unicode 规范化。所得 UTF-8 JSON 无 BOM，取小写 SHA-256。服务地址、运行标识、认证和重试元数据均在 JSON 之外。
- `message` 是短问题。S0 直接计费 UTF-8 字节，超过 1200B 返回 413。S3 对实际完整出站简报计量，含正文、信封、GitPointer 和验收要求。超额必须在发送前拒绝，保留完整内容供调用方改用短指针。

## HTTP

应用生成的 JSON 响应均含 `run_id`（每次启动随机 UUID）。以下有写入的入口均要求 `X-ARG-Run-ID`。客户端在首次提交前从 health 读取它，后续查找和重试带原值。读接口可带此头以明确排除新运行。

| 方法与路径 | 响应及 S0 状态 |
|---|---|
| GET `/health` | 200，公开聚合字段 `channel`、`channel_available`、`capacity:{jobs,used}`、`queued`。已运行 |
| POST `/v1/reviews` | 新请求 202，状态快照 QUEUED。同 ID 同内容返回 200 和原快照当前值。已运行 |
| GET `/v1/reviews/by-request/{request_id}` | 200，按当前设备身份给出原 job 状态快照。已运行 |
| GET `/v1/reviews/{job_id}` | 200，状态快照。已运行 |
| GET `/v1/reviews/{job_id}/result` | 完成后 200，可重复取回。不可用 409，已 ACK 释放正文后 410。S0 已运行 200/409 |
| POST `/v1/reviews/{job_id}/ack` | JSON `{"reply_sha256":"…","reply_size_bytes":123}`；验证归档后显式 ACK。同 hash/size 重复 ACK 返回 200 快照，含 `acked:true`。释放正文时保留本运行幂等墓碑。S0 501 |
| POST `/v1/reviews/{job_id}/cancel` | 无需请求体。排队时可取消，执行中仅当原子确认发送尚未开始才可取消。已发送/未知须对账，返回 UNCERTAIN 快照。终态重复调用返回当前快照。S0 501 |
| GET `/v1/queue` | 本地管理员 200，`{active: snapshot|null, queued: snapshot[]}`，FIFO 顺序。S0 403 |
| POST `/v1/manual/claim` | 本地管理员，无请求体，只领取队首且已完成检查的 WAITING_REVIEW 任务；200，`{job: snapshot, claim_id, brief}`。暂无可领取任务为 409。S0 403 |
| POST `/v1/manual/state` | 本地管理员，`{job_id, dispatch_id, claim_id, action}`，action 为 `submitted`、`uncertain` 或 `confirm_not_sent`，成功 200 快照。S0 403 |
| POST `/v1/manual/result` | 本地管理员，`{job_id, dispatch_id, claim_id, raw_reply, complete:true}`，录入完整回复并完成对账，成功 200 快照。可带 `acceptance`，须通过独立证据和当前 SHA 校验。S0 403 |

状态快照包括 `job_id`、`dispatch_id`、`accepted_seq`、`request_id`、`source_task_id`、`project`、`step_id`、`round`、`correlation_id`、`reviewed_repository`、`base_sha`、`reviewed_commit`、`request_sha256`、`state`、`send_phase`、`error_code`、`result_available`、`acked`、`acceptance`。可选关联字段缺省时为 null。`accepted_seq` 是本次运行的全局接受序，从 1 起。

结果继承快照，并含 `raw_reply`（JSON 字符串）、`reply_sha256`（原始 UTF-8 字节摘要）、`reply_size_bytes`（原始字节数）和 `provenance`（S0 为 `mock`，后续人工为 `manual`）。以解码 JSON 后重新编码 UTF-8 的字节为准，保留 CRLF、BOM 字符和尾部空白。S0 单份回复上限 256 KiB，拒绝超额，不静默截断。调用方先写入原 IDE/AIEO 记录并回读核对 hash/size，再显式 ACK。采集来源随结果透出。人工确认完整和 hash 相符只说明当前录入字节可校验。

`acceptance` 与执行状态独立，普通咨询和 mock 始终为 null。正式结论为 `{verdict, reviewed_repository, reviewed_commit, evidence_pointer}`，verdict 为 PASS、REJECT 或 BLOCKED，evidence_pointer 为绑定本步骤、本轮、完整 SHA 的 AIEO GitPointer v1.0。无独立证据不可产生正式通过，换 commit 必须重新核验。

## FIFO 与执行器

- 全局 FIFO 按原子接受序，去重、确认 run_id 及入队在同一临界区。只有一槽。一条新请求在队尾。同运行最多 64 条记录（含最终墓碑），用满显式拒收。同一记录始终可按原 ID 幂等查询。运行标识改变后，旧 Job/ACK/去重记录均不可依赖。
- 状态正常线为 QUEUED → CHECKING → RUNNING → COMPLETED。人工渠道从 CHECKING → WAITING_REVIEW，领取后仍独占槽，claim_id 严格绑定 job/dispatch，提交确认后进入 RUNNING。领取失联、发送结果不明、发送后回复无法回收或已发任务取消，进入 UNCERTAIN 并占槽。
- `send_phase` 是 NOT_SENT、UNKNOWN 或 SENT。只有可靠证据才能确认未发送。UNCERTAIN 时停止启动后继任务，人工明确未发送后转 CANCELLED 或收齐原回复后转 COMPLETED，随后释放。重复领取或过期 claim 不能变更别的任务。普通取消不撤回外部消息。
- 无外部发送时，材料缺失、账号/额度/权限不可用等是 BLOCKED；明确执行失败为 FAILED。可安全终止的 BLOCKED/FAILED/CANCELLED 释放槽。阻塞解除后的新审查由调用方用新 request_id 入队。已发或可能已发时，先对账或补取原回复。服务端无自动重派；客户端仅在原运行可确认、原 ID/摘要可核对、外部发送无重复风险时做有限恢复。丢响应优先原 ID 查询，原记录不可查或换主机时暂停自动提交。确认安全后，由操作者授权开始新请求。
- 执行器接口见 [provider.py](../arg/server/provider.py)。单执行线程调用 `execute(Execution(job_id, dispatch_id, request), mark_send) -> Outcome`。输入为独立请求副本。执行器在外部发送可能开始前同步标 UNKNOWN，确认送达标 SENT，确认从未发送的失败以 NOT_SENT 返回且此前无未知里程碑。里程碑不可降级。只有一次 Outcome；成功为 COMPLETED、原始 UTF-8 bytes、无错误码。失败为 BLOCKED/FAILED/UNCERTAIN、无正文及稳定错误码。原始异常不得出现在 API。调用方可在 provider 执行时查 health/status。人工接口使用同一状态机，外部网页由操作者自行操作。
- S1 提供独立注入的 `material_check(request) -> str | None`，返回阻塞原因码或 None，运行在 CHECKING，不能持状态锁做外部 IO。S3 实现 `arg/materials/` 中的检查与输出简报，S4 在启动入口装配。检查通过只代表材料门禁有证据。

## 错误与客户端动作

| HTTP | 稳定码及含义 |
|---|---|
| 400 | INVALID_REQUEST、RUN_ID_REQUIRED。修正输入 |
| 401 / 403 | UNAUTHENTICATED / FORBIDDEN。检查凭证或管理面权限 |
| 404 | NOT_FOUND。查询原运行和原身份，对账后才能另行提交 |
| 409 | RUN_MISMATCH、IDEMPOTENCY_CONFLICT、RESULT_NOT_AVAILABLE、ACK_MISMATCH、MANUAL_CONFLICT。运行不符时停止重放 |
| 410 | RESULT_RELEASED。仅可查终态和幂等身份 |
| 413 / 415 | BODY_TOO_LARGE、BRIEF_TOO_LARGE / UNSUPPORTED_MEDIA_TYPE |
| 429 | CAPACITY_FULL。原 ID 重试仍可对账，新请求明确未接受 |
| 501 / 503 | NOT_IMPLEMENTED / UNAVAILABLE。后者表示本进程处于停止接单等不可接入状态 |
| 500 | INTERNAL_ERROR。意外服务错误，提交方按未知接收状态先对账 |

作业错误放在快照 `error_code`。S0 用 MATERIAL_CHECK_UNAVAILABLE、PROVIDER_ERROR、PROVIDER_UNAVAILABLE、REPLY_INVALID、SEND_UNCONFIRMED。S3 增补 MATERIAL_INVALID、MATERIAL_NOT_VERIFIED、MATERIAL_FORBIDDEN、MATERIAL_UNREADABLE、MATERIAL_INTEGRITY_ERROR、MATERIAL_RETRY_EXHAUSTED 和 BRIEF_TOO_LARGE，均禁止退回 HEAD 或跳过核验。停机统计未完成/未 ACK 数量。退出、崩溃、重启或换主机会丢失内存状态。
