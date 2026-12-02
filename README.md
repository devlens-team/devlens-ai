# devlens-ai

DevLens - LLM-based code review platform AI service (Python + FastAPI)

Backend (`devlens-backend`) bu servisi cagirir. Sozlesme: [contracts/CONTRACT.md](contracts/CONTRACT.md)

## Kurulum (Windows, PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Calistirma

Ilk kurulumda `.env` dosyasini olusturup `GEMINI_API_KEY` degerini yazin
([Google AI Studio](https://aistudio.google.com/apikey)):

```powershell
copy .env.example .env
notepad .env
```

```powershell
python -m uvicorn app.main:app --reload --port 8000
```

`.env` degistiyse servisi yeniden baslatin. `.env` commit edilmez.

Gemini'nin ucretsiz katmaninda gonderilen icerik Google urunlerini iyilestirmek icin kullanilabilir
(guncel sartlara bakin). Gizli kod gondermeyin.

| Degisken | Varsayilan | Aciklama |
|---|---|---|
| `GEMINI_API_KEY` | - | Zorunlu |
| `GEMINI_MODEL` | `gemini-3.6-flash` | |
| `GEMINI_FALLBACK_MODELS` | `gemini-3.5-flash-lite,gemini-3.1-flash-lite` | Asil model gecici hata verirse sirayla denenir; `none` kapatir |
| `GEMINI_TIMEOUT_SECONDS` | `90` | Model basina. Model sayisi ile carpimi backend'in `AI_READ_TIMEOUT` degerinden kucuk olmali |
| `DEVLENS_FAKE_LLM` | - | `1` ise LLM cagrilmaz |

### Sahte mod

Anahtar olmadan entegrasyonu denemek icin:

```powershell
$env:DEVLENS_FAKE_LLM = "1"
python -m uvicorn app.main:app --reload --port 8000
```

Yanitta `model` alani `fake` olur ve bulgular gercek analiz degildir.

## Yedek model

Gemini yogunluk (503), istek siniri (429) ya da zaman asimi verirse servis siradaki yedek modeli
dener. Yanittaki `model` alani gercekten yanit veren modeli gosterir. Asil modelde anahtar ya da
model adi hatasi olursa yedege gecilmez.

## Bulgu dogrulama

Modelin dondurdugu her bulgu denetlenir; su durumlarda elenir: semaya uymuyorsa, dosya istekte
yoksa, satir araligi diff'te gorunen bir satiri kapsamiyorsa, kanit diff'te bulunmuyorsa, guven
degeri 0.5'in altindaysa ya da ayni sorun tekrar ediyorsa. Elenen sayilari loga yazilir.

Ornek istek (ikinci bir PowerShell penceresinde, repo kokunden):

```powershell
Invoke-RestMethod http://localhost:8000/v1/analyze -Method Post -ContentType "application/json" `
  -InFile contracts/examples/analyze-request.json
```

## Yama onerisi

`POST /v1/patch` bir bulgu ve dosyalarin tam icerigiyle cagrilir (`prompt_version: patch_v1`). Model
"bu blogu bul, bununla degistir" biciminde edit'ler dondurur. Her edit verilen dosyaya uygulanarak
denetlenir: dosya istekte olmali, aranan blok dosyada tam bir kez gecmeli, ayni dosyadaki edit'ler
cakismamali, yeni dosya yalnizca `tests/` altinda `.py` olmali. Uymayan yama hata degil,
`status: "no_patch"` ve nedeniyle doner. Dosya CRLF kullaniyorsa edit'ler de CRLF ile doner.

```powershell
Invoke-RestMethod http://localhost:8000/v1/patch -Method Post -ContentType "application/json" `
  -InFile contracts/examples/patch-request.json
```

## Uc noktalar

| Uc nokta | Durum |
|---|---|
| `GET /health` | Hazir |
| `POST /v1/analyze` | Hazir (`gemini`); `local` henuz yok |
| `POST /v1/patch` | Hazir (`gemini`, `patch_v1`); `local` henuz yok |
| `GET /v1/models` | Secilebilecek modeller (`GEMINI_MODEL` ve yedekleri); istekte `model` ile biri secilir |

## Test

```powershell
python -m pytest
```
