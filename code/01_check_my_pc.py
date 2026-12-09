"""01-4. 내 컴퓨터로 어떤 크기의 모델을 돌릴 수 있을까? — 사양 확인과 메모리 어림 계산

모델 메모리(GB) ≈ 매개변수 수(B = 10억 개 단위) × 비트 수 ÷ 8 × 여유 배수
여유 배수 1.2는 실행기·문맥(KV 캐시) 등을 대략 반영한 가정값입니다. 실제 사용량은 문맥 길이와 실행기에 따라 더 늘어날 수 있습니다.
표준 라이브러리만 씁니다 (Linux·macOS·Windows).
"""
import os
import platform
import shutil
import subprocess

OVERHEAD = 1.2


def total_ram_gb() -> float:
    try:                                                    # Linux·macOS
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3
    except (ValueError, OSError, AttributeError):           # Windows
        import ctypes

        class MEM(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong)] + [(f"x{i}", ctypes.c_ulonglong) for i in range(6)]
        m = MEM(); m.dwLength = ctypes.sizeof(MEM)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.ullTotalPhys / 1024**3


def nvidia_gpu() -> str:
    if not shutil.which("nvidia-smi"):
        return "없음 (nvidia-smi 없음)"
    out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                         capture_output=True, text=True).stdout.strip()
    return out or "확인 실패"


def need_gb(billion: float, bits: int) -> float:
    return billion * bits / 8 * OVERHEAD


ram = total_ram_gb()
print("내 컴퓨터")
print(f"   운영체제   {platform.system()} {platform.machine()}")
print(f"   CPU 코어   {os.cpu_count()}개")
print(f"   메모리     {ram:.1f} GB")
print(f"   NVIDIA GPU {nvidia_gpu()}")
print(f"   애플 실리콘 {'예' if platform.system() == 'Darwin' and platform.machine() == 'arm64' else '아니오'}")

budget = ram * 0.6        # 운영체제와 다른 프로그램 몫을 남기고 60%만 쓴다고 가정
print(f"\n모델에 쓸 수 있다고 볼 메모리: {budget:.1f} GB (전체의 60% 가정)\n")
print("필요 메모리 어림값 (GB)          16비트   8비트   4비트")
for b in (1, 3, 7, 14, 32, 70):
    cells = []
    for bits in (16, 8, 4):
        g = need_gb(b, bits)
        cells.append(f"{g:6.1f}{'✓' if g <= budget else ' '}")
    print(f"   {b:>3}B (매개변수 {b * 10:>3}억 개)  " + "  ".join(cells))
print("\n✓ = 이 컴퓨터 메모리 안에 들어갈 것으로 보이는 조합 (GPU가 있으면 GPU 메모리 기준으로 다시 봅니다)")
