# Cấu hình gửi email bằng Gmail (App Password)

KidSpeak gửi mã OTP đổi mật khẩu qua SMTP của Gmail (`smtp.gmail.com`, cổng `587`, STARTTLS).
Google không cho đăng nhập SMTP bằng mật khẩu Gmail thường, nên cần tạo **App Password** (mật khẩu ứng dụng).

## 1. Bật xác minh 2 bước

1. Đăng nhập tài khoản Gmail dùng để gửi mail, mở <https://myaccount.google.com/security>.
2. Ở mục **Cách bạn đăng nhập vào Google**, chọn **Xác minh 2 bước** → **Bật** và làm theo hướng dẫn
   (thêm số điện thoại hoặc dùng ứng dụng Google Authenticator).

App Password chỉ xuất hiện sau khi đã bật xác minh 2 bước.

## 2. Tạo App Password

1. Mở <https://myaccount.google.com/apppasswords> (hoặc tìm "Mật khẩu ứng dụng" trong thanh tìm kiếm của trang tài khoản).
2. Đặt tên ứng dụng, ví dụ `KidSpeak Backend`, rồi bấm **Tạo**.
3. Google hiển thị mật khẩu 16 ký tự dạng `abcd efgh ijkl mnop`. Chép lại ngay vì mật khẩu chỉ hiện một lần.

> Không thấy trang App Password? Kiểm tra lại xác minh 2 bước đã bật chưa. Tài khoản Google Workspace
> của trường hoặc công ty có thể bị quản trị viên tắt tính năng này; khi đó hãy dùng một Gmail cá nhân.

## 3. Điền vào `backend/.env`

```env
GMAIL_USER=tai.khoan.gui@gmail.com
GMAIL_APP_PASSWORD=abcdefghijklmnop   # có hoặc không có khoảng trắng đều được
MAIL_FROM_NAME=KidSpeak
```

Khởi động lại backend sau khi sửa `.env`. **Không commit file `.env`.** Nếu lỡ để lộ App Password,
hãy thu hồi nó ở trang App Password rồi tạo mật khẩu mới.

## 4. Lỗi thường gặp

| Hiện tượng | Nguyên nhân thường gặp |
| --- | --- |
| Log `SMTP login failed for the sender account` | Sai `GMAIL_USER` / `GMAIL_APP_PASSWORD`, hoặc App Password đã bị thu hồi |
| Log `Mailer is not configured` | Chưa điền `GMAIL_USER` / `GMAIL_APP_PASSWORD` |
| Log `Could not send email via SMTP: TimeoutError` | Mạng chặn cổng 587 (mạng trường, công ty) hoặc mất mạng |
| Mail gửi được nhưng không thấy | Kiểm tra thư mục Spam / Quảng cáo |

Gmail cá nhân gửi được khoảng 500 email/ngày, đủ cho môi trường phát triển và demo.
