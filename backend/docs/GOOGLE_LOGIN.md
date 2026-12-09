# Đăng nhập bằng Google — hướng dẫn cấu hình

KidSpeak dùng **Google Identity Services** (nút "Sign in with Google" chính thức):
frontend nhận **ID token** từ Google → gửi `POST /api/auth/google` → backend xác minh chữ ký,
Client ID và email đã xác minh → cấp JWT của KidSpeak.

Chỉ cần **Client ID**. **Không** dùng Client Secret, **không** cần Redirect URI.

## 1. Tạo OAuth Client ID (khoảng 10 phút)

1. Vào <https://console.cloud.google.com> → tạo project (ví dụ `KidSpeak`).
2. **APIs & Services → OAuth consent screen**
   - User type: **External** → Create.
   - App name: `KidSpeak`, User support email, Developer contact email → Save.
   - Scopes: không cần thêm (mặc định `openid`, `email`, `profile`).
   - **Test users**: khi app ở trạng thái *Testing*, CHỈ các email trong danh sách này đăng nhập được.
     Thêm email của bạn và người chấm. Muốn mọi người dùng được → **Publish app**
     (chỉ dùng scope cơ bản nên không cần Google duyệt).
3. **APIs & Services → Credentials → Create credentials → OAuth client ID**
   - Application type: **Web application**.
   - **Authorized JavaScript origins**: thêm đúng địa chỉ mở web, ví dụ
     - `http://localhost:5173`
     - `http://localhost`
     - domain thật khi triển khai (ví dụ `https://kidspeak.example.com`).
     > `http://127.0.0.1:5173` là origin KHÁC `http://localhost:5173` — mở web bằng địa chỉ đã khai báo.
   - **Authorized redirect URIs**: để trống.
   - Create → copy **Client ID** dạng `xxxxxxxx.apps.googleusercontent.com`.

## 2. Điền Client ID

Client ID **không phải bí mật**, nhưng backend và frontend phải dùng **cùng một giá trị**.

`backend/.env`
```
GOOGLE_CLIENT_ID=xxxxxxxx.apps.googleusercontent.com
```

`frontend/.env.development` (và `.env.production` khi triển khai)
```
VITE_GOOGLE_CLIENT_ID=xxxxxxxx.apps.googleusercontent.com
```

Khởi động lại backend (`uvicorn`) và frontend (`npm run dev`) sau khi sửa `.env`.

## 3. Cài thư viện và chạy migration

```
cd backend
venv\Scripts\pip install -r requirements.txt      # google-auth, requests
venv\Scripts\python -m alembic upgrade head       # users.google_id, password cho phép NULL
```

## 4. Quy tắc tài khoản

| Tình huống | Kết quả |
|---|---|
| Tài khoản Google đã từng đăng nhập KidSpeak | Đăng nhập (nhận diện theo mã Google, kể cả khi đổi email Google) |
| Email Google trùng tài khoản đã đăng ký bằng mật khẩu | Báo lỗi **"Email này đã tồn tại"** — không tự liên kết |
| Email mới | Tạo ngay tài khoản **học sinh**, ngày sinh để trống (bổ sung ở Hồ sơ), ảnh Google làm ảnh đại diện |
| Tài khoản bị khóa | "Tài khoản đã bị khóa" |
| Bảo trì toàn hệ thống / tạm dừng đăng ký | Theo Admin › Cấu hình hệ thống |
| Đăng nhập bằng mật khẩu vào tài khoản Google | Báo dùng nút "Đăng nhập với Google" |
| Đổi / tạo mật khẩu với tài khoản Google | Bị khóa |

## 5. Lỗi thường gặp

| Hiện tượng | Nguyên nhân / cách sửa |
|---|---|
| Nút Google báo "chưa được cấu hình (thiếu VITE_GOOGLE_CLIENT_ID)" | Chưa điền `VITE_GOOGLE_CLIENT_ID` hoặc chưa khởi động lại `npm run dev` |
| Popup Google báo `origin_mismatch` / "The given origin is not allowed" | Thêm đúng origin (giao thức + host + cổng) vào *Authorized JavaScript origins*; đợi vài phút để Google cập nhật |
| `GOOGLE_LOGIN_NOT_CONFIGURED` (503) | Backend chưa có `GOOGLE_CLIENT_ID` trong `.env` |
| `GOOGLE_TOKEN_INVALID` (401) | Client ID backend khác frontend, hoặc đồng hồ máy chủ lệch giờ |
| "Access blocked: app has not completed verification" / không chọn được tài khoản | App đang ở *Testing* và email chưa nằm trong *Test users* |
