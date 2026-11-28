"""python3 -m network_healer.diagnosis  → teşhis raporunu JSON olarak yazar."""

from . import run_diagnosis

print(run_diagnosis().to_json())
