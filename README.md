# Yakit-Trae 流量转发审计工具

将 [Yakit](https://yaklang.com/) MITM 拦截到的 HTTP 流量实时推送到本地 Flask 服务，自动保存为 Markdown 文件，供 [Trae](https://www.trae.ai/) 或其他工具审计分析。

## 项目结构

```
.
├── yakit_forward_server.py   # Flask 接收服务端
├── auto_push_flow.yak        # Yakit MITM 热加载脚本
├── start_env.bat             # Windows 一键启动脚本
├── requirements.txt          # Python 依赖
├── traffic_records/          # 流量保存目录（运行时自动生成，已加入 .gitignore）
└── README.md                 # 本文件
```

## 快速开始

### 1. 安装依赖

```bash
python -m pip install -r requirements.txt
```

### 2. 启动接收服务

Windows 用户可直接双击 `start_env.bat`，或在命令行执行：

```bash
python yakit_forward_server.py
```

服务默认监听 `http://127.0.0.1:8088`，流量会保存在 `./traffic_records/` 目录下。

### 3. 配置 Yakit

1. 打开 Yakit → MITM 劫持
2. 开启 **热加载 (Hijack)**
3. 将 `auto_push_flow.yak` 的内容粘贴到热加载编辑器中
4. 开始劫持，流量会自动推送到本地服务

## 环境变量配置

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `YAKIT_FLOW_PORT` | `8088` | 服务监听端口 |
| `YAKIT_FLOW_DIR` | `./traffic_records` | 流量保存目录 |
| `YAKIT_FLOW_TOKEN` | *(空)* | Bearer Token，设置后 Yakit 脚本需同步配置 |
| `YAKIT_FLOW_MAX_SIZE` | `2097152` | 最大响应体解析大小（字节），默认 2MB |

### 使用示例

```bash
# PowerShell
$env:YAKIT_FLOW_PORT = "9090"
$env:YAKIT_FLOW_TOKEN = "my-secret-token"
python yakit_forward_server.py
```

```bash
# Bash / Linux
export YAKIT_FLOW_PORT=9090
export YAKIT_FLOW_TOKEN=my-secret-token
python yakit_forward_server.py
```

> 若启用了 `YAKIT_FLOW_TOKEN`，请同步修改 `auto_push_flow.yak` 中 `YOUR_TOKEN_HERE` 处的注释代码。

## API 接口

| 接口 | 方法 | 说明 |
|------|------|------|
| `/health` | GET | 健康检查 |
| `/push_flow` | POST | 接收 Yakit 推送的流量 |

### POST /push_flow

请求体（JSON）：

```json
{
  "url": "https://example.com/api/user",
  "method": "POST",
  "request": "base64(...)",
  "response": "base64(...)"
}
```

## 特性

- ✅ 自动忽略静态资源（`.js`、`.css`、`.png` 等）
- ✅ Base64 解码 HTTP 原始请求/响应
- ✅ 响应体超大时自动截断，避免内存和磁盘占用过大
- ✅ 文件名自动去重、去特殊字符
- ✅ 支持可选的 Bearer Token 认证
- ✅ 纯本地运行，不依赖外部服务

## 授权协议

MIT License
