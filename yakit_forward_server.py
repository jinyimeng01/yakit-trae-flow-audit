"""
Yakit MITM 流量接收服务
接收 Yakit 推送的 HTTP 流量（Base64 编码的原始 HTTP 请求/响应），解码后保存为 Markdown 文件供 Trae 审计。

启动方式: python yakit_forward_server.py
依赖安装: python -m pip install -r requirements.txt

环境变量:
  - YAKIT_FLOW_PORT     监听端口 (默认: 8088)
  - YAKIT_FLOW_DIR      流量保存目录 (默认: ./traffic_records)
  - YAKIT_FLOW_TOKEN    可选的 Bearer Token 认证，为空则不校验
  - YAKIT_FLOW_MAX_SIZE 最大响应体解析大小，单位 bytes (默认: 2097152 = 2MB)

接收接口: POST http://127.0.0.1:8088/push_flow
请求体(JSON):
  - url: string
  - method: string
  - request: base64(raw http request bytes)
  - response: base64(raw http response bytes) (可为空)
"""

import base64
import hashlib
import json
import logging
import os
import re
import time
from urllib.parse import urlparse

from flask import Flask, request, jsonify

app = Flask(__name__)

# ---------------------------------------------------------------------------
# 配置（优先读取环境变量，否则使用默认值）
# ---------------------------------------------------------------------------
PORT = int(os.getenv("YAKIT_FLOW_PORT", "8088"))
SAVE_DIR = os.path.abspath(os.getenv("YAKIT_FLOW_DIR", os.path.join(os.path.dirname(__file__), "traffic_records")))
AUTH_TOKEN = os.getenv("YAKIT_FLOW_TOKEN", "").strip()
MAX_RESPONSE_SIZE = int(os.getenv("YAKIT_FLOW_MAX_SIZE", str(2 * 1024 * 1024)))

STATIC_SUFFIXES = {
    ".js", ".css", ".png", ".jpg", ".jpeg", ".gif",
    ".svg", ".woff", ".woff2", ".ttf", ".ico", ".mp4", ".webp",
}

os.makedirs(SAVE_DIR, exist_ok=True)

# ---------------------------------------------------------------------------
# 日志
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("yakit-flow")

# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------

def _check_auth() -> bool:
    """如果配置了 TOKEN，则校验请求头中的 Bearer Token。"""
    if not AUTH_TOKEN:
        return True
    header = request.headers.get("Authorization", "")
    if header.startswith("Bearer "):
        return header[7:] == AUTH_TOKEN
    return False


def clean_raw(text: str) -> str:
    text = text.replace("\\r\\n", "\r\n")
    text = text.replace("\\n", "\n")
    text = text.replace("\\t", "\t")
    return text


def decode_raw(b64_str: str, max_size: int = 0) -> str:
    if not b64_str:
        return "(空)"
    try:
        raw_bytes = base64.b64decode(b64_str)
        if max_size and len(raw_bytes) > max_size:
            truncated = raw_bytes[:max_size].decode("utf-8", errors="replace")
            return truncated + f"\n\n... [截断，原始大小 {len(raw_bytes)} bytes]"
        return raw_bytes.decode("utf-8", errors="replace")
    except Exception as e:
        return f"(解码失败: {e})"


def normalize_http_text(text: str) -> str:
    if not text or text == "(空)" or text.startswith("(解码失败:"):
        return text

    stripped = text.strip()
    if len(stripped) >= 2 and stripped[0] == '"' and stripped[-1] == '"':
        try:
            loaded = json.loads(stripped)
            if isinstance(loaded, str):
                return loaded
        except Exception:
            pass

    return clean_raw(text)


def sanitize_filename(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", name)


def extract_status_code(raw_response: str) -> str:
    if not raw_response or raw_response == "(空)":
        return "N/A"
    match = re.match(r"HTTP/\S+\s+(\d{3})", raw_response)
    return match.group(1) if match else "N/A"


def extract_content_type(raw_response: str) -> str:
    if not raw_response:
        return ""
    match = re.search(r"Content-Type:\s*([^\r\n]+)", raw_response, re.IGNORECASE)
    return match.group(1).strip() if match else ""


def is_static_url(url: str) -> bool:
    parsed = urlparse(url)
    path = (parsed.path or "").lower()
    return any(path.endswith(s) for s in STATIC_SUFFIXES)


# ---------------------------------------------------------------------------
# 核心业务
# ---------------------------------------------------------------------------

def save_flow(flow_data: dict) -> str:
    url = str(flow_data.get("url", "") or "")
    method = str(flow_data.get("method", "UNKNOWN") or "UNKNOWN").upper()

    raw_request = normalize_http_text(decode_raw(str(flow_data.get("request", "") or "")))
    raw_response = normalize_http_text(
        decode_raw(str(flow_data.get("response", "") or ""), max_size=MAX_RESPONSE_SIZE)
    )

    status_code = extract_status_code(raw_response)
    content_type = extract_content_type(raw_response)
    parsed_url = urlparse(url)
    domain = sanitize_filename(parsed_url.netloc or "unknown")
    path_short = sanitize_filename((parsed_url.path or "").strip("/").replace("/", "_")[:40] or "root")

    timestamp = time.strftime("%Y%m%d_%H%M%S")
    url_hash = hashlib.md5(url.encode("utf-8", errors="replace")).hexdigest()[:6]
    filename = f"{timestamp}_{method}_{domain}_{path_short}_{url_hash}.md"
    filepath = os.path.join(SAVE_DIR, filename)

    now_str = time.strftime("%Y-%m-%d %H:%M:%S")

    md = f"""# {method} {url}

**Meta**
- Method: `{method}`
- Status: `{status_code}`
- Domain: `{domain}`
- Content-Type: `{content_type or 'N/A'}`
- 时间: `{now_str}`

## Raw Request
```http
{raw_request}
```

## Raw Response
```http
{raw_response}
```
"""

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(md)

    return filename


# ---------------------------------------------------------------------------
# HTTP 路由
# ---------------------------------------------------------------------------

@app.route("/push_flow", methods=["POST"])
def push_flow():
    if not _check_auth():
        logger.warning("收到未认证的推送请求: %s", request.remote_addr)
        return jsonify({"status": "error", "msg": "Unauthorized"}), 401

    flow_data = request.get_json(silent=True)
    if not isinstance(flow_data, dict):
        return jsonify({"status": "error", "msg": "Invalid JSON"}), 400

    url = str(flow_data.get("url", "") or "")
    if url and is_static_url(url):
        return jsonify({"status": "success", "msg": "ignored_static"}), 200

    filename = save_flow(flow_data)
    logger.info("已保存流量: %s (%s %s)", filename, flow_data.get("method", "?"), url[:80])
    return jsonify({"status": "success", "file": filename}), 200


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "running",
        "save_dir": SAVE_DIR,
        "auth_enabled": bool(AUTH_TOKEN),
    }), 200


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logger.info("[*] Yakit-Trae 流量接收服务启动中...")
    logger.info("[*] 监听地址: http://127.0.0.1:%s", PORT)
    logger.info("[*] 流量保存目录: %s", SAVE_DIR)
    if AUTH_TOKEN:
        logger.info("[*] 认证已启用 (Bearer Token)")
    else:
        logger.info("[!] 未配置 YAKIT_FLOW_TOKEN，接收接口无需认证")
    app.run(host="127.0.0.1", port=PORT, debug=False)
