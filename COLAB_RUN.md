# Colab Calistirma Rehberi

Bu surum tek dosya ile calisir:

- `colab_main.py`

## 1. Colab'a yuklenecek dosya

Sadece su dosyayi yukle:

- `colab_main.py`

## 2. Paket kurulumu

```python
%cd /content
!pip install fastapi uvicorn gradio httpx beautifulsoup4 pandas pyngrok
```

## 3. Sunucuyu baslat

```python
!fuser -k 8000/tcp
!nohup python -m uvicorn colab_main:app --host 0.0.0.0 --port 8000 > uvicorn.log 2>&1 &
!cat uvicorn.log
```

Bu ciktiyi gormen gerekir:

```text
Uvicorn running on http://0.0.0.0:8000
```

## 4. ngrok ile dis link al

```python
from pyngrok import ngrok

ngrok.kill()
ngrok.set_auth_token("BURAYA_YENI_NGROK_TOKEN")
tunnel = ngrok.connect(8000)
print(tunnel.public_url)
```

## 5. Acilacak linkler

- `cikan_link`
- `cikan_link/docs`
- `cikan_link/gradio`

Ana link artik otomatik olarak Gradio arayuzune gider.
