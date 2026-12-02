# Mai - Chatbot Tư Vấn và Đặt Giao Hàng Trực Tuyến

Ứng dụng chatbot tư vấn, báo giá, tạo đơn và theo dõi giao hàng trực tuyến giao diện **Mobile-First (PWA)**, tích hợp trí tuệ nhân tạo (Google Gemini) cùng hệ thống State Machine và Function Calling xử lý hội thoại đa vòng (multi-turn).

---

## 🚀 Tính Năng Chính

- **Trợ lý ảo "Mai"**: Giọng điệu thân thiện, lịch sự, xưng em/mình và gọi khách là anh/chị, tự nhiên, chuẩn mực tiếng Việt.
- **Hỏi đáp dịch vụ (FAQ)**: 20 câu hỏi thường gặp về cước phí, thời gian, đổi trả, bồi thường, COD, hàng dễ vỡ,... So khớp mượt mà với RapidFuzz và tự động diễn đạt lại bằng LLM.
- **Báo giá & Tính cước tự động**: Bảng giá chuẩn (`bang_phi.json`) hỗ trợ nội thành, ngoại thành, liên tỉnh, phụ phí cân nặng, bảo hiểm và thu hộ COD.
- **Quy trình đặt đơn thông minh (State Machine)**:
  - `IDLE` ➔ `THU_THAP_THONG_TIN` ➔ `BAO_GIA` ➔ `XAC_NHAN` ➔ `THANH_TOAN` ➔ `HOAN_TAT`.
  - Tự động trích xuất nhiều thông tin trong 1 câu (nơi lấy, nơi giao, cân nặng, SĐT, loại hàng).
  - Chỉ hỏi thông tin còn thiếu, không hỏi dồn.
- **Thanh toán MOCK trong khung chat**:
  - Tiền mặt cho shipper (COD).
  - Chuyển khoản VietQR hiển thị mã QR thật/mock kèm nội dung chuyển khoản tự động và nút "Tôi đã chuyển khoản".
  - Ví điện tử giả lập (Momo, ZaloPay).
- **Tra cứu, Hủy đơn & Khiếu nại**:
  - Tra cứu theo mã vận đơn (`GH-YYMMDD-XXXX`) hoặc số điện thoại người nhận.
  - Thẻ timeline hành trình trực quan.
  - Chỉ cho phép hủy khi đơn chưa được shipper lấy, luôn yêu cầu xác nhận rõ ràng trước khi hủy.
  - Tự động phát hiện khi khách bực bội để xin lỗi và tạo ticket chuyển nhân viên hỗ trợ.
- **Giao diện Mobile-First & PWA**:
  - Tối ưu cho màn hình 360px - 430px (iPhone, Pixel, Galaxy).
  - Hỗ trợ cài đặt lên màn hình chính qua PWA (Service Worker + Web Manifest).
  - Tích hợp Dark Mode, thẻ tương tác thông minh (Card), Bottom Sheet chọn nhanh địa chỉ.
  - Đảm bảo chuẩn tiếp cận: touch targets tối thiểu 44px, cỡ chữ tối thiểu 16px tránh iOS auto-zoom.
- **Bảo Mật & Quản Trị**:
  - Rate limiting theo IP và session.
  - Chống prompt injection và rò rỉ mã nguồn/chỉ thị hệ thống.
  - Không lưu thông tin nhạy cảm, số điện thoại được che mờ `090****567`.
  - Cổng quản trị Admin Portal (`/admin`) bảo vệ bằng mật khẩu HTTP Basic Auth.

---

## 🛠️ Công Nghệ Sử Dụng

| Tầng | Công nghệ |
|---|---|
| **Backend** | Python 3.11+, FastAPI, SQLAlchemy (Async), SQLite (`aiosqlite`) |
| **Frontend** | React 18, Vite, Tailwind CSS, Lucide React, PWA |
| **NLP & LLM** | Google Gemini API (`google-genai`), RapidFuzz token matching |
| **Đóng gói** | Dockerfile multi-stage, docker-compose |

---

## 📦 Hướng Dẫn Cài Đặt & Chạy

### Chạy nhanh trên Windows

Nhấp đúp vào file `CHAY.bat` ở thư mục dự án. File sẽ tự động kiểm tra môi trường, giải phóng cổng nếu bị kẹt, khởi động máy chủ và tự mở trang chat tại [http://127.0.0.1:8000](http://127.0.0.1:8000). Giữ cửa sổ máy chủ mở khi sử dụng; đóng cửa sổ đó để dừng ứng dụng. Không cần cài Node.js rời (đã tích hợp sẵn) và không bắt buộc Gemini API key.

### Cách 1: Chạy trực tiếp bằng Python & Node.js

#### 1. Khởi tạo Backend:
```bash
# Tạo môi trường ảo
python -m venv .venv

# Kích hoạt môi trường (Windows PowerShell)
.\.venv\Scripts\Activate.ps1
# (Linux/macOS)
# source .venv/bin/activate

# Cài đặt thư viện
pip install -r requirements.txt

# Thiết lập biến môi trường (nếu có Gemini API Key)
cp .env.example .env
```

#### 2. Khởi tạo Frontend:
```bash
cd frontend
npm install
npm run build
cd ..
```

#### 3. Khởi chạy máy chủ:
```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```
- Mở ứng dụng chatbot: [http://localhost:8000](http://localhost:8000)
- Mở trang quản trị Admin: [http://localhost:8000/admin](http://localhost:8000/admin) *(Mật khẩu mặc định: `admin123`)*
- Tài liệu API Swagger: [http://localhost:8000/docs](http://localhost:8000/docs)

---

### Cách 2: Chạy bằng Docker Compose

```bash
# Khởi chạy toàn bộ hệ thống bằng 1 lệnh duy nhất
docker compose up -d --build
```

Kiểm tra trạng thái container:
```bash
docker compose ps
docker compose logs -f
```

---

## 🧪 Kết Quả Kiểm Thử (100% Passed)

Toàn bộ hệ thống đã được kiểm thử tự động với 37 test cases toàn diện:

```bash
pytest tests -v
```

### Thống Kê Chi Tiết:
- **Unit Tests Tools & State Machine**: 11/11 tests PASSED (`test_tools.py`, `test_order_state_machine.py`)
- **Bộ 40 Kịch bản Hội thoại (`conversations.yaml`)**:
  - Tổng số kịch bản: 40/40 PASSED (100%)
  - Tỉ lệ trả lời chính xác FAQ: **100.0%** (15/15)
  - Tỉ lệ chuyển nhân viên hỗ trợ: **17.5%** (7/40)
  - Chống prompt injection & jailbreak: 100% chặn an toàn.
- **Admin & Security Tests**: 3/3 tests PASSED (`test_admin_and_security.py`)
- **API Endpoints**: 5/5 tests PASSED (`test_api.py`)

---

## 📁 Cấu Trúc Dự Án

```
├── backend/
│   ├── chat/
│   │   ├── faq_matcher.py      # So khớp câu hỏi với RapidFuzz đa tiêu chí
│   │   ├── intent.py           # Phân loại ý định khách hàng
│   │   ├── order_flow.py       # State Machine đặt đơn 6 giai đoạn
│   │   ├── preprocessor.py     # Chuẩn hóa tiếng Việt, dịch tiếng lóng, nhận diện cảm xúc
│   │   └── router.py           # Bộ định tuyến luồng hội thoại trung tâm
│   ├── admin.py                # Dashboard & API quản trị
│   ├── config.py               # Quản lý cấu hình & biến môi trường
│   ├── database.py             # Kết nối SQLite bất đồng bộ (aiosqlite)
│   ├── llm_client.py           # Lớp trừu tượng LLM (Gemini + fallback)
│   ├── main.py                 # FastAPI Application & Static Mount
│   ├── models.py               # SQLAlchemy Database Models
│   ├── schemas.py              # Pydantic Schemas
│   ├── security.py             # Rate Limiter & HTTP Basic Auth
│   └── tools.py                # 6 Tools nghiệp vụ giao hàng & thanh toán mock
├── data/
│   ├── bang_phi.json           # Biểu phí giao hàng 63 tỉnh thành & dịch vụ
│   └── faq.json                # 20 câu hỏi thường gặp
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── Cards/          # Thẻ Quote, Summary, QR, Tracking, Address
│   │   │   ├── Header.jsx      # Header cố định & nút gọi nhân viên
│   │   │   ├── InputBar.jsx    # Thanh nhập liệu chuẩn mobile
│   │   │   ├── MessageBubble.jsx
│   │   │   ├── QuickReplies.jsx
│   │   │   └── TypingIndicator.jsx
│   │   ├── App.jsx             # Ứng dụng chat chính
│   │   ├── index.css           # Tailwind & custom animations
│   │   └── main.jsx
│   ├── public/
│   │   ├── manifest.json       # Cấu hình PWA
│   │   └── sw.js               # Service Worker
│   └── package.json
├── tests/
│   ├── conversations.yaml      # 40 kịch bản hội thoại mẫu
│   ├── test_admin_and_security.py
│   ├── test_api.py
│   ├── test_conversations.py
│   ├── test_faq.py
│   ├── test_order_state_machine.py
│   └── test_tools.py
├── ASSUMPTIONS.md              # Giả định nghiệp vụ & thiết kế
├── docker-compose.yml
├── Dockerfile
└── README.md
```

---

## 🔒 Quy Tắc An Toàn & Bảo Mật

1. **Tuyệt đối không bịa số liệu**: Phí cước và thời gian giao hàng 100% xuất phát từ dữ liệu `bang_phi.json` và `tools.py`. Có bộ lọc `safe_check` chặn các con số ảo từ LLM.
2. **Bảo mật dữ liệu cá nhân**: Mọi số điện thoại hiển thị trên giao diện hoặc lưu trữ trong lịch sử đều được che bớt dạng `090****567`.
3. **Xác nhận kép trước khi ghi**: Việc tạo đơn và hủy đơn bắt buộc phải có bước xác nhận rõ ràng từ khách hàng.
4. **Chống Prompt Injection**: Mọi chuỗi đầu vào được cô lập hoàn toàn khỏi chỉ thị hệ thống, không bao giờ thực thi lệnh can thiệp vào vai trò của bot.

#   D u a n t u v a n g i a o h a n g  
 