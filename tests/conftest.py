# tests/conftest.py — Stub các thư viện ML nặng (torch/transformers/peft/open_clip_torch/einops)
# TRƯỚC KHI bất kỳ module app.* nào được import, vì các service (VectorSearchService qua
# app/infrastructure/embedding/encoders.py) import chúng ở mức module dù sandbox test này không
# cần load model thật (chỉ test logic fusion/filter/CRUD, không test suy luận embedding).
#
# Đây là điều kiện tiên quyết để có thể `import app.handler.router`,
# `app.application.services.hybrid_search_service`, v.v. mà không cần cài đặt CUDA/torch đầy đủ
# trong môi trường sandbox này (môi trường thật của người dùng có đủ các thư viện này).
#
# LƯU Ý: khối stub này phải nằm ở top-level của conftest.py (không phải trong 1 fixture) để chạy
# NGAY khi pytest nạp conftest, tức là trước khi nó collect (import) bất kỳ file test_*.py nào.
import os
import sys
import types

_STUB_MODULES = ("torch", "transformers", "peft", "open_clip_torch", "einops")

if not all(name in sys.modules for name in _STUB_MODULES) and os.environ.get("AIC_TESTS_NO_STUB") != "1":
    torch_stub = types.ModuleType("torch")
    torch_stub.Tensor = object
    torch_stub.float16 = "float16"
    torch_stub.float32 = "float32"
    torch_stub.cuda = types.SimpleNamespace(is_available=lambda: False)
    torch_stub.no_grad = lambda: (lambda f: f)
    torch_stub.load = lambda *a, **k: None
    torch_stub.nn = types.ModuleType("torch.nn")
    torch_stub.nn.Module = object
    sys.modules.setdefault("torch", torch_stub)
    sys.modules.setdefault("torch.nn", torch_stub.nn)

    for name in ("transformers", "peft", "open_clip_torch", "einops"):
        sys.modules.setdefault(name, types.ModuleType(name))

# Đảm bảo project root (nơi có package `app`) nằm trong sys.path khi pytest được gọi từ thư mục
# khác, hoặc khi rootdir tự động của pytest không khớp.
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)
