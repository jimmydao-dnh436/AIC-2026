"""
create_search_indexes.py — Tự động kiểm tra và tạo Atlas Search Indexes cho OCR và ASR trên MongoDB.

Tạo 2 Search Indexes theo chuẩn MongoDB OCR / ASR Search Guide:
1. 'ocr_search' trên trường 'ocr_text' (collection ocr_metadata / ocr)
2. 'asr_search' trên trường 'text' (collection asr_metadata / asr)

⚠️ LƯU Ý QUAN TRỌNG (2026-09-24): Atlas Search ($search, create_search_index,
list_search_indexes) là tính năng CHỈ CÓ trên MongoDB Atlas (cần tiến trình
"mongot" chạy kèm). Container `mongo:7.0` community trong docker-compose.yml
của dự án này (local Docker) KHÔNG có mongot, nên script này sẽ luôn thất bại
ở bước create_search_index()/list_search_indexes() khi chạy nhắm vào MongoDB
local — đây là giới hạn của MongoDB, không phải lỗi của script. Khi dùng
MongoDB local, app/infrastructure/mongodb/mongo_repository.py tự động dùng
fallback tìm kiếm bằng regex (search_ocr/search_asr), không cần index này.
Chỉ chạy script này khi MONGO_SEARCH_URI/MONGODB_URI thực sự trỏ vào một
cụm MongoDB Atlas (cloud) có bật Atlas Search.
"""
import os
import sys
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.operations import SearchIndexModel

load_dotenv()

MONGO_URI = os.getenv("MONGO_SEARCH_URI") or os.getenv("MONGODB_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("MONGO_SEARCH_DB") or os.getenv("MONGODB_DB", "aic-2026")


def main():
    print(f"Connecting to MongoDB at: {MONGO_URI[:45]}...")
    print(f"Target Database: {DB_NAME}\n")

    try:
        try:
            import certifi
            client = MongoClient(MONGO_URI, tlsCAFile=certifi.where(), tlsAllowInvalidCertificates=True, serverSelectionTimeoutMS=8000)
            client.admin.command("ping")
        except Exception:
            client = MongoClient(MONGO_URI, tlsAllowInvalidCertificates=True, serverSelectionTimeoutMS=8000)
            client.admin.command("ping")
    except Exception as e:
        print(f"❌ Không thể kết nối tới MongoDB: {e}")
        sys.exit(1)

    db = client[DB_NAME]
    existing_cols = db.list_collection_names()
    print(f"Các collections hiện có trong database [{DB_NAME}]: {existing_cols}\n")

    # 1. Xác định collection OCR
    ocr_col_name = "ocr_metadata" if "ocr_metadata" in existing_cols else ("ocr" if "ocr" in existing_cols else "frames")
    ocr_col = db[ocr_col_name]
    print(f"--- 1. Cấu hình Atlas Search Index 'ocr_search' trên collection [{ocr_col_name}] ---")

    ocr_index_model = SearchIndexModel(
        definition={
            "mappings": {
                "dynamic": False,
                "fields": {
                    "ocr_text": {
                        "type": "string"
                    }
                }
            }
        },
        name="ocr_search"
    )

    try:
        existing_ocr_indexes = [idx.get("name") for idx in ocr_col.list_search_indexes()]
        print(f"   Search indexes hiện có trên [{ocr_col_name}]: {existing_ocr_indexes}")
        if "ocr_search" in existing_ocr_indexes:
            print("   ✅ Index 'ocr_search' đã tồn tại sẵn!")
        else:
            result = ocr_col.create_search_index(model=ocr_index_model)
            print(f"   🚀 Đã tạo thành công Search Index: {result}")
    except Exception as err:
        print(f"   ⚠️ Không thể tạo qua API (có thể do quyền hạn hoặc môi trường local): {err}")
        print("   💡 Bạn có thể tạo thủ công trên MongoDB Atlas Web Console -> Atlas Search -> Create Index với JSON:")
        print('      { "mappings": { "dynamic": false, "fields": { "ocr_text": { "type": "string" } } } }')

    print()

    # 2. Xác định collection ASR
    asr_col_name = "asr_metadata" if "asr_metadata" in existing_cols else "asr"
    if asr_col_name in existing_cols:
        asr_col = db[asr_col_name]
        print(f"--- 2. Cấu hình Atlas Search Index 'asr_search' trên collection [{asr_col_name}] ---")

        asr_index_model = SearchIndexModel(
            definition={
                "mappings": {
                    "dynamic": False,
                    "fields": {
                        "text": {
                            "type": "string"
                        }
                    }
                }
            },
            name="asr_search"
        )

        try:
            existing_asr_indexes = [idx.get("name") for idx in asr_col.list_search_indexes()]
            print(f"   Search indexes hiện có trên [{asr_col_name}]: {existing_asr_indexes}")
            if "asr_search" in existing_asr_indexes:
                print("   ✅ Index 'asr_search' đã tồn tại sẵn!")
            else:
                result = asr_col.create_search_index(model=asr_index_model)
                print(f"   🚀 Đã tạo thành công Search Index: {result}")
        except Exception as err:
            print(f"   ⚠️ Không thể tạo qua API: {err}")
            print("   💡 Bạn có thể tạo thủ công trên MongoDB Atlas Web Console -> Atlas Search -> Create Index với JSON:")
            print('      { "mappings": { "dynamic": false, "fields": { "text": { "type": "string" } } } }')
    else:
        print(f"⚠️ Không tìm thấy collection ASR '{asr_col_name}' trong database.")

    print("\n🎉 Hoàn tất cấu hình kiểm tra Atlas Search Indexes!")


if __name__ == "__main__":
    main()
