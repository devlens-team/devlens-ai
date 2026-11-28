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

Gercek LLM baglantisi henuz yok. Entegrasyonu denemek icin sahte modu acin:

```powershell
$env:DEVLENS_FAKE_LLM = "1"
python -m uvicorn app.main:app --reload --port 8000
```

Sahte modda yanitta `model` alani `fake` olur ve bulgular gercek analiz degildir.
Sahte mod kapaliyken `/v1/analyze` 501 doner.

Ornek istek (ikinci bir PowerShell penceresinde, repo kokunden):

```powershell
Invoke-RestMethod http://localhost:8000/v1/analyze -Method Post -ContentType "application/json" `
  -InFile contracts/examples/analyze-request.json
```

## Uc noktalar

| Uc nokta | Durum |
|---|---|
| `GET /health` | Hazir |
| `POST /v1/analyze` | Yalnizca sahte mod |
| `POST /v1/patch` | Henuz yok |

## Test

```powershell
python -m pytest
```
