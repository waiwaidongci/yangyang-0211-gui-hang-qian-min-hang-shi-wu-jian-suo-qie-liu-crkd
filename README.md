# 归航签 · 民航失物检索与切流

云途机场到港服务台从各航站区同步遗失行李事件。客服使用可用的区域副本查找公开特征，保管处可以在副本落后期间即时限制展示。

## 快速启动

```sh
python3 -m app demo
python3 -m app --database ./data/service.sqlite3 seed
python3 -m app --database ./data/service.sqlite3 call find-luggage --body '{"area": "T2", "at": 101, "query": "blue backpack"}'
python3 -m unittest -v
```

Demo 使用临时数据库，逐步打印 JSON 请求决策。`seed` 只安装一次开班样例。日常值班动作、异常状态和恢复办法见 [业务手册](docs/business-workflow.md) 与 [决策说明](docs/decision-explanations.md)。双签寻物单的配对、原号重试与对账规则见 [寻物单说明](docs/finding-tickets.md)。

```sh
docker compose up -d --build --wait
curl http://127.0.0.1:19730/health
docker compose logs --tail 30
docker compose down
```

服务需要 Python 3.11.2，无外部依赖。直接运行 `python3 -m app api` 时，HTTP 默认绑定 8000。SQLite 数据默认保存在 `data/service.sqlite3`，可用 `SERVICE_DATABASE` 指定文件。Docker 使用持久卷。开发环境的管理员、操作员、只读账户分别为 `admin`、`operator`、`viewer`，对应密码为 `admin-demo`、`operator-demo`、`viewer-demo`。通过 `POST /session` 获取令牌，以 `GET /commands` 查询当前角色可用动作，然后向 `POST /commands/<动作名>` 发送 JSON。参见 [HTTP 文档](docs/http.md)。部署时通过 `SERVICE_SECRET` 与 `SERVICE_PASSWORD_*` 提供独立凭据。

## 目录结构

```text
app.py              CLI、HTTP 和后台进程入口
runtime/            认证、命令调用、事务、HTTP 网关及读写服务
│  └─ schema.sql    幂等键、审计记录和迁移标识
domain/             业务命令、状态和决策
│  ├─ schema.sql    核心业务表
│  ├─ migrations/  其他业务模块的关系表和约束
│  ├─ fields.py     命令字段解析
│  ├─ commands.py   角色与命令注册
│  ├─ seed.py       开班样例写入与运行剧本
│  ├─ sources.py  站区与副本台账
│  ├─ ledger.py  机坪事件与水位
│  ├─ routing.py  切流决策与预警
│  ├─ holds.py  保管处展示遮罩
│  ├─ finding.py  寻物命中与审查
│  ├─ tickets.py  双签寻物单与在架对账
fixtures/           开班记录和逐步演示请求
tests/              各模块业务规则和持久化回归测试
docs/               界面契约、业务运维及恢复说明
data/               运行时创建，存放 SQLite 和 WAL 文件
Dockerfile          固定版本且零安装步骤的 Python 镜像
docker-compose.yml  API、网关、后台任务、存储快照及审计
pyproject.toml      项目元数据与测试发现设置
requirements.txt    项目依赖说明
```

本项目使用 [MIT 许可](LICENSE)。
