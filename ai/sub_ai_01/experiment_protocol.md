# Experiment Protocol — SUB-AI-01: Dự đoán không gia hạn gói đăng ký (G0/G1)

- **Jira Epic:** `ODS-4` — `[TV4] SUB-AI-01: dự đoán không gia hạn (MF-06)`
- **Task G0/G1:** `ODS-22` — Dữ liệu, nhãn, protocol (G0/G1)
- **Task G2 (liên quan):** `ODS-23` — Hai baseline (Logistic Regression/RFM & đối chứng thứ hai; cùng split & input)
- **Phụ trách:** Vinh (TV4)
- **Phiên bản protocol:** `v1.0` (đóng băng trước khi train model chính ở `ODS-24`)

---

## 1. Mục tiêu bài toán (G0)

Dự đoán xác suất một hợp đồng đăng ký (`erp.subscription`, liên kết `sale.order` trong add-on `erp_subscriptions_student`) sẽ **không gia hạn (non-renewal)** ở cuối chu kỳ hiện tại, để bộ phận chăm sóc khách hàng duyệt đề xuất giữ chân (`MF-06`, review có nguồn).

- **Đơn vị dự đoán (Entity):** Mỗi đối tượng độc lập là một **khách hàng (`partner_id`)** (một hợp đồng/chu kỳ đại diện tại thời điểm chốt quan sát `as_of_date`, hoặc gom nhóm nghiêm ngặt theo `partner_id` khi chia tập).
- **Sàn cỡ mẫu bắt buộc:** Tối thiểu **2.000 đối tượng độc lập (`partner_id` duy nhất)** còn lại **sau khi loại các mẫu bị censor**.

---

## 2. Định nghĩa nhãn & Censoring sau Grace Window

Gọi:
- $T_{\text{end}}$ (`period_end_date`): ngày kết thúc chu kỳ hiện tại của hợp đồng.
- $H$ (`horizon_days`, mặc định **30 ngày**): khoảng dự đoán trước ngày hết hạn.
- $T_{\text{cutoff}} = T_{\text{end}} - H$ (`as_of_date`): thời điểm cắt dữ liệu để sinh đặc trưng đầu vào (**mọi feature chỉ được lấy $\le T_{\text{cutoff}}$**).
- $W$ (`grace_window_days`, mặc định **14 ngày**): cửa sổ ân hạn sau $T_{\text{end}}$ cho phép khách thanh toán/gia hạn muộn.
- $T_{\text{obs}}$ (`observation_end_date`): ngày chốt dữ liệu gần nhất có trong hệ thống (snapshot date).
- $T_{\text{renew}}$ (`renewed_at`): ngày ghi nhận gia hạn hợp lệ (nếu có).

### Quy tắc gán nhãn nhị phân (`label_non_renewal`)

Kiểm tra **đủ cửa sổ quan sát trước**, rồi mới xét kết quả gia hạn (tránh selection bias từ các mẫu gia hạn sớm):

| Điều kiện | Trạng thái | Nhãn `label_non_renewal` | Đưa vào Train/Val/Test? |
|---|---|---|---|
| **Chưa đủ cửa sổ quan sát:** $T_{\text{obs}} < T_{\text{end}} + W$ | **Right-censored** (`is_censored = 1`) | `null` (không gán nhãn) | **Không** (lưu riêng vào `censored.csv` để thống kê, không gán nhãn giả `0` hay `1`) |
| Đã đủ quan sát ($T_{\text{obs}} \ge T_{\text{end}} + W$) **và** có gia hạn với $T_{\text{renew}} \le T_{\text{end}} + W$ | Đã quan sát — **Gia hạn** | `0` | Có |
| Đã đủ quan sát ($T_{\text{obs}} \ge T_{\text{end}} + W$) **và** không có gia hạn hợp lệ | Đã quan sát — **Không gia hạn** | `1` | Có |

> **Lý do bắt buộc censor:** Nếu gán nhãn `0` (gia hạn) hoặc `1` (không gia hạn) cho các hợp đồng chưa đi hết $T_{\text{end}} + W$ sẽ gây **label bias / right-censoring leakage**.

---

## 3. Schema đầu vào & Quy tắc chống rò rỉ dữ liệu (Anti-Leakage)

### 3.1. Nhóm đặc trưng hợp lệ (chỉ tính từ sự kiện $\le T_{\text{cutoff}}$)

| Nhóm | Cột đặc trưng | Mô tả |
|---|---|---|
| **RFM** | `recency_days` | Số ngày từ giao dịch/tương tác gần nhất đến $T_{\text{cutoff}}$ |
| **RFM** | `frequency_90d` | Số lần sử dụng / hoạt động / hóa đơn trong 90 ngày trước $T_{\text{cutoff}}$ |
| **RFM** | `monetary_total` | Tổng doanh thu tích lũy của khách hàng tính đến $T_{\text{cutoff}}$ |
| **Hợp đồng** | `plan_tier` | Hạng gói (`basic`, `standard`, `pro`, `enterprise`) |
| **Hợp đồng** | `billing_cycle_days` | Chu kỳ thanh toán (30 / 90 / 365 ngày) |
| **Hợp đồng** | `mrr_amount` | Giá trị định kỳ quy đổi theo tháng |
| **Hợp đồng** | `tenure_months` | Số tháng đã gắn bó tính đến $T_{\text{cutoff}}$ |
| **Hợp đồng** | `auto_renew_enabled` | Cờ bật tự động gia hạn tại thời điểm $T_{\text{cutoff}}$ (0/1) |
| **Hành vi & Thanh toán** | `late_payments_180d` | Số lần thanh toán trễ trong 180 ngày trước $T_{\text{cutoff}}$ |
| **Hành vi & Thanh toán** | `support_tickets_90d` | Số ticket hỗ trợ/khiếu nại trong 90 ngày trước $T_{\text{cutoff}}$ |
| **Hành vi & Thanh toán** | `usage_ratio_30d_vs_90d` | Tỷ lệ mức sử dụng 30 ngày gần nhất so với trung bình 90 ngày |
| **Hành vi & Thanh toán** | `plan_downgrades_180d` | Số lần hạ gói trong 180 ngày trước $T_{\text{cutoff}}$ |

### 3.2. Các cột bị CẤM đưa vào model (Target / Post-cutoff Leakage)

- `renewed_at`, `renewal_order_id`, `cancel_date`, `cancel_reason`
- `final_state_after_grace`, `payment_status_after_end`
- `partner_id`, `subscription_id` (chỉ dùng để đối chiếu & kiểm tra disjoint, **không** đưa vào vector đặc trưng)

### 3.3. Quy tắc chia tập (Split chống leakage)

1. **Temporal Split theo `period_end_date`:** Sắp xếp toàn bộ mẫu đã gán nhãn theo thời gian tăng dần:
   - **Train:** 70% đầu (quá khứ)
   - **Validation:** 15% giữa (chọn siêu tham số & ngưỡng quyết định)
   - **Test:** 15% cuối (đánh giá cuối cùng, **không đụng tới** khi tuning)
2. **Entity-Disjoint Isolation (`partner_id`):**
   - Mỗi `partner_id` chỉ xuất hiện ở **duy nhất 1 tập** (`Train ∩ Val = ∅`, `Train ∩ Test = ∅`, `Val ∩ Test = ∅`).
   - Kiểm tra tự động bằng assert trong `src/prepare_ods22.py` và ghi kết quả kiểm tra vào `data_manifest.json`.
3. **Fit tiền xử lý chỉ trên Train:**
   - Imputer, StandardScaler, OneHotEncoder chỉ gọi `.fit(X_train)` rồi `.transform(X_val)`, `.transform(X_test)`.
4. **Hạt giống cố định:** `RANDOM_SEED = 42`.

---

## 4. Nguồn dữ liệu & Manifest (`data_manifest.json`)

Mỗi lần chạy `src/prepare_ods22.py`, hệ thống tự sinh `data/processed/data_manifest.json` ghi lại:
- `source_type`: `"odoo_export"` (dữ liệu thật / dữ liệu từ Odoo) hoặc `"synthetic_demo"` (dữ liệu mô phỏng chạy thử pipeline — phải ghi rõ nguồn, **không** báo cáo nhầm là dữ liệu thật).
- `observation_end_date`, `horizon_days`, `grace_window_days`, `random_seed`.
- Tổng số bản ghi thô, số mẫu bị **censor** (lưu riêng `censored.csv`), tổng số **đối tượng độc lập (`unique_partners`)** có nhãn (bắt buộc $\ge 2.000$).
- Số dòng, số `partner_id` duy nhất, khoảng thời gian `period_end_date`, tỷ lệ lớp dương (`non_renewal_rate`) của từng tập `train` / `val` / `test`.
- Kết quả kiểm tra tự động `leakage_checks`:
  - `min_entities_2000_passed`
  - `entity_disjoint_passed`
  - `temporal_order_passed`
  - `no_censored_in_splits_passed`
  - `no_forbidden_columns_passed`
- Mã băm **SHA-256** của toàn bộ file CSV đầu ra để truy vết phiên bản.

---

## 5. Tiêu chí đánh giá & Thiết kế đối chứng cho ODS-23

Cùng sử dụng **đúng bộ split** (`data/processed/train.csv`, `val.csv`, `test.csv`) và **cùng tập cột đặc trưng** ở mục 3.1:

- **Baseline 1 (`ODS-23`):** Logistic Regression trên bộ đặc trưng RFM + hợp đồng (có chuẩn hóa `StandardScaler` + `OneHotEncoder` fit trên Train, `class_weight="balanced"`).
- **Baseline 2 (`ODS-23`):** Đối chứng thứ hai — `RandomForestClassifier` (hoặc `HistGradientBoostingClassifier` / RFM Rule-based score) chạy trên **cùng split và cùng input**.
- **Chỉ số đánh giá bắt buộc:**
  - **PR-AUC** (Average Precision — chỉ số chính cho bài toán dự đoán không gia hạn lệch lớp)
  - **ROC-AUC**
  - **F1-score**, **Precision**, **Recall** (chọn ngưỡng tối ưu F1 trên **Validation**, áp dụng cố định lên **Test**)
  - **Brier Score** (đo độ hiệu chuẩn xác suất để phục vụ hiển thị độ tin cậy trên UI duyệt ở `ODS-26`)
