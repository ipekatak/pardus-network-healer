"""Arayüzde görünen tüm metinler.

Kullanılabilirlik çalışmasında metinleri değiştirmek için yalnızca bu dosyayı
düzenlemek yeterli olsun diye hepsi burada toplandı.

İlkeler (ara rapor Bölüm 4):
  * Kullanıcıdan teknik seçim istenmez; yalnızca sonucu tek cümleyle
    açıklanmış onay/iptal istenir.
  * Ana mesaj teknik terim yerine "ne oluyor"u söyler; teknik ayrıntı
    "Ayrıntılar" altındadır.
  * Onarım çözmediyse asla "başarılı" denmez.
"""

from network_healer.common import contract as c

APP_NAME = "Ağ Onarım Asistanı"
APP_NAME_EN = "Network Healer"

# --- Ana ekran ---------------------------------------------------------------
LAYER_NAMES = {
    c.LAYER_LINK: "Ağ bağlantısı",
    c.LAYER_IP: "IP adresi",
    c.LAYER_GATEWAY: "Ağ geçidi (modem)",
    c.LAYER_DNS: "Ad çözümleme (DNS)",
    c.LAYER_INTERNET: "İnternet erişimi",
}

LAYER_HINTS = {
    c.LAYER_LINK: "Kablo veya Wi-Fi bağlantısı",
    c.LAYER_IP: "Ağın bilgisayara verdiği adres (DHCP)",
    c.LAYER_GATEWAY: "Yerel ağın dışarı açılan kapısı",
    c.LAYER_DNS: "Site adlarını adrese çevirme",
    c.LAYER_INTERNET: "Dış sitelere bağlanabilme",
}

LAYER_STATUS = {
    c.LAYER_OK: "Çalışıyor",
    c.LAYER_FAIL: "Sorun burada",
    c.LAYER_SKIPPED: "Denetlenmedi",
    c.LAYER_UNKNOWN: "Belirsiz",
}

STATUS_OK_TITLE = "Ağ sağlıklı"
STATUS_OK_TEXT = "İnternet bağlantınız çalışıyor."

STATUS_CHECKING_TITLE = "Ağ denetleniyor…"
STATUS_CHECKING_TEXT = "Bağlantı katman katman sınanıyor."

STATUS_UNKNOWN_TITLE = "Durum belirlenemedi"
STATUS_UNKNOWN_TEXT = "Bazı denetimler zaman aşımına uğradı. Yeniden denetlemeyi deneyin."

STATUS_SERVICE_DOWN_TITLE = "Teşhis servisi çalışmıyor"
STATUS_SERVICE_DOWN_TEXT = ("Ağın durumu denetlenemiyor ve onarım yapılamıyor. "
                            "Bilgisayarı yeniden başlatın ya da bir yöneticiye başvurun.")

# Arıza başlığı ve tek cümlelik açıklama (katmana göre)
FAULT_TITLES = {
    c.LAYER_LINK: "Ağ bağlantısı yok",
    c.LAYER_IP: "IP adresi alınamadı",
    c.LAYER_GATEWAY: "Modeme ulaşılamıyor",
    c.LAYER_DNS: "DNS yanıt vermiyor",
    c.LAYER_INTERNET: "İnternete çıkılamıyor",
}

FAULT_TEXTS = {
    c.LAYER_LINK: "Bilgisayar kablolu ya da kablosuz bir ağa bağlı değil.",
    c.LAYER_IP: "Ağa bağlısınız ama ağ bu bilgisayara adres vermedi.",
    c.LAYER_GATEWAY: "Ağa bağlısınız ama modem ya da ağ geçidi yanıt vermiyor.",
    c.LAYER_DNS: ("Ağ geçidine ulaşılıyor ama site adları adrese çevrilemiyor; "
                  "sayfalar bu yüzden açılmıyor."),
    c.LAYER_INTERNET: "Yerel ağ çalışıyor ama dış sitelere bağlanılamıyor.",
}

LAST_CHECK = "Son denetim: {time}"
LAST_CHECK_NEVER = "Henüz denetlenmedi"
DETAILS_SHOW = "Ayrıntıları göster"
DETAILS_HIDE = "Ayrıntıları gizle"

BTN_RECHECK = "Yeniden Denetle"
BTN_REPAIR = "Ağ Onar"
TIP_REPAIR_DISABLED_OK = "Ağ sağlıklı; onarım gerekmiyor."
TIP_REPAIR_DISABLED_SERVICE = "Servis çalışmadığı için onarım yapılamıyor."
TIP_REPAIR = "Sorunlu katmana uygun adımları en hafifinden başlayarak uygular."

MOCK_BANNER_SHORT = "SAHTE SERVİS"
MOCK_BANNER = "SAHTE SERVİS (mock) — gerçek ağa dokunulmuyor."
MOCK_SCENARIO = "Senaryo:"

# --- Onarım penceresi --------------------------------------------------------
REPAIR_TITLE = "Ağ onarılıyor"
REPAIR_TITLE_DONE = "Onarım bitti"   # sonuç ne olursa olsun; ayrıntı sonuç kutusunda
REPAIR_INTRO = "Adımlar en hafifinden başlayarak uygulanır; her adımdan sonra ağ yeniden denetlenir."

STEP_NAMES = {
    c.STEP_DNS_RELOAD: "DNS ayarlarını yenile",
    c.STEP_REACTIVATE: "Bağlantıyı yeniden kur",
    c.STEP_NM_RESTART: "Ağ hizmetini yeniden başlat",
}

STEP_NOTES = {
    c.STEP_DNS_RELOAD: "",
    c.STEP_REACTIVATE: "Bağlantı birkaç saniye kesilebilir.",
    c.STEP_NM_RESTART: "Onayınız istenir.",
}

STEP_STATE_PENDING = "Bekliyor"
STEP_STATE_RUNNING = "Uygulanıyor…"
STEP_STATE_WAITING = "Onayınız bekleniyor"
STEP_STATE_OK = "Sorunu çözdü"
STEP_STATE_FAIL = "Sorun sürüyor"
STEP_STATE_SKIPPED = "Uygulanmadı"
STEP_STATE_NOT_NEEDED = "Gerek kalmadı"

ROLLBACK_RUNNING = "Önceki ayarlar geri yükleniyor…"
STARTING = "Onarım başlatılıyor…"
ELAPSED = "Geçen süre: {seconds} sn"

BTN_CANCEL = "İptal"
BTN_CLOSE = "Kapat"

# --- Onay pencereleri ------------------------------------------------------
CONFIRM_NM_TITLE = "Ağ hizmeti yeniden başlatılsın mı?"
CONFIRM_NM_TEXT = ("Tüm ağ bağlantıları (VPN dahil) birkaç saniyeliğine kesilecek; "
                   "VPN'e yeniden bağlanmanız gerekebilir.")
CONFIRM_NM_INFO = "Daha hafif adımlar sorunu çözmedi. Bu, denenecek son adımdır."
CONFIRM_NM_YES = "Yeniden Başlat"
CONFIRM_NM_NO = "İptal"

CONFIRM_CANCEL_TITLE = "Onarım durdurulsun mu?"
CONFIRM_CANCEL_TEXT = "Yapılan değişiklikler geri alınacak ve ağ, onarımdan önceki ayarlarına dönecek."
CONFIRM_CANCEL_YES = "Durdur ve Geri Al"
CONFIRM_CANCEL_NO = "Onarıma Devam Et"

# --- Onarım sonuçları ------------------------------------------------------
RESULT_TITLES = {
    c.OUTCOME_FIXED: "Ağ onarıldı",
    c.OUTCOME_NOT_FIXED: "Onarım sorunu çözemedi",
    c.OUTCOME_CANCELLED: "Onarım durduruldu",
    c.OUTCOME_DECLINED: "Ağ hizmeti yeniden başlatılmadı",
    c.OUTCOME_ROLLED_BACK: "Onarım geri alındı",
    c.OUTCOME_NOT_AUTHORIZED: "Onarım için yetki alınamadı",
    c.OUTCOME_ERROR: "Onarım tamamlanamadı",
}

RESULT_TEXTS = {
    c.OUTCOME_FIXED: "İnternet erişimi geri geldi ({seconds} sn). Sorunu çözen adım: {step}.",
    c.OUTCOME_NOT_FIXED: ("Tüm adımlar denendi ama sorun sürüyor: {fault}. Sorun bu bilgisayarın "
                          "dışında olabilir (modem, okul ağı). Bir yöneticiye ya da BT "
                          "sorumlusuna başvurun."),
    c.OUTCOME_CANCELLED: "Ağ, onarımdan önceki ayarlarına döndürüldü.",
    c.OUTCOME_DECLINED: ("Daha hafif adımlar sorunu çözmedi. İsterseniz daha sonra "
                         "“Ağ Onar” ile yeniden deneyebilirsiniz."),
    c.OUTCOME_ROLLED_BACK: ("Bir onarım adımı bağlantıyı kötüleştirdi; ağ önceki ayarlarına "
                            "döndürüldü. Sorun sürüyor."),
    c.OUTCOME_NOT_AUTHORIZED: ("Bu hesabın ağ ayarlarını değiştirme izni yok. "
                               "Bir yöneticiye başvurun."),
    c.OUTCOME_ERROR: "Beklenmeyen bir hata oluştu. Ayrıntı: {message}",
}

BUSY_TEXT = "Zaten bir onarım sürüyor."
SERVICE_LOST_TEXT = "Servisle bağlantı koptu."
