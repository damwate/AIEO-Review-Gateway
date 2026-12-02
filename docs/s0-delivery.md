# ARG S0 验收报告

## 交付基线

- 目标仓库 [damwate/AIEO-Review-Gateway](https://github.com/damwate/AIEO-Review-Gateway)。开始时远端公开可读，`git ls-remote origin` 无 refs。本地独立分支 `arg/s0`，初始提交无 parent。交接时取 `git rev-parse HEAD` 完整值，与独立交付报告及 Git bundle 核对。
- AIEO 基准 `d73bff436ca8ab21a30d835267cdf7643cc79d8d`。核验当前 main 与附录 8 个 blob，详见 [核对记录](aieo-alignment.md)。原 AIEO 文件与流程未修改。
- 技术选型为 Python 3.11+、WSGI 开发入口、标准库 unittest、线程内存 FIFO 单执行槽。217 实测 Python 3.12.3、Linux x86_64。零第三方依赖，适合离线 S0。请求 JSON 上限 16 KiB、运行记录上限 64、单份回复上限 256 KiB。默认 127.0.0.1:8765。S4 接续可支持的 Windows 服务入口及网络管理面。

## 实测

| 命令 | 结果 |
|---|---|
| `python3 -m unittest discover -s tests -v` | PASS，8/8。六路提交按接受序单槽串行，同运行幂等、原 ID 查找、身份隔离、旧运行拒收、未知发送占槽、短文边界、正式材料检查缺失时 BLOCKED |
| `python3 tests/smoke_http.py` | PASS。启动 `python3 -m arg --port 0`，经真实回环 HTTP 获取 health、验证旧运行拒收，按原 ID 提交/对账/查状态/取回 53 字节 UTF-8 mock 回复，核对完整字节、身份和 SHA-256 |
| `git diff --cached --check` | PASS，检查首提交的全量暂存内容 |

单独启动命令见 [README](../README.md)。测试进程为临时进程。完整 P0 参照 v0.8 的 T01–T13，由任务卡分阶段推进。

## 状态与后续

| 门禁 | 状态与证据范围 |
|---|---|
| CORE_READY | PASS，限 Linux S0 参考测试和 mock 闭环。ACK/取消、正式材料门禁完整实现、CLI 和 M2 实战均由后续阶段验收 |
| WINDOWS_ACCEPTED | NOT_RUN。S4 提供可复制 PowerShell 操作和 Tailscale 说明。S5 在两台 Windows 上分别启动、配置原 IDE、检查 HTTPS，切换主机并从原会话完成 R4；补测睡眠、代理变化及访问隔离 |
| MANUAL_READY | NOT_RUN。S5 使用 S4 人工入口，按领取、人工提交、完整回填、核验字节与 IDE 归档流程实测，覆盖发送不明确后的对账 |
| AUTOMATED_REVIEW | NOT_IMPLEMENTED |
| 真实私库材料与独立验收 | NOT_RUN。S5 用经授权的仓库、指定材料 SHA 和独立审查账号实测；按现行 AIEO 取证 |

顺序为 S1/S2 → S3 → S4 → S5 → S6。仅用户安排后启动后续工作。M1 默认，批准使用 M2 时可并行 S1 与 S2。文件所有权、依赖、命令及验收详见 [任务卡](task-cards.md)。
