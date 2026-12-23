# Giá hàng hoá

Phần mềm Windows cho chuyên viên ngân hàng: xem giá 12 mặt hàng, dự báo giá, đọc tin và đánh giá doanh nghiệp chịu tác động.

### [⬇ Tải bộ cài cho Windows](https://github.com/hhuydaugg/commodity-forecast-app/releases/latest/download/GiaHangHoa-cai-dat.exe)

390 MB, cần Windows 10 bản 1903 trở lên. [Xem các phiên bản](https://github.com/hhuydaugg/commodity-forecast-app/releases)

![Màn hình dự báo giá thịt heo: câu kết luận, biểu đồ giá một năm kèm khoảng dự báo 3 tháng tới, và lý do của dự báo](docs/anh/du-bao.png)

Ảnh trong trang này chụp từ app chạy thật ngày 23/12/2026.

## Cài đặt cho người dùng

1. Tải `GiaHangHoa-cai-dat.exe` ở link trên rồi chạy. Không cần quyền quản trị, chọn được thư mục và ổ đĩa.
2. Mở app. Bảng giá và dự báo dùng được ngay. App tự nhận biết máy: có card đồ hoạ rời từ 2 GB bộ nhớ thì dùng thêm Chronos-3, không có thì dùng ba mô hình nhẹ.
3. Muốn có tin tức và đánh giá doanh nghiệp thì vào **Cài đặt**, nhập khoá OpenAI là đủ để tìm tin và viết báo cáo. Có thêm khoá Firecrawl thì app tìm bằng cả hai. Dùng Gemini hoặc Qwen để viết thì cần khoá Firecrawl để tìm tin. App thử khoá trước khi lưu (trừ Qwen).

Bộ cài chưa có chữ ký số nên Windows có thể hiện cảnh báo SmartScreen. Phát hành trong công ty thì nên ký bằng chứng thư của công ty.

Dữ liệu người dùng nằm trong thư mục `du-lieu` cạnh file chạy: báo cáo, hỏi đáp, file giá, khoá API (được Windows mã hoá, chỉ mở được bằng đúng tài khoản trên đúng máy) và nhật ký lỗi. Cài bản mới hay gỡ app thì thư mục này vẫn còn.

## Các phần của app

| Phần | Nội dung |
|---|---|
| Danh sách bên trái | Giá, mức thay đổi và diễn biến của mọi mặt hàng |
| Dự báo | Giá sau 1 tuần đến 3 tháng, khoảng giá 80% hoặc 95%, lý do, và kết quả chạy thử trên 4 năm qua |
| Tin tức | Tóm tắt tin trong nước và quốc tế có đánh số nguồn, hỏi thêm, xuất Word |
| Doanh nghiệp | Xếp loại tác động lên từng doanh nghiệp, kịch bản, lưu ý khi cho vay, xuất Word |
| Cài đặt | Khoá API, card đồ hoạ, nhập khách hàng từ file, mặt hàng và doanh nghiệp tự thêm, thư mục dữ liệu |

Kéo các thanh giữa hai khung hoặc dưới biểu đồ để đổi kích thước, nhấp đúp để về mặc định. App nhớ kích thước cho lần sau.

**Kiểm tra chất lượng dự báo.** Mỗi mặt hàng có kết quả chạy thử trên 4 năm qua, so với cách đoán giá không đổi. Khi mô hình chưa hơn rõ rệt, app nói thẳng, như với thép ở kỳ hạn 3 tháng.

![Màn hình chạy thử của thép HRC: đường giá thực tế, đường đã dự báo trước đó 3 tháng, và bảng so sánh các mô hình](docs/anh/chay-thu.png)

**Đọc tin có nguồn.** Mỗi ý ghi số nguồn, bấm vào số để tìm bài gốc.

![Màn hình tin tức thép: kết luận, yếu tố đẩy giá tăng và giảm có số nguồn, danh sách bài gốc ở bên phải](docs/anh/tin-tuc.png)

**Xếp loại doanh nghiệp.** Chia theo mức tác động, kèm điều cần kiểm tra. Bấm số nguồn thì bài gốc được tô ở cột bên phải.

![Màn hình doanh nghiệp ngành thép: Hòa Bình và Hoa Sen kèm số liệu quý gần nhất, nguồn số 22 đang được tô](docs/anh/doanh-nghiep.png)

![Màn hình doanh nghiệp ngành thịt heo: Masan MEATLife, Vissan và Dabaco kèm số liệu, nguồn số 19 đang được tô](docs/anh/doanh-nghiep-heo.png)

Hai báo cáo trên do mô hình ngôn ngữ viết từ báo chí công khai. Xếp loại chỉ nói về tác động của giá hàng hoá, không phải xếp hạng tín dụng hay khuyến nghị đầu tư, và tên công ty có trong ảnh không có nghĩa công ty đó là khách hàng của ai.

## Nhập khách hàng từ file

Vào **Cài đặt**, mục **Khách hàng của bạn**, bấm **Tải file mẫu** rồi điền và chọn lại file đó. App nhận Excel (.xlsx) và CSV. Mỗi dòng là một khách hàng với một mặt hàng.

![Màn hình nhập khách hàng: đọc được 4 khách hàng, 2 dòng sai được nêu theo số dòng trong Excel](docs/anh/nhap-khach-hang.png)

Tên và dư nợ trong ảnh này là minh hoạ.

| Cột | Bắt buộc | Cách ghi |
|---|---|---|
| Tên doanh nghiệp | Có | Tên đầy đủ hoặc tên thường gọi |
| Mặt hàng | Có | Tên mặt hàng trong app, ví dụ Ngô |
| Vai trò | Có | Mua vào, Bán ra hoặc Cả hai |
| Mã số thuế | Không | 10, 12 hoặc 13 số, dùng để phát hiện khách hàng trùng |
| Ngành | Không | Ví dụ Chăn nuôi |
| Dư nợ (tỷ đồng) | Không | Dùng để xếp khách hàng. Đổi đơn vị thì ghi ở tên cột: Dư nợ (triệu đồng) |

- Thiếu cột bắt buộc thì app không nhận file và nêu đủ các cột thiếu. Tên cột gần giống như "Tên KH" hay "MST" vẫn hiểu được.
- Dòng sai được liệt kê theo số dòng trong Excel. Các dòng đúng vẫn nhập được, sau khi người dùng xem lại.
- Danh sách được Windows mã hoá trên máy. Khi đánh giá, app chỉ gửi tên, ngành và vai trò của khách hàng được chọn, sau khi người dùng xác nhận được phép gửi. Mã số thuế và dư nợ không gửi đi.
- Báo cáo đã viết có tên khách hàng và lưu dạng thường trong thư mục dữ liệu, chưa mã hoá.

## Dữ liệu

- **Giá:** Yahoo Finance, hợp đồng kỳ hạn gần nhất. Cao su và PVC không có nguồn miễn phí nên phải tải file CSV hoặc Excel lên. App hiểu ngày kiểu 31/12/2026, số kiểu 1.234,5 và cho xem lại trước khi dùng.
- **Giá tham chiếu:** cà phê Robusta đang dùng giá Arabica, sữa dùng Class III, thịt heo dùng heo nạc Mỹ. Đây không phải giá mua bán tại Việt Nam.
- **Danh mục ngành và doanh nghiệp:** `data/doanh_nghiep.xlsx`.
- **Tìm tin:** Firecrawl và công cụ tìm web của OpenAI chạy song song, có khoá nào thì dùng dịch vụ đó. Trang Doanh nghiệp tìm thêm tin mới nhất về từng doanh nghiệp, cả tin tốt lẫn tin xấu, tối đa 15 doanh nghiệp mỗi lần.
- **Chi phí tìm:** mỗi lần tóm tắt tin tốn khoảng 25 credit Firecrawl và 0,14 USD OpenAI; mỗi lần đánh giá doanh nghiệp tốn 12 đến 36 credit và 0,14 đến 0,42 USD. Câu hỏi có tìm web dùng Firecrawl, tối đa 7 credit; không có khoá Firecrawl thì dùng OpenAI, khoảng 0,07 USD. Số USD đo tháng 12/2026 với `gpt-6.1-terra`, chưa gồm phần viết báo cáo.
- **Gửi ra ngoài:** tên mặt hàng, tên doanh nghiệp, câu hỏi, và PDF hoặc ghi chú sau khi người dùng xác nhận được phép gửi. Tên khách hàng nhập từ file cần xác nhận riêng. Dấu "Đang vay", dư nợ và mã số thuế không gửi đi.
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
