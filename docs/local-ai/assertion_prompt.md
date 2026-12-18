# Local AI için: mevcut assertion modülünü asl_testing'e bağlamak (dal `v2.3-adapter-impl`)

Bu dosyayı olduğu gibi yerel AI'a ver. Amaç: altyapının doğrulama kayıtları (verify_*, CRC, sayaç, kural ihlali)
raporda, şirketteki mevcut assertion modülünün (`assert_expansion`) ve conftest'in yazdığı kayıtlarla **aynı
biçimde** görünsün; altyapı bu modülü tanımasın, rapor biçimi ve step / soft_step mantığı değişmesin.

## Bağlam (repoda hazır olanlar)

- `asl_testing/testing/verify.py`: `verify_equal/not_equal/in/approx/between/less/greater/true/false(actual,
  expected, name)` hata olunca durur (AssertionError); `soft_verify_*` hatayı kaydeder, test sonunda FAILED yapar.
- `asl_testing/testing/log.py`: tek loglama noktası. Her doğrulama bir `Check(name, op, expected, actual, passed,
  soft, detail)` olarak `log.check()`'e gider; **sink**'ler biçimi belirler. Hazır: `DefaultSink` (`CHECK ... ->
  PASSED`), `ExpansionSink` (EXPECTED / ACTUAL / RESULT, tam metin henüz tahmin). `log.use(sink1, sink2)` conftest'te.
- Bench'in kendi kayıtları (bozuk paket / CRC, kural ihlali, RX zaman aşımı) da aynı `log`'dan geçer.
- `asl_testing/testing/spec.py`: `@spec` satırları (`spec_mod.use_format(...)` ile biçim değişir).
- pytest eklentisi `asl_testing.testing.pytest_plugin` (pytest.ini `addopts = -p ...`): soft hatalar → FAILED.
- Ayrıntı: `docs/USAGE.md`, `docs/local-ai/uts_adapter.md` bölüm 7c ve 7h.

## Senden istenen

1. Şirketin `assert_expansion.py` modülünü ve projenin `conftest.py`'sini oku (repoya KOPYALAMA, şirket kodu).
   Şunları çıkar:
   - `assert actual(x) == y, "açıklama"` satırının log'a tam olarak ne yazdığı (her satırın metni, logger adı, seviye).
   - `step` ve `soft_step`'in nasıl çalıştığı: hata durumunda ne yazılıyor, test duruyor mu, raporda adım nasıl
     kapanıyor.
   - `@pytest.mark.requirement` / `description` marker'larının log satır biçimi.
2. Seçenekleri değerlendir ve birini öner (gerekçesiyle):
   - **A. Yalnızca biçim:** projede (asl_testing içinde DEĞİL) bir `Sink` alt sınıfı; `write_check` mevcut modülle
     birebir aynı satırları yazar. `log.use(BizimSink(logger))`.
   - **B. A + step uyumu:** `verify_*` (AssertionError) `step` / `soft_step` içinde mevcut assert gibi davranıyor mu?
     Davranmıyorsa neden ve sink / conftest tarafında nasıl düzeltilir (altyapıyı değiştirmeden).
   - **C. Başka bir yol** (ör. modülün kendi kayıt fonksiyonunu sink içinden çağırmak) daha sade ise onu anlat.
3. Seçtiğin yolu yaz, `@spec` biçimini de marker satırlarıyla eşleştir (`spec_mod.use_format`).
4. Kanıt: tek bir testte yan yana
   - `assert actual(1) == 2, "deneme"` (mevcut) ve `verify_equal(1, 2, "deneme")` (altyapı),
   - `soft_step` içinde ikisinin soft hali,
   - `@pytest.mark.requirement("SRS-1")` ve `@spec(requirements=["SRS-1"])`.
   `pytest --report-html --keep-json` ile koş; JSON'da ilgili satırları göster. Raporda aynı görünmeliler.

## Kurallar

- `asl_testing/` altında değişiklik yapma. Gerekli görürsen ne ve neden diye ayrı bir liste olarak raporla.
- Şirket modülünü repoya koyma; bağlantı projenin conftest'inde / proje klasöründe.
- Tahmin etme: bulamadığın şeyi "kullanıcıya soruldu" diye işaretle.

## Teslim

Kısa rapor: bulunan biçimler (örnek satırlarla), seçilen yol ve gerekçe, yazılan dosyalar, kanıt çıktısı, altyapıda
değişmesi gerektiğini düşündüğün noktalar (varsa).
