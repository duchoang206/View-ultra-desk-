# UltraView — xem & điều khiển máy tính từ xa (Windows ↔ Ubuntu)

App nhỏ kiểu UltraViewer / AnyDesk, tự làm bằng Python:

- Một máy bấm **"Bắt đầu chia sẻ"** → app tạo một **link Cloudflare miễn phí** (`https://xxx.trycloudflare.com`) và **mật khẩu 6 số**.
- Máy kia dán link + mật khẩu → thấy màn hình máy kia, **điều khiển được chuột và bàn phím**.
- Hai máy **không cần cùng mạng**, không cần tạo tài khoản, không cần mở port router.
- Chạy được hai chiều: Windows xem Ubuntu, hoặc Ubuntu xem Windows.

---

## 1. Cài đặt

### Trên Windows

1. Cài **Git** và **Python 3** (nếu chưa có). Mở PowerShell và chạy:

   ```powershell
   winget install -e --id Git.Git
   winget install -e --id Python.Python.3.12
   ```

   (Hoặc tải Python ở https://www.python.org/downloads/ — nhớ tick **"Add python.exe to PATH"**.)

2. Tải code về:

   ```powershell
   git clone https://github.com/duchoang206/View-ultra-desk-.git ultra-view
   ```

3. Mở thư mục `ultra-view`, **bấm đúp `run.bat`**. Lần đầu app tự tạo môi trường và cài thư viện (mất khoảng 1 phút), những lần sau mở ngay.

### Trên Ubuntu

1. Mở Terminal và chạy:

   ```bash
   sudo apt update && sudo apt install -y git
   git clone https://github.com/duchoang206/View-ultra-desk-.git ultra-view
   cd ultra-view
   ./run.sh
   ```

   Lần đầu `run.sh` sẽ hỏi mật khẩu `sudo` để cài `python3-venv` và `python3-tk`, rồi tự cài thư viện.

2. **Quan trọng — nếu máy Ubuntu là máy BỊ XEM / BỊ ĐIỀU KHIỂN:** Ubuntu 22.04/24.04 mặc định chạy *Wayland*, chế độ này chặn app chụp màn hình và điều khiển chuột. Làm một lần:
   1. Đăng xuất (Log Out).
   2. Ở màn hình đăng nhập, bấm vào tên người dùng, rồi bấm **bánh răng ⚙** ở góc dưới bên phải.
   3. Chọn **"Ubuntu on Xorg"**, nhập mật khẩu đăng nhập.
   4. Kiểm tra: mở Terminal gõ `echo $XDG_SESSION_TYPE` → phải ra `x11`.

   Nếu Ubuntu chỉ là máy **đi xem** thì không cần làm bước này.

### Cập nhật khi có code mới

```bash
cd ultra-view
git pull
```

rồi chạy lại `run.bat` / `./run.sh` (thư viện mới sẽ tự cài nếu có).

---

## 2. Sử dụng

### Máy muốn được xem (máy "chủ")

1. Mở app, để nguyên tick **"Dùng đường hầm Cloudflare (khác mạng)"**.
2. Bấm **"Bắt đầu chia sẻ"**. Lần đầu app tải công cụ `cloudflared` của Cloudflare (~50 MB, chỉ một lần).
3. Đợi 10–20 giây đến khi hiện **"Sẵn sàng"** và ô **Link** có địa chỉ.
4. Bấm **"Copy link + mật khẩu để gửi"** rồi dán vào Zalo / Messenger gửi cho máy kia.
5. Khi có người kết nối sẽ hiện *"Có người đang xem màn hình của bạn"*. Bấm **"Dừng chia sẻ"** để ngắt ngay.

Bỏ tick **"Cho phép điều khiển chuột / bàn phím"** nếu chỉ muốn cho xem.
Mỗi lần bấm chia sẻ sẽ có **link và mật khẩu mới**.

### Máy đi xem

1. Mở app, ở khung **"Điều khiển máy khác"** dán **nguyên tin nhắn** vừa nhận (app tự tách link và mật khẩu), hoặc nhập link và mật khẩu vào từng ô.
2. Bấm **"Kết nối"**. Một cửa sổ mới hiện màn hình máy kia.
3. Di chuột, click, cuộn, gõ phím trong cửa sổ đó là điều khiển máy kia.
   - **Chỉ xem**: tick để tạm không điều khiển.
   - **Chất lượng**: Thấp (mạng yếu) / Vừa / Cao (nét hơn, tốn mạng hơn).
   - **Ngắt kết nối**: đóng phiên xem.

> Link vừa tạo cần vài giây mới truy cập được. Nếu báo *"Chưa kết nối được, đang thử lại"* thì cứ đợi — app tự thử lại khoảng 1 phút.

---

## 3. Khi đường hầm Cloudflare trục trặc: dùng Tailscale

Link `trycloudflare.com` là dịch vụ miễn phí "để thử nghiệm" của Cloudflare, thỉnh thoảng có thể chậm hoặc không tạo được. Cách dự phòng ổn định hơn:

1. Cài **Tailscale** trên cả 2 máy (https://tailscale.com/download) và đăng nhập **cùng một tài khoản** (Google / Microsoft / GitHub).
   - Ubuntu: `curl -fsSL https://tailscale.com/install.sh | sh && sudo tailscale up`
2. Mỗi máy sẽ có một IP dạng `100.x.y.z` (xem trong app Tailscale hoặc lệnh `tailscale ip -4`).
3. Trên máy chủ: **bỏ tick** "Dùng đường hầm Cloudflare", bấm "Bắt đầu chia sẻ". App hiện các IP của máy kèm cổng, ví dụ `100.101.102.103:8765`.
4. Trên máy đi xem: nhập `100.101.102.103:8765` và mật khẩu, bấm "Kết nối".

Cách này cũng dùng được khi 2 máy **cùng một mạng wifi** (dùng IP `192.168.x.x`), không cần Tailscale.
Trên Windows, lần đầu chia sẻ kiểu IP sẽ hiện hộp thoại tường lửa — chọn **Allow** cho mạng *Private*.

---

## 4. Giới hạn

- Không có âm thanh, truyền file, chat.
- Chỉ xem **màn hình chính** (nếu máy có nhiều màn hình).
- Mỗi lúc chỉ **một** người xem.
- Phím hệ thống như `Ctrl+Alt+Del`, `Alt+Tab`, phím Windows vẫn tác dụng lên **máy đang ngồi**, không gửi sang máy kia.
- Windows không cho app thường điều khiển cửa sổ chạy quyền **Administrator** và hộp thoại **UAC**. Muốn điều khiển các cửa sổ đó: chuột phải `run.bat` → *Run as administrator*.
- Gõ tiếng Việt: điều khiển máy Windows gõ được có dấu; điều khiển máy Ubuntu thì nên bật bộ gõ (IBus/Unikey) **trên máy Ubuntu**.
- Kết nối qua Cloudflare được mã hoá (HTTPS). Kết nối thẳng bằng IP thì **không mã hoá** — chỉ nên dùng trong mạng nhà hoặc qua Tailscale (Tailscale tự mã hoá).

---

## 5. Gặp lỗi?

| Hiện tượng | Cách xử lý |
|---|---|
| *"Không kết nối được: không tìm thấy địa chỉ"* | Link mới tạo chưa sẵn sàng hoặc đã hết hạn. Đợi 1 phút rồi bấm "Kết nối" lại; nếu vẫn lỗi, nhờ máy chủ bấm "Dừng chia sẻ" → "Bắt đầu chia sẻ" để lấy link mới. |
| *"Sai mật khẩu"* / *"Tạm khoá do nhập sai nhiều lần"* | Kiểm tra lại 6 số. Sai 5 lần liên tiếp bị khoá 60 giây. |
| Xem máy Ubuntu thấy màn hình **đen**, hoặc chuột không nhúc nhích | Máy Ubuntu đang chạy Wayland → làm bước "Ubuntu on Xorg" ở mục 1. |
| *"Không tạo được link Cloudflare"* | Mạng chặn Cloudflare hoặc dịch vụ đang lỗi. Thử lại sau, hoặc dùng Tailscale (mục 3). |
| Ubuntu báo `Permission denied` khi chạy `./run.sh` | Chạy `chmod +x run.sh` rồi thử lại. |
| Hình giật / trễ | Chọn chất lượng **Thấp** trong cửa sổ xem. |

---

## 6. Dành cho lập trình viên

```
ultraview/
  app.py            cửa sổ chính (Tk)
  viewer_window.py  cửa sổ xem màn hình, bắt chuột/phím
  client.py         WebSocket client (máy đi xem)
  host.py           WebSocket server (máy chủ): xác thực, gửi khung hình, nhận input
  capture.py        chụp màn hình chính → JPEG (mss + Pillow)
  inputctl.py       kiểm tra & chuyển tiếp lệnh chuột/phím
  input_win.py      điều khiển trên Windows (SendInput)
  input_x11.py      điều khiển trên Ubuntu/Xorg (XTEST, python-xlib)
  tunnel.py         tải & chạy cloudflared quick tunnel
  protocol.py       hằng số, chuẩn hoá link, tách link/mật khẩu từ tin nhắn
scripts/e2e_tunnel_check.py   kiểm tra thật: màn hình → Cloudflare → client
docs/superpowers/             bản thiết kế và kế hoạch
```

Chạy test:

```bash
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt     # Windows: .venv\Scripts\pip
.venv/bin/python -m pytest -q
```
