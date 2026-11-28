"""Teşhis motoru — sorumlu: Defne Saracel.

Giriş noktası: `run_diagnosis()` → `contract.DiagnosisReport`
Komut satırından denemek için: `python3 -m network_healer.diagnosis`

Sözleşme (docs/CONTRACT.md §2):
  * Katmanlar contract.LAYERS sırasıyla sınanır.
  * İlk başarısız katman `failed_layer` olur; sonrakiler `skipped`.
  * Zaman aşımına uğrayan yoklama `unknown` döner.
  * Toplam süre hedefi ≤ 5 sn (ara rapor Bölüm 5).
"""

from .engine import run_diagnosis  # noqa: F401
