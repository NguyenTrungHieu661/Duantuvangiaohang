# Giả Định & Quy Tắc Nghiệp Vụ

## Phạm vi hoạt động
- Phạm vi giao hàng: **63 tỉnh/thành** trên toàn lãnh thổ Việt Nam
- Đơn vị tiền tệ: **VNĐ** (Việt Nam Đồng)

## Giới hạn đơn hàng
- Cân nặng tối đa mỗi đơn: **30 kg**
- Kích thước ghi nhận tùy chọn (dài × rộng × cao, cm)

## Cách tính phí vận chuyển
- Phí ship tính theo **khu vực** (Nội thành / Ngoại thành / Liên tỉnh) + **cân nặng** + **loại dịch vụ**
- Bảng phí cơ bản:
  | Khu vực | Phí cơ bản (≤ 1 kg) | Mỗi kg tiếp theo |
  |---------|---------------------|-------------------|
  | Nội thành | 15,000đ | 3,000đ |
  | Ngoại thành | 20,000đ | 4,000đ |
  | Liên tỉnh | 30,000đ | 5,000đ |

## Bảo hiểm hàng hóa
- Phí bảo hiểm: **1.5%** giá trị hàng hóa
- Mức phí tối thiểu: **5,000đ**

## Phí thu hộ (COD)
- Phí COD: **1%** số tiền thu hộ
- Mức phí tối thiểu: **10,000đ**

## Thời gian giao hàng dự kiến
| Dịch vụ | Thời gian | Ghi chú |
|---------|-----------|---------|
| Tiêu chuẩn | 3–5 ngày làm việc | Tất cả khu vực |
| Nhanh | 1–2 ngày làm việc | Tất cả khu vực |
| Hỏa tốc | Trong ngày | Chỉ áp dụng **nội thành** |

## Quy tắc mã hóa
- **Mã đơn hàng**: `GH-YYMMDD-XXXX` (XXXX là 4 chữ số ngẫu nhiên)
  - Ví dụ: `GH-261111-0742`
- **Mã ticket hỗ trợ**: `TK-YYMMDD-XXXX`
  - Ví dụ: `TK-261111-1358`
- **Mã giao dịch thanh toán**: `TT-YYMMDD-XXXX`

## Phiên làm việc (Session)
- Timeout: **30 phút** không có hoạt động → phiên hết hạn
- Mỗi phiên gắn với một `session_id` (UUID v4)

## Thanh toán (Mock)
- Hỗ trợ phương thức: **Chuyển khoản ngân hàng** (mock QR), **COD**
- Thanh toán mock: tự động xác nhận sau khi user bấm **"Tôi đã chuyển khoản"**
- QR code chứa thông tin: ngân hàng, số tài khoản, nội dung chuyển khoản

## Số điện thoại
- Định dạng hợp lệ: **10 chữ số**, bắt đầu bằng **0**
- Regex: `^0\d{9}$`
- Ví dụ: `0901234567`

## Loại ticket hỗ trợ
| Mã | Mô tả |
|----|-------|
| `khieu_nai` | Khiếu nại về đơn hàng |
| `ho_tro` | Yêu cầu hỗ trợ chung |
| `gap_nhan_vien` | Yêu cầu gặp nhân viên (chuyển sang agent) |

## FAQ
- Hệ thống tích hợp **20 câu hỏi thường gặp** về dịch vụ giao hàng
- Bao gồm các chủ đề: phí ship, thời gian giao, cách tra cứu đơn, đổi địa chỉ, hủy đơn, bảo hiểm, COD, khiếu nại, v.v.

## Trạng thái đơn hàng
| Mã trạng thái | Mô tả |
|----------------|-------|
| `cho_xac_nhan` | Chờ xác nhận |
| `da_xac_nhan` | Đã xác nhận |
| `dang_lay_hang` | Đang lấy hàng |
| `dang_van_chuyen` | Đang vận chuyển |
| `dang_giao` | Đang giao hàng |
| `da_giao` | Đã giao thành công |
| `that_bai` | Giao thất bại |
| `hoan_tra` | Hoàn trả hàng |
| `da_huy` | Đã hủy |
