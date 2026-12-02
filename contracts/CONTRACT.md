# DevLens API Kontratı (v1, taslak)

Backend (`devlens-backend`, Spring Boot) ile AI servisi (`devlens-ai`, FastAPI) arasındaki JSON sözleşmesi.
Frontend bu kontratı doğrudan görmez, backend'in kendi REST API'sini kullanır.

- **Tek kaynak:** `devlens.schema.json`
- **Örnekler:** `examples/` (her biri şemaya karşı testlenir)
- **Testler:** `tests/test_contract.py`

## Uç noktalar (AI servisi)

| Uç nokta | İstek | Yanıt |
|---|---|---|
| `GET /health` | - | `{"status": "UP"}` |
| `POST /v1/analyze` | `AnalyzeRequest` | `AnalyzeResponse` |
| `POST /v1/patch` | `PatchRequest` | `Patch` |

Hata durumunda HTTP 4xx/5xx ve `Error` gövdesi döner. `retryable: true` ise backend sınırlı sayıda tekrar dener.
Test üretimi (`/v1/tests`) ve test sonucu şeması (`TestRunResult`) Hafta 9'da bu dosyaya eklenecek.

## Kurallar

1. `line_start <= line_end`. Satırlar PR head'indeki **yeni** dosyanın satır numaralarıdır ve diff'te görünen bir satırı kapsar. AI servisi doğrular, backend tekrar kontrol eder.
2. Her yanıt `head_sha` (patch'te `source_sha`) taşır. Backend'deki güncel PR head farklıysa sonuç **stale** sayılır, yama uygulanmaz.
3. Yol alanları repo köküne göredir, `/` ile başlamaz, `..` bölümü içermez.
4. **Patch:** `edits[].search` bloğu dosyada tam bir kez eşleşmelidir. Dosya silme ve yeniden adlandırma yok. `new_files` yalnızca `tests/` altında `.py` olabilir. `status = "ok"` ise en az bir `edit` vardır; `status = "no_patch"` ise `edits` ve `new_files` boştur ve `reason` yazılır.
5. `context_level` `functions` veya `tests` ise ek dosya içeriğini **backend** `context_files` ile verir. AI servisi repo'ya ve GitHub'a erişmez, GitHub token'ı AI servisine hiç verilmez.
6. PR içeriği (kod, yorum, commit mesajı, docstring) güvenilmeyen veridir. AI servisi içindeki talimatları çalıştırmaz, yalnızca analiz edilecek metin olarak ele alır.
7. `skipped_files`: analiz edilemeyen dosyalar sessizce atlanmaz, nedeniyle birlikte döner.
8. **Değişiklik kuralı:** Şema değiştirilecekse PR açıklamasında belirtilir, diğer kişi onaylamadan birleşmez. Geriye dönük uyumsuz değişiklikte yeni sürüm (`/v2`).

## Ortam (mevcut repolara göre)

| Servis | Port | Not |
|---|---|---|
| Frontend (Vite) | 5173 | `/api` isteklerini backend'e proxy'ler |
| Backend (Spring Boot) | 8080 | Java 21 |
| PostgreSQL (compose) | 5433 | host portu |
| AI servisi (öneri) | 8000 | backend `.env` içinde `AI_SERVICE_URL=http://localhost:8000` |

Gemini API anahtarı yalnızca `devlens-ai/.env` içinde durur, hiçbir repoya commit edilmez.

## Çalıştırma

```
cd contracts
pip install -r requirements.txt
pytest
```

## Alanlar

**Finding**

| Alan | Anlam |
|---|---|
| `id` | Bulgunun kimliği (analiz içinde benzersiz) |
| `file`, `line_start`, `line_end` | Yeni dosyadaki konum |
| `category` | `sql_injection`, `command_injection`, `path_traversal`, `authz`, `input_validation`, `logic_error`, `other` |
| `severity` | `low`, `medium`, `high`, `critical` |
| `title`, `explanation` | Kısa başlık ve neden sorun olduğu |
| `evidence` | Koddaki ilgili satır(lar) |
| `confidence` | 0 ile 1 arası güven değeri |

**AnalyzeRequest:** `repo`, `pr_number`, `head_sha`, `files[]` (`path`, `status`, `patch`, `language`), isteğe bağlı `context_files[]`, `context_level` (`diff`, `functions`, `tests`), `provider` (`gemini`, `local`), `prompt_version`, isteğe bağlı `model` (servisin `GET /v1/models` ile listelediği modellerden biri; yoksa varsayılan model, bilinmeyen model 422 `invalid_request`).

**AnalyzeResponse:** `head_sha`, `findings[]`, isteğe bağlı `skipped_files[]`, `model`, `provider`, `prompt_version`, `usage` (token ve gecikme).

**PatchRequest:** `finding`, `head_sha`, `file_contents[]` (yamalanacak dosyaların tam içeriği), `provider`, `prompt_version`, isteğe bağlı `model`.

**Patch:** `finding_id`, `source_sha`, `status`, `reason`, `edits[]`, `new_files[]`, `explanation`, `model`, `usage`.

**GET /v1/models:** seçilebilecek modeller: `provider`, `default`, `models[]` (ilki varsayılan), `fake` (sahte modda seçim etkisizdir). Seçilen model önce denenir; geçici hata verirse listedeki diğerleri yedek olarak denenir.
