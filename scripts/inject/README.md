# Hata enjeksiyonu betikleri — Defne

Her arıza için bir `boz` ve bir `onar` betiği; her çalıştırma `network_healer/common/eventlog.py`
biçiminde `/var/log/network-healer/inject.jsonl` dosyasına `{"component": "inject", "event": "fault_injected", "fault": "dns"}`
satırı yazmalı. Teşhis süresi = arayüzdeki `fault_shown.ts − fault_injected.ts` (docs/CONTRACT.md §4).

**Yalnızca Pardus VM'de, snapshot alındıktan sonra çalıştırın.**
