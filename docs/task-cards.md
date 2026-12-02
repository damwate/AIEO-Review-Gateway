# ARG 后续任务卡

只在用户安排后启动。S0 的交付 commit 是各卡的首个可复现起点，完整 SHA 由交付报告给出。先运行 `git rev-parse HEAD` 并将完整基线写入原 AIEO task pack。下列分支名为建议名，登记后独立使用。每张卡交付分支、完整 HEAD、基线和完整 diff、逐条断言、命令与 PASS/FAIL/NOT_RUN、已知风险和未通过项。材料用固定 SHA 交给独立验收会话。

**执行顺序**　S1 与 S2 可并行。S1 的注入接口及 S2 的 transport 接口分别验收后进入 S3。S4 从 S1/S2/S3 验收通过的集成基线开始，只由 S4 接线和安装。再做 S5 → S6。M1 默认。用户启用 M2 时首次最多 S1 和 S2 两个隔离任务。同文件单写者，其他任务只读。公共 `arg/contracts.py`、`docs/contract-v1.md`、`tests/test_reference.py`、`tests/fixtures/` 由技术负责人管理。

## S1 核心补齐 · Zcode

- 分支 `task/arg-s1`。基线为 S0。只写 `arg/server/{core,api,provider}.py` 和 `tests/test_core_*.py`。
- 补 ACK/墓碑、容量、取消及原子状态机。服务端提供 S4 可调用的管理员领域操作 `queue_view`、`claim`、`manual_state`、`manual_result`，按冻结 HTTP 字段检查 job、dispatch、claim 和送达状态。材料注入 `material_check(request)`，不在持锁时执行；mock 保持 S0 默认行为。手动渠道绑定独占槽、领取后不确定时停止后继，取消不撤回。
- 验收 T01/T02/T06/T10。六路提交顺序稳定，复核并发 ACK/取消与发送边界，墓碑容量耗尽明确拒绝，旧运行和跨身份不能修改状态。进程退出和重启按契约对账。
- 运行 `python -m unittest discover -s tests -p "test_core_*.py" -v`、S0 参考测试。风险是 check、发送里程碑与取消竞态。涉及契约变化先向技术负责人裁定。范围止于内存核心。

## S2 通用客户端 · Zcode 或 CodeBuddy

- 分支 `task/arg-s2`。以 S0 fixture/HTTP mock 联调。只写 `arg/client/`、`tests/test_client_*.py`、`docs/client.md`。预留 `arg.client.transport` 的可注入 HTTP 传输，S3 通过注入替换。默认标准库、目标超时和有限重试。
- CLI 命令 `health/submit/status/lookup/result/ask/ack`。每次重读配置，`--server` 覆盖；请求前读取 run_id，丢响应查询原 ID。未知运行、旧记录不可查或发送不明时停止重放。原回复 stdout/诊断 stderr，支持 JSON，归档验证后方可显式 ACK。
- 验收 T03/T04/T05/T09。两次独立进程 A/B，原模拟 IDE R1–R3 在 A、R4 在 B，新 ID 和原 task/correlation，校验新旧 run_id、UTF-8 字节/CRLF/BOM/尾部空白。ACK 先用冻结契约 fixture，S1 合入后校验实际 ACK。
- 运行 `python -m unittest discover -s tests -p "test_client_*.py" -v` 和 `python tests/smoke_http.py`。风险是配置切换和超时被误判为安全重发。范围止于通用 CLI/API，禁 outbox、MCP。

## S3 材料及网络 · Zcode 或 CodeBuddy

- 分支 `task/arg-s3`。依赖 S1 检查接口和 S2 transport 接口通过。只写 `arg/materials/`、`arg/network/`、`tests/test_materials_*.py`、`tests/test_network_*.py`、`docs/materials.md`。由 S4 在启动入口装配，S3 用注入 fixture 联调。
- 原 GitPointer v1.0、仓库白名单、路径和 SHA/manifest/证据严格校验，实际出站含信封及指针共 ≤1200B。引用 AIEO 原工具，IDE/独立审查负责读取证据。对 localhost 和获准 Tailscale 目的地绕过外网代理，保留 TLS。无 ARG 自有 GitHub 请求时，只实现诊断引用和错误映射。
- 验收 T07/T08/T09/T13。覆盖 1199/1200/1201B，非 HEAD 固定 SHA、坏路径、401/403/404/429、超时、部分读取、hash/size 错误，全部无正式 PASS。网络 fixture 覆盖代理变化及有限恢复。原工具的授权入口由 S5 实验。
- 运行 `python -m unittest discover -s tests -p "test_materials_*.py" -v` 和 `python -m unittest discover -s tests -p "test_network_*.py" -v`。风险是将调用方声明当独立证据。范围止于校验/适配，不复制工具、无下载平台。

## S4 人工入口及安装 · CodeBuddy 或 Zcode

- 分支 `task/arg-s4`。依赖 S1 状态机、S2 CLI、S3 适配。只写 `arg/manual/`、`arg/__main__.py`、`scripts/windows/`、`tests/test_manual_*.py`、`docs/windows.md`、直接关联的依赖锁及配置示例。S1 核心和 v1 契约只读。
- 采用单进程单 worker 的可支持服务入口，替换 S0 开发用 transport，并保留 smoke 使用的离线 mock 启动语义。提供独立仅本地管理监听与凭证、领取/确认/回填页面、默认回环、设备 token 映射与撤销、Host/Origin、CSRF/XSS 和资源边界。独立用户级安装目录/venv，预检、启停、状态、升级/回退、可选登录自启，进程身份不明时拒绝操作。
- 验收 T03/T10/T11/T12 的实现与模拟。普通 token 即使经 loopback Serve 转发也无管理权限。错误 claim 或发送未知不可释放。Windows 脚本覆盖中文/空格、端口冲突和独立进程标识。Tailscale Serve 真机在 S5。
- 运行 `python -m unittest discover -s tests -p "test_manual_*.py" -v`、`python tests/smoke_http.py` 及 `docs/windows.md` 中随脚本交付的 PowerShell 预检命令。风险是将回环来源当授权。仅人工网页操作，禁改浏览器、代理、VPN、系统策略及其他应用。

## S5 联调与真机 · Windows 上低成本 AI 和用户

- 分支 `task/arg-s5`。依赖 S1–S4 验收通过且用户授权使用两台 Windows、现有 tailnet 和指定材料。仅写 `docs/acceptance/`、`tests/integration/`。缺陷回原所有者处理。
- 运行 `python -m unittest discover -s tests -v`、`python tests/smoke_http.py`、S4 文档安装/启停命令及 S2 文档 CLI。记录两台 Windows 版本、实测私网 HTTPS 和本地直连、旧主机停止接单和退出、新主机启动、原 IDE 配置切换及 R4 成功。再跑代理变化、睡眠/断网、送达未知对账、经授权私库和真实人工审查，验证原始回复归档。
- 验收 T03/T05/T06/T07/T08/T10/T11/T12/T13。以 T01–T13 矩阵列覆盖、环境和断言。未具备权限/设备的项标 NOT_RUN。风险是把 Tailscale 连通误当旧任务清空，或把 mock 证据填入人工验收。

## S6 有限终审 · Codex

- 分支 `task/arg-s6`。依赖 S5 固定 HEAD 和 T01–T13 完整证据。只写 `docs/acceptance/s6-review.md`，修复回原责任卡，契约裁定由技术负责人记录。
- 核对当前完整 diff、独立六查、SHA 绑定、单槽、身份/授权、重放及 ACK、原始字节和未关闭问题。运行 `git diff --check <baseline>..<head>`、`python -m unittest discover -s tests -v`、`python tests/smoke_http.py`，其余仅对高风险缺口复跑。
- 分别报告 CORE_READY、WINDOWS_ACCEPTED、MANUAL_READY、AUTOMATED_REVIEW。缺证据即 BLOCKED 或 NOT_RUN，合并/发布须用户拍板。风险是把 S0 参考通过误当 MVP。
