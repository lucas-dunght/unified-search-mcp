# Hướng Dẫn Nhanh & Bảng Tra Cứu (`unified-search-mcp`)

Tài liệu tóm tắt tiếng Việt giúp bạn cài đặt, tra cứu nhanh lệnh `omni-search`, hiểu quy tắc định tuyến tiếng Việt/Anh và nắm các lớp bảo vệ API key trước khi đẩy code lên GitHub.

---

## 1. Mục lục bộ tài liệu đầy đủ (Diataxis)

| Tài liệu | Nhánh Diataxis | Nội dung chính |
| :--- | :--- | :--- |
| [Tutorial: Getting Started](tutorial-getting-started.md) | Tutorial | Cài đặt từ đầu tới lúc chạy tìm kiếm thật và gắn MCP vào AI client |
| [Setup & Multi-Client Guide](SETUP.md) | How-to (Cài đặt) | Cấu hình cho Claude Desktop, Claude Code, Antigravity, Cursor, Gemini CLI, Codex, Zed, Windows |
| [How to Operate & Audit](howto-operate-and-extend.md) | How-to (Vận hành) | Xoay vòng/hot-reload key, xem cooldown, ép provider/mode, quét bí mật, cài Agent Skill |
| [Reference: API, CLI & Config](reference-api-and-cli.md) | Reference | Toàn bộ tham số 3 MCP tools, 9 cờ CLI, Python API, biến môi trường, hằng số |
| [Architecture & Design](explanation-architecture.md) | Explanation | Kiến trúc phân lớp, thuật toán chấm điểm chống bắt nhầm, cơ chế SHA-256 & HTTP 204 |
| [Security Policy](../SECURITY.md) | Security | Quy trình bảo mật state file `0600`, làm sạch log và thu hồi key |

---

## 2. Cài đặt & kiểm thử trong 3 bước

### Bước 1: Tạo `.env` cục bộ (đã chặn bởi `.gitignore`)

```bash
cd unified-search-mcp
cp .env.example .env
chmod 600 .env
```

Điền key của bạn vào `.env` (mỗi dịch vụ hỗ trợ 1 tới nhiều key, ngăn cách bằng dấu phẩy `,`):

```bash
TAVILY_KEY_POOL=tvly-your-key-1-here,tvly-your-key-2-here
EXA_KEY_POOL=exa-your-key-1-here
LINKUP_KEY_POOL=linkup-your-key-1-here
```

### Bước 2: Cài đặt môi trường ảo `.venv`

- macOS / Linux:

  ```bash
  chmod +x scripts/install.sh
  ./scripts/install.sh
  ```

- Windows PowerShell:

  ```powershell
  .\scripts\install.ps1
  ```

### Bước 3: Kiểm tra không tốn credit API

```bash
.venv/bin/omni-search --self-test --json
.venv/bin/omni-search --status
.venv/bin/omni-search -q "quy định đóng BHXH cho công ty" --dry-run --json
```

---

## 3. Bảng tra cứu nhanh MCP Tools & CLI

### 3 MCP Tools (`unified-search-mcp`)

| Tool | Tham số chính | Chức năng |
| :--- | :--- | :--- |
| `web_search` | `query`, `num_results=5` (tối đa `15`), `provider="auto"`, `mode="auto"` | Tìm kiếm đa tín hiệu, tự xoay vòng key và failover giữa Tavily, Exa, Linkup |
| `web_extract` | `url` | Trích xuất nội dung trang web qua Tavily Extract, fallback Exa Contents (rút gọn ở `25.000` ký tự) |
| `pool_status` | không có tham số | Xem số lượng key đã che (`tvly...abcd`), con trỏ Round-Robin kế tiếp và thời gian cooldown |

### Các lệnh `omni-search` hay dùng

```bash
# Tra cứu nhanh (1-3 nguồn)
.venv/bin/omni-search -q "Giá cà phê hôm nay mới nhất" --profile quick

# Nghiên cứu sâu dạng JSON (8-10 nguồn + phát hiện mâu thuẫn số liệu)
.venv/bin/omni-search -q "Phân tích chuyên sâu thị trường SaaS" --profile deep --json

# Chế độ Hybrid (chạy song song 2 công cụ đầu bảng và gộp URL trùng)
.venv/bin/omni-search -q "So sánh PostgreSQL và MySQL" --mode hybrid

# Trích xuất nội dung từ URL trực tiếp
.venv/bin/omni-search -q "https://example.com/docs"
```

### Ma trận định tuyến tự động (`QueryRouter`)

| Nhóm truy vấn | Thứ tự ưu tiên | Quy tắc nổi bật |
| :--- | :--- | :--- |
| Pháp lý, Thuế, BHXH VN (`luật`, `nghị định`, `bhxh`, `thuế`...) | `Tavily -> Linkup -> Exa` | Trọng số cao nhất (`x4.0`); tự động đặt điểm `company = 0` để tránh bắt nhầm khi câu hỏi có từ `"công ty"` |
| Thời sự, giá cả hôm nay (`hôm nay`, `giá vàng`, `tỷ giá`...) | `Tavily -> Linkup -> Exa` | Câu hỏi tiếng Việt dùng `topic="general"` để phủ trang tin trong nước tốt hơn |
| Học thuật (`arxiv`, `research paper`, `sota`...) | `Exa -> Linkup -> Tavily` | Bật `category="research paper"` |
| Lập trình & GitHub (`python`, `sdk`, `traceback`, `github`...) | `Exa -> Tavily -> Linkup` | Chỉ bật `category="github"` khi truy vấn tìm repo GitHub rõ ràng |
| Startup & thị trường (`startup`, `gọi vốn`, `competitors`...) | `Exa -> Linkup -> Tavily` | Bỏ khóa `category="company"` với truy vấn có dấu tiếng Việt để giữ báo cáo trong nước |
| Phân tích tổng hợp sâu (`deep dive`, `tổng hợp chi tiết`...) | `Linkup -> Exa -> Tavily` | Dùng `outputType="sourcedAnswer"` kèm danh sách nguồn trích dẫn |

---

## 4. Cơ chế bảo vệ API Key khi dùng GitHub

1. **Thứ tự ưu tiên nạp biến môi trường:** `Process ENV` > `UNIFIED_SEARCH_ENV_FILE` > `./.env` > `~/.mcp_env` (có thể tắt `~/.mcp_env` bằng `UNIFIED_SEARCH_DISABLE_HOME_ENV=1`).
2. **Chặn file nhạy cảm qua `.gitignore`:** Các file `.env`, `.env.*` (trừ `.env.example`), `.mcp_env` và `*search_pool_state*.json` đều không được Git theo dõi.
3. **Không lưu raw key xuống đĩa:** File state `$TMPDIR/unified_search_pool_state.json` (quyền `0600`) chỉ lưu digest `sha256(key)[:16]` cho cooldown và key đã che (`provider:tvly...abcd`) cho thống kê.
4. **Che bí mật trong log/lỗi:** `scrub_secrets()` tự động xóa key và chuỗi `tvly-*` trước khi ghi log `stderr` hoặc trả thông báo lỗi.
5. **Kiểm tra trước khi commit/push:**

   ```bash
   python3 scripts/audit_secrets.py
   python3 scripts/audit_secrets.py --check-git-history
   ```
