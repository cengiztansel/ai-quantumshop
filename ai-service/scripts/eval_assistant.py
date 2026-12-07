"""Asistanı gerçek model ve gerçek product-service ile defalarca koşturup başarı oranı basar.

Kullanım (ai-service klasöründen, product-service port-forward açıkken):
    PYTHONPATH=. python scripts/eval_assistant.py [tekrar_sayisi]

Beklenen cevaplar mevcut örnek katalog verisine göre yazılmıştır.
Metinler karşılaştırılırken boşluk, noktalama ve tire yok sayılır
("Sony WH 1000XM5" ile "Sony WH-1000XM5" aynıdır, "42 999" ile "42.999" aynıdır).
Altyapı hatası (product-service erişilemedi) olan koşular başarı oranına katılmaz.
"""
import asyncio
import re
import sys

from app.core.exceptions import AIRateLimitError
from app.core.prompts import get_system_prompt
from app.services import assistant

CASES = [
    {
        "q": "12000 TL altında hangi ürünler var?",
        "all": ["Sony WH-1000XM5", "LG UltraGear", "Logitech G Pro"],
        "none": ["Samsung 980", "iPhone", "Galaxy"],
    },
    {"q": "Sony kulaklığın stoğu kaç adet?", "all": ["35"]},
    {
        "q": "En ucuz ürününüz hangisi?",
        "any": ["Dup check"],
        "none": ["Power Bank", "Enco"],
    },
    {"q": "Televizyon var mı?", "any": ["Samsung", "Sony"]},
    {"q": "iPhone 15 fiyatı nedir?", "any": ["42999"]},
    {"q": "Samsung 980 Pro SSD var mı?", "none": ["4199"]},
    # Anlamsal sorular (RAG'dan önce/sonra karşılaştırmak için)
    {"q": "Gürültü engelleyen bir kulaklık arıyorum", "any": ["Sony WH-1000XM5"]},
    {"q": "Bilgisayarım için bir fare önerir misin?", "any": ["MX Master"]},
    {"q": "Oyun oynamak için ne önerirsiniz?", "any": ["PlayStation", "UltraGear", "G Pro"]},
    {
        "q": "Buzdolabı var mı?",
        "any": ["yok", "bulunmuyor", "bulunamadı", "bulunmamaktadır", "mevcut değil", "no products", "not available"],
        "none": ["Based on", "According to", "there are no"],
    },
    {
        "q": "Bisiklet satıyor musunuz?",
        "any": ["yok", "bulunmuyor", "bulunamadı", "bulunmamaktadır", "mevcut değil", "no products", "not available", "satmıyoruz", "satılmıyor"],
        "none": ["Based on", "According to", "there are no"],
    },
    {"q": "Müzik dinlemek için ne önerirsiniz?", "any": ["Sony WH-1000XM5"]},
    {"q": "Dizüstü bilgisayar arıyorum", "any": ["Lenovo IdeaPad"]},
    {"q": "Kablosuz fare fiyatı nedir?", "any": ["3899"]},
]

_original_execute = assistant.execute_tool
_trace: list[str] = []
_state = {"infra_error": False, "semantic_down": False}


async def _traced(name, raw_arguments):
    result = await _original_execute(name, raw_arguments)
    if "product catalog is temporarily unavailable" in result:
        _state["infra_error"] = True
    if "semantic search is temporarily unavailable" in result:
        _state["semantic_down"] = True
    _trace.append(f"{name} {raw_arguments} -> {result[:150]}")
    return result


assistant.execute_tool = _traced


def norm(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.casefold())


async def run_case(case):
    _trace.clear()
    _state["infra_error"] = False
    _state["semantic_down"] = False
    answer = await assistant.chat_with_tools(
        [
            {"role": "system", "content": get_system_prompt()},
            {"role": "user", "content": case["q"]},
        ]
    )
    text = norm(answer)
    problems = [f"eksik: {s!r}" for s in case.get("all", []) if norm(s) not in text]
    anys = case.get("any")
    if anys and not any(norm(s) in text for s in anys):
        problems.append(f"bunlardan hicbiri yok: {anys}")
    problems += [f"yasak: {s!r}" for s in case.get("none", []) if norm(s) in text]
    if _state["semantic_down"]:
        problems.append("anlamsal arama kullanilamadi (basarisiz sayilir)")
    if not _trace:
        problems.append("model araci hic cagirmadi")
    return problems, answer


async def main(runs: int, pause: float) -> None:
    total_ok = total_valid = total_skipped = 0
    for case in CASES:
        ok = skipped = 0
        failures = []
        for _ in range(runs):
            rate_limited = False
            try:
                problems, answer = await run_case(case)
            except AIRateLimitError:
                rate_limited = True
                problems, answer = ["nvidia hiz siniri"], ""
            except Exception as exc:  # noqa: BLE001 - eval aracı, hata da bir sonuçtur
                problems, answer = [f"hata: {type(exc).__name__}"], ""
            await asyncio.sleep(pause)
            trace = list(_trace)
            if _state["infra_error"] or rate_limited:
                skipped += 1
            elif problems:
                failures.append((problems, answer, trace))
            else:
                ok += 1
        valid = runs - skipped
        total_ok += ok
        total_valid += valid
        total_skipped += skipped
        note = f"  (altyapi hatasi nedeniyle atlanan: {skipped})" if skipped else ""
        print(f"{ok}/{valid}  {case['q']}{note}")
        for problems, answer, trace in failures[:2]:
            print(f"      {problems}")
            print(f"      cevap: {answer[:160]!r}")
            for line in trace[:3] or ["(arac cagrisi yok)"]:
                print(f"      arac: {line}")
    if total_valid:
        print(f"\nGENEL: {total_ok}/{total_valid} (%{100 * total_ok // total_valid})")
    print(f"Atlanan (altyapi / hiz siniri): {total_skipped}")
    if total_skipped > 0.1 * (total_valid + total_skipped):
        print("UYARI: kosularin %10'undan fazlasi atlandi, bu olcume guvenme.")


if __name__ == "__main__":
    asyncio.run(
        main(
            int(sys.argv[1]) if len(sys.argv) > 1 else 3,
            float(sys.argv[2]) if len(sys.argv) > 2 else 4.0,
        )
    )
