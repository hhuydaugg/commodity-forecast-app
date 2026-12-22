# Giá hàng hoá

Phần mềm Windows cho chuyên viên ngân hàng: xem giá 12 mặt hàng, dự báo giá, đọc tin và đánh giá doanh nghiệp chịu tác động.

![Màn hình dự báo giá dầu: câu kết luận, biểu đồ giá một năm kèm khoảng dự báo 3 tháng tới, và lý do của dự báo](docs/anh/du-bao.png)

## Cài đặt cho người dùng

1. Chạy `GiaHangHoa-2.0.0-cai-dat.exe` (390 MB). Không cần quyền quản trị, chọn được thư mục và ổ đĩa. Cần Windows 10 bản 1903 trở lên.
2. Mở app. Bảng giá và dự báo dùng được ngay. App tự nhận biết máy: có card đồ hoạ rời từ 2 GB bộ nhớ thì dùng thêm Chronos-3, không có thì dùng ba mô hình nhẹ.
3. Muốn có tin tức và đánh giá doanh nghiệp thì vào **Cài đặt**, nhập khoá Firecrawl và khoá OpenAI, Gemini hoặc Qwen. App thử khoá trước khi lưu (trừ Qwen).

Bộ cài chưa có chữ ký số nên Windows có thể hiện cảnh báo SmartScreen. Phát hành trong công ty thì nên ký bằng chứng thư của công ty.

Dữ liệu người dùng nằm trong thư mục `du-lieu` cạnh file chạy: báo cáo, hỏi đáp, file giá, khoá API (được Windows mã hoá, chỉ mở được bằng đúng tài khoản trên đúng máy) và nhật ký lỗi. Cài bản mới hay gỡ app thì thư mục này vẫn còn.

## Các phần của app

| Phần | Nội dung |
|---|---|
| Danh sách bên trái | Giá, mức thay đổi và diễn biến của mọi mặt hàng |
| Dự báo | Giá sau 1 tuần đến 3 tháng, khoảng giá 80% hoặc 95%, lý do, và kết quả chạy thử trên 4 năm qua |
| Tin tức | Tóm tắt tin trong nước và quốc tế có đánh số nguồn, hỏi thêm, xuất Word |
| Doanh nghiệp | Xếp loại tác động lên từng doanh nghiệp, kịch bản, lưu ý khi cho vay, xuất Word |
| Cài đặt | Khoá API, card đồ hoạ, mặt hàng và doanh nghiệp tự thêm, thư mục dữ liệu |

Kéo các thanh giữa hai khung hoặc dưới biểu đồ để đổi kích thước, nhấp đúp để về mặc định. App nhớ kích thước cho lần sau.

**Kiểm tra chất lượng dự báo.** Mỗi mặt hàng có kết quả chạy thử trên 4 năm qua, so với cách đoán giá không đổi.

![Màn hình chạy thử của xăng RBOB: đường giá thực tế, đường đã dự báo trước đó 3 tháng, và bảng so sánh các mô hình](docs/anh/chay-thu.png)

**Đọc tin có nguồn.** Mỗi ý ghi số nguồn, bấm vào số để tìm bài gốc.

![Màn hình tin tức thép: kết luận, yếu tố đẩy giá tăng và giảm có số nguồn, danh sách bài gốc ở bên phải](docs/anh/tin-tuc.png)

**Xếp loại doanh nghiệp.** Chia theo mức tác động, kèm điều cần kiểm tra. Tên và số liệu doanh nghiệp trong ảnh là minh hoạ.

![Màn hình doanh nghiệp: các công ty minh hoạ được xếp vào nhóm rủi ro, cần theo dõi và hưởng lợi](docs/anh/doanh-nghiep.png)

## Dữ liệu

- **Giá:** Yahoo Finance, hợp đồng kỳ hạn gần nhất. Cao su và PVC không có nguồn miễn phí nên phải tải file CSV hoặc Excel lên. App hiểu ngày kiểu 31/12/2026, số kiểu 1.234,5 và cho xem lại trước khi dùng.
- **Giá tham chiếu:** cà phê Robusta đang dùng giá Arabica, sữa dùng Class III, thịt heo dùng heo nạc Mỹ. Đây không phải giá mua bán tại Việt Nam.
- **Danh mục ngành và doanh nghiệp:** `data/doanh_nghiep.xlsx`.
- **Credit Firecrawl:** khoảng 25 mỗi lần tóm tắt tin, 12 đến 36 mỗi lần đánh giá doanh nghiệp, tối đa 7 mỗi câu hỏi có tìm web.
- **Gửi ra ngoài:** tên mặt hàng, tên doanh nghiệp, câu hỏi, và PDF hoặc ghi chú sau khi người dùng xác nhận được phép gửi. Dấu "Đang vay" không được lưu và không gửi đi.
- **Truy cập:** app chỉ nghe trên máy đang chạy, máy khác trong mạng không gọi được.

## Dự báo

Con số chính là trung bình đều của Chronos-3, Ridge học chung cả rổ, ElasticNet, LightGBM và mốc giá không đổi. Trong 4 năm gần nhất, nó giảm 2,7% sai số so với việc đoán giá không đổi, tính trung bình 10 mặt hàng; không có Chronos-3 thì giảm 2,2%. Phần cải thiện rõ nằm ở thịt heo, xăng, thép HRC, dầu và urê. Khi mô hình chưa tốt hơn rõ rệt, app nói khoảng giá thay vì con số giữa.

Cách đo: mỗi tuần trong 4 năm, mô hình dự báo lại mà chỉ dùng dữ liệu có trước ngày đó, rồi so sai số với cách đoán giá không đổi. Hai hạn chế cần biết: Chronos-3 đã học dữ liệu công khai tới giữa tháng 1/2025 nên kết quả trước thời điểm đó có thể đẹp hơn thực tế, và chuỗi giá chưa bù chênh lệch ngày chuyển hợp đồng.

## Phát triển

Cần Python 3.12 và Node 22.

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm --prefix web ci
npm --prefix web run build
.venv\Scripts\python.exe desktop.py
```

- `desktop.py --port 8517` chỉ chạy phần lõi để xem bằng trình duyệt, địa chỉ in ra màn hình.
- Test: `.venv\Scripts\python.exe -m pytest`.
- Tạo bộ cài: `packaging\build.ps1`, kết quả ở `packaging\dist`.
- Khi phát triển, khoá API có thể đặt trong `.env` (mẫu ở `.env.example`). Bộ cài không kèm file này.
- Mô hình Chronos-3 (`assets/chronos3`, 295 MB) không nằm trong git. Tạo lại bằng `packaging/export_model.py`, cần card NVIDIA. Thiếu thư mục này thì app vẫn chạy với ba mô hình nhẹ.

| Thư mục | Việc |
|---|---|
| `web/` | Giao diện React |
| `server.py`, `desktop.py` | API nội bộ và cửa sổ Windows |
| `core/` | Tải giá, tìm tin, gọi mô hình ngôn ngữ, lưu trữ, xuất Word |
| `agents/` | Câu lệnh và cấu trúc báo cáo |
| `models/` | Đặc trưng, huấn luyện, kiểm định lùi (`forecast.py`) và Chronos-3 (`foundation.py`) |
| `packaging/` | Đóng gói và bộ cài |
