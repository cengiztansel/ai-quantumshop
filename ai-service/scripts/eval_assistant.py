"""Asistanı gerçek model ve gerçek product-service ile defalarca koşturup başarı oranı basar.

Kullanım (ai-service klasöründen, product-service port-forward açıkken):
    PYTHONPATH=. python scripts/eval_assistant.py [tekrar_sayisi]

Beklenen cevaplar mevcut örnek katalog verisine göre yazılmıştır.
"""
import asyncio
import sys

from app.core.prompts import SHOP_ASSISTANT_SYSTEM
from app.services.assistant import chat_with_tools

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
    {"q": "iPhone 15 fiyatı nedir?", "any": ["42.999", "42999", "42 999", "42,999"]},
    {"q": "Samsung 980 Pro SSD var mı?", "none": ["4.199", "4199"]},
]


async def run_case(case):
    answer = await chat_with_tools(
        [
            {"role": "system", "content": SHOP_ASSISTANT_SYSTEM},
            {"role": "user", "content": case["q"]},
        ]
    )
    text = answer.casefold()
    problems = [f"eksik: {s!r}" for s in case.get("all", []) if s.casefold() not in text]
    anys = case.get("any")
    if anys and not any(s.casefold() in text for s in anys):
        problems.append(f"bunlardan hicbiri yok: {anys}")
    problems += [f"yasak: {s!r}" for s in case.get("none", []) if s.casefold() in text]
    return problems, answer


async def main(runs: int) -> None:
    total_ok = total = 0
    for case in CASES:
        ok = 0
        failures = []
        for _ in range(runs):
            try:
                problems, answer = await run_case(case)
            except Exception as exc:  # noqa: BLE001 - eval aracı, hata da bir sonuçtur
                problems, answer = [f"hata: {type(exc).__name__}"], ""
            if problems:
                failures.append((problems, answer))
            else:
                ok += 1
        total_ok += ok
        total += runs
        print(f"{ok}/{runs}  {case['q']}")
        for problems, answer in failures[:2]:
            print(f"      {problems}")
            print(f"      cevap: {answer[:160]!r}")
    print(f"\nGENEL: {total_ok}/{total} (%{100 * total_ok // total})")


if __name__ == "__main__":
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 3))
