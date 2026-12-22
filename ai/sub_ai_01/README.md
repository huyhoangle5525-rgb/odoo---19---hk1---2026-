# SUB-AI-01 — Dự đoán không gia hạn gói đăng ký (ODS-22 & ODS-23)

Thư mục này chứa bộ khung hoàn chỉnh cho phần việc **TV4 (Vinh)** trong Epic **ODS-4**:

- `experiment_protocol.md`: Tài liệu protocol G0/G1 (định nghĩa nhãn sau grace window, right-censoring, sàn ≥ 2.000 đối tượng độc lập, split chống leakage, manifest, metrics).
- `src/prepare_ods22.py`: Script chạy **ODS-22** (chỉ dùng thư viện chuẩn Python — không cần cài thêm package). Hỗ trợ chạy với file CSV export từ Odoo thật (`--input`) hoặc tạo dữ liệu mô phỏng chuẩn schema Odoo (`--generate-demo`) để kiểm thử pipeline.
- `src/train_baselines_ods23.py`: Script chạy **ODS-23** (2 baseline: Logistic Regression/RFM và Random Forest trên cùng bộ split & input features).

## Cách chạy từ đầu trên Windows

### Bước 1: Cài Python (nếu máy chưa có)
Mở PowerShell và chạy:
```powershell
winget install Python.Python.3.12
```
Sau đó mở cửa sổ PowerShell mới và kiểm tra `python --version`.

### Bước 2: Chạy ODS-22 (tạo tập dữ liệu, gán nhãn, censor, split chống leakage và `data_manifest.json`)
- **Chạy thử với dữ liệu mô phỏng (2.600 đối tượng → sau khi censor vẫn > 2.000 đối tượng độc lập):**
```powershell
python src/prepare_ods22.py --generate-demo --n-entities 2600 --obs-date 2026-12-22 --grace-days 14
```
- **Hoặc chạy trên file CSV export từ Odoo thật (khi nhóm có dữ liệu):**
```powershell
python src/prepare_ods22.py --input data/raw/odoo_subscriptions.csv --obs-date 2026-12-22 --grace-days 14
```

Kết quả sinh ra trong `data/processed/`:
- `train.csv`, `val.csv`, `test.csv` (chia theo thời gian `period_end_date`, `partner_id` không trùng giữa các tập, không chứa cột leakage)
- `censored.csv` (các mẫu chưa đủ quan sát sau grace window)
- `data_manifest.json` (SHA-256, đếm số đối tượng độc lập, tỷ lệ nhãn, kiểm tra leakage)

### Bước 3: Chạy ODS-23 (Hai baseline trên cùng split & input)
```powershell
pip install -r requirements.txt
python src/train_baselines_ods23.py
```
Kết quả lưu tại `reports/baselines_metrics.json`.

### Bước 4: Đẩy lên GitHub đúng quy ước nhánh
```powershell
git checkout -b feature/ODS-22-data-protocol
git add .
git commit -m "ODS-22 Them experiment_protocol, script prepare data va manifest"
git push -u origin feature/ODS-22-data-protocol
```
