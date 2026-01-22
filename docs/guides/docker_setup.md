# 🚀 Team Brain - Docker Quick Guide

## Hàng ngày (Bật máy lên code tiếp)

```bash
# 1. Start services
docker compose up -d

# 2. Kiểm tra đang chạy
docker compose ps

# 3. Mở docs để test
open http://localhost:8000/docs
```

**Xong!** Code được hot-reload tự động.

---

## Khi nào cần BUILD lại?

| Tình huống | Lệnh |
|------------|------|
| Sửa code Python | ❌ Không cần (hot-reload) |
| Sửa `requirements.txt` | ✅ `docker compose build` |
| Sửa `Dockerfile` | ✅ `docker compose build` |
| Dependencies bị lỗi | ✅ `docker compose build --no-cache` |

---

## Các lệnh thường dùng

```bash
# Xem logs
docker compose logs api -f

# Restart API
docker compose restart api

# Dừng tất cả
docker compose down

# Xóa sạch data Qdrant (cẩn thận!)
docker compose down -v
```

---

## Troubleshooting

**Docker không chạy?**
→ Mở Docker Desktop app trước

**Port 8000 bị chiếm?**
→ `docker compose down` rồi `up` lại
