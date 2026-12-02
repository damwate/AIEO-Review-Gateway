# AIEO Review Gateway

ARG 在单进程内串行调度短审查请求。S0 提供回环地址上的离线 mock，开发端可以经 HTTP 提交、按请求 ID 对账、查询状态并取回完整回复。

## 运行 S0

需要 Python 3.11+，运行与测试使用标准库，无第三方依赖。默认绑定 `127.0.0.1:8765`。下面第一组命令由临时端口启动真实 HTTP 进程，验证后退出。

```sh
python3 -m unittest discover -s tests -v
python3 tests/smoke_http.py
```

手动启动（Linux shell）

```sh
export ARG_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
python3 -m arg --port 8765
```

另一个终端可用 `curl --noproxy '*' http://127.0.0.1:8765/health` 检查监听。完整 HTTP 调用见 [smoke_http.py](tests/smoke_http.py)，请求样例见 [short-request.json](tests/fixtures/short-request.json)。Ctrl+C 停止，控制台显示未完成和未 ACK 数量。S0 的 WSGI 入口仅供本机开发验证。Windows/Tailscale 接入使用 S4 的运行入口。

- [API、队列、执行器和异常契约](docs/contract-v1.md)
- [AIEO 规范与工具核对](docs/aieo-alignment.md)
- [S1–S6 开发任务卡](docs/task-cards.md)
- [S0 验收记录](docs/s0-delivery.md)
