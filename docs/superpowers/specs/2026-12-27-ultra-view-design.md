# UltraView — xem & điều khiển máy tính từ xa (Windows ↔ Ubuntu)

## Mục đích

Một app tự làm kiểu UltraViewer: code để trên GitHub, máy Windows và máy Ubuntu cùng
`git clone` về và chạy cùng một chương trình; một máy xem và điều khiển màn hình máy kia.
Hai máy **có Internet nhưng không cùng mạng**, và người dùng muốn "chạy app là dùng được",
không phải tạo tài khoản.

## Mục tiêu

- Một app GUI duy nhất, mở bằng `run.bat` (Windows) hoặc `./run.sh` (Ubuntu). Lần chạy đầu
  script tự tạo môi trường Python và cài thư viện.
- Hai chiều: máy nào cũng có thể chia sẻ hoặc đi xem.
- Kết nối khác mạng qua **đường hầm Cloudflare miễn phí** (quick tunnel, không tài khoản):
  máy chia sẻ hiện link `https://xxx.trycloudflare.com` + mật khẩu 6 số.
- Vẫn kết nối thẳng được bằng `IP:port` (cùng mạng, hoặc qua Tailscale làm dự phòng).
- Xem màn hình chính ~15–20 khung hình/giây, co giãn theo cửa sổ; gửi chuột (di chuyển,
  click trái/phải/giữa, kéo, cuộn) và bàn phím sang máy kia; nút "Chỉ xem".
- Mật khẩu 6 số ngẫu nhiên mỗi lần chia sẻ; sai mật khẩu nhiều lần thì tạm khoá.
- README tiếng Việt hướng dẫn từng bước cho cả hai máy, kể cả phần Tailscale dự phòng.

## Không làm

Âm thanh, truyền file, chat, nhiều màn hình (chỉ màn hình chính), nhiều người xem cùng lúc,
server trung gian riêng với ID ngắn, macOS.

## Ràng buộc

- Windows: chưa có Python → cài Python 3.12 qua winget. Ubuntu: dùng `python3` có sẵn
  (3.10 trên 22.04, 3.12 trên 24.04) → code phải chạy được trên Python 3.10.
- Ubuntu cần `python3-venv` và `python3-tk` (apt).
- Ubuntu đang chạy Wayland thì không chụp màn hình / điều khiển chuột được. Máy Ubuntu khi
  **bị xem** phải đăng nhập bằng "Ubuntu on Xorg". App phát hiện Wayland và cảnh báo.
- Windows scale màn hình (125%, 150%) → app phải bật DPI awareness để toạ độ chuột khớp ảnh.
- Repo GitHub public `ultra-view` để máy Ubuntu clone không cần đăng nhập.
- Đường hầm trycloudflare có thể chậm hoặc thỉnh thoảng không tạo được; link mới cần vài giây
  mới truy cập được (DNS).

## Các cách đã cân nhắc

| Cách | Đánh đổi | Kết quả |
|---|---|---|
| A. Tailscale | Ổn định, mã hoá, qua mọi NAT; nhưng cài thêm app + tài khoản trên 2 máy | Giữ làm dự phòng (app vẫn kết nối thẳng bằng IP) |
| **B. Cloudflare quick tunnel** | Không tài khoản, chạy app là dùng; link dài, đổi mỗi lần, dịch vụ "để thử nghiệm" | **Người dùng chọn** |
| C. Server trung gian tự dựng | ID ngắn giống UltraViewer; phải thuê và vận hành server | Bỏ |

Ngôn ngữ: Python (chụp màn hình bằng `mss`, chạy cả Windows lẫn X11; Node yếu khoản này).
Điều khiển chuột/phím tự viết: Windows dùng `SendInput` qua ctypes, Ubuntu dùng XTest qua
`python-xlib` — không dùng `pynput` vì trên Linux nó kéo theo `evdev` phải biên dịch C. Giao tiếp: WebSocket (`websockets`) vì đường hầm Cloudflare chỉ
chuyển HTTP/WebSocket. GUI: tkinter + Pillow.

## Thiết kế

**Cửa sổ chính** chia 2 cột:

- *Cho phép điều khiển máy này*: nút "Bắt đầu chia sẻ" / "Dừng chia sẻ"; ô tick "Dùng đường
  hầm Cloudflare (khác mạng)" (mặc định bật); hiện Link (kèm nút Copy), IP:port trong mạng,
  Mật khẩu (kèm Copy); trạng thái (đang tải công cụ Cloudflare / đang tạo link / sẵn sàng /
  đang có người xem).
- *Điều khiển máy khác*: ô "Link hoặc IP", ô "Mật khẩu", ô tick "Chỉ xem", nút "Kết nối",
  dòng trạng thái lỗi.

**Cửa sổ xem**: thanh trên cùng (Chỉ xem, Chất lượng Thấp/Vừa/Cao, FPS, Ngắt kết nối); vùng
đen hiển thị màn hình máy kia giữ tỉ lệ.

**Giao thức** (WebSocket, cổng mặc định 8765):

1. Viewer gửi `{"type":"auth","password":"..."}`.
2. Host trả `{"type":"auth_ok","width":W,"height":H}` hoặc `{"type":"auth_fail","reason":...}`
   rồi đóng. Host chỉ nhận 1 viewer một lúc ("busy").
3. Host gửi khung hình dạng message nhị phân = ảnh JPEG. Bỏ qua khung giống hệt khung trước.
4. Viewer gửi `{"type":"ack"}` sau mỗi khung; host chỉ cho tối đa 2 khung chưa ack (để độ trễ
  không dồn lên khi mạng chậm).
5. Viewer gửi input dạng JSON: chuột dùng toạ độ chuẩn hoá 0..1 so với màn hình chính;
  phím gửi tên phím pynput (`enter`, `ctrl_l`…) hoặc ký tự (`a`, `!`). Viewer nhớ phím nào
  đã nhấn theo keycode để nhả đúng phím; mất focus thì nhả hết.
6. `{"type":"settings","quality":"low|medium|high"}` đổi chất lượng (rộng 960/1280/1920,
  JPEG 45/60/75).

**Cloudflare**: dùng `cloudflared` trong PATH nếu có, không thì tự tải bản chính thức từ
GitHub releases của Cloudflare vào `bin/`. Chạy `cloudflared tunnel --no-autoupdate --url
http://127.0.0.1:8765`, đọc link trong output, đợi dòng "Registered tunnel connection" rồi
mới báo sẵn sàng. Viewer dán link → đổi thành `wss://...`; dán IP → `ws://IP:8765`. Viewer
thử lại vài lần nếu link mới chưa truy cập được.

**Bảo mật**: so sánh mật khẩu bằng `hmac.compare_digest`; sai 5 lần liên tiếp → khoá 60 giây.
Kết nối qua Cloudflare là `wss` (có mã hoá); kết nối thẳng bằng IP không mã hoá.

## Để lại cho người làm

Bố cục chi tiết, tên file, cách chia module, ngưỡng FPS cụ thể, cách đóng gói lỗi lên GUI.
