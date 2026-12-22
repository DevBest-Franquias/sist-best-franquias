"""Arquivos da COF no Cloudflare R2 (o mesmo bucket privado do envio-cof, "sist-envio-cof").

O R2 fala o protocolo do S3. Aqui as requisições são assinadas à mão (AWS Signature Version 4), sem a biblioteca
boto3, para não pesar o deploy: ler e gravar um arquivo, ver se ele existe e gerar link assinado (que vence) para o
navegador baixar ou subir direto no bucket. Nunca usar URL pública do bucket.

Variáveis de ambiente (as mesmas do envio-cof): R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET
(padrão sist-envio-cof) e, só para testes, R2_ENDPOINT (um S3 compatível no lugar do R2).

O sistema de comissões tem outro bucket (origem="com"): cada variável COM_R2_... vale no lugar da R2_... de mesmo
nome, e sem ela vale a da COF. Só o bucket tem padrão próprio (comissoes-best-arquivos).
"""

import hashlib
import hmac
import os
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.parse import quote

REGION = "auto"
SERVICE = "s3"
EMPTY_HASH = hashlib.sha256(b"").hexdigest()
TIMEOUT = 20


class R2Error(Exception):
    pass


BUCKETS = {"cof": "sist-envio-cof", "com": "comissoes-best-arquivos"}


def settings(origem: str = "cof") -> dict:
    def var(nome: str, herda: bool = True) -> str:
        proprio = os.environ.get(f"COM_{nome}", "").strip() if origem == "com" else ""
        return proprio or (os.environ.get(nome, "").strip() if herda or origem == "cof" else "")

    account = var("R2_ACCOUNT_ID")
    endpoint = var("R2_ENDPOINT").rstrip("/") or (f"https://{account}.r2.cloudflarestorage.com" if account else "")
    return {"endpoint": endpoint, "key": var("R2_ACCESS_KEY_ID"), "secret": var("R2_SECRET_ACCESS_KEY"),
            "bucket": var("R2_BUCKET", herda=False) or BUCKETS[origem]}


def configured(origem: str = "cof") -> bool:
    s = settings(origem)
    return bool(s["endpoint"] and s["key"] and s["secret"])


def _hmac(key: bytes, text: str) -> bytes:
    return hmac.new(key, text.encode(), hashlib.sha256).digest()


def _signing_key(secret: str, day: str, region: str = REGION, service: str = SERVICE) -> bytes:
    key = _hmac(("AWS4" + secret).encode(), day)
    key = _hmac(key, region)
    key = _hmac(key, service)
    return _hmac(key, "aws4_request")


def _uri(path: str) -> str:
    return quote(path, safe="/~")


def _query(params: dict) -> str:
    return "&".join(f"{quote(k, safe='~')}={quote(str(v), safe='~')}" for k, v in sorted(params.items()))


def presign(method: str, host: str, path: str, key: str, secret: str, when: datetime, seconds: int,
            region: str = REGION, extra: dict | None = None) -> str:
    """Query string assinada (link que vence em `seconds`). Testada com o exemplo da documentação da AWS."""
    stamp, day = when.strftime("%Y%m%dT%H%M%SZ"), when.strftime("%Y%m%d")
    scope = f"{day}/{region}/{SERVICE}/aws4_request"
    params = {"X-Amz-Algorithm": "AWS4-HMAC-SHA256", "X-Amz-Credential": f"{key}/{scope}", "X-Amz-Date": stamp,
              "X-Amz-Expires": str(seconds), "X-Amz-SignedHeaders": "host", **(extra or {})}
    canonical = "\n".join([method, _uri(path), _query(params), f"host:{host}\n", "host", "UNSIGNED-PAYLOAD"])
    to_sign = "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    signature = hmac.new(_signing_key(secret, day, region), to_sign.encode(), hashlib.sha256).hexdigest()
    return _query(params) + f"&X-Amz-Signature={signature}"


def _target(object_key: str | None, origem: str = "cof") -> tuple[str, str, str]:
    s = settings(origem)
    if not configured(origem):
        raise R2Error("Acesso ao R2 não configurado (R2_ACCOUNT_ID, R2_ACCESS_KEY_ID e R2_SECRET_ACCESS_KEY).")
    base = s["endpoint"]
    host = base.split("://", 1)[1].split("/", 1)[0]
    path = f"/{s['bucket']}" + (f"/{object_key.lstrip('/')}" if object_key else "")
    return base, host, path


def url(object_key: str, seconds: int = 300, method: str = "GET", filename: str | None = None,
        disposition: str = "inline", origem: str = "cof") -> str:
    """Link assinado para baixar (ou, com method="PUT", subir) um arquivo; vence em `seconds`. Com `filename`, o
    navegador abre o PDF na página (inline) ou baixa (disposition="attachment") com esse nome."""
    base, host, path = _target(object_key, origem)
    s = settings(origem)
    extra = ({"response-content-disposition": f'{disposition}; filename="{filename}"'}
             if filename and method == "GET" else None)
    query = presign(method, host, path, s["key"], s["secret"], datetime.now(timezone.utc), seconds, extra=extra)
    return f"{base}{_uri(path)}?{query}"


def sign_headers(method: str, path: str, headers: dict, payload: str, key: str, secret: str, when: datetime,
                 region: str = REGION) -> str:
    """Cabeçalho Authorization (assinatura por cabeçalho). Testada com o exemplo da documentação da AWS."""
    stamp, day = when.strftime("%Y%m%dT%H%M%SZ"), when.strftime("%Y%m%d")
    names = sorted(h.lower() for h in headers)
    lower = {k.lower(): str(v).strip() for k, v in headers.items()}
    canonical = "\n".join([method, _uri(path), "", "".join(f"{n}:{lower[n]}\n" for n in names), ";".join(names),
                           payload])
    scope = f"{day}/{region}/{SERVICE}/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    signature = hmac.new(_signing_key(secret, day, region), to_sign.encode(), hashlib.sha256).hexdigest()
    return f"AWS4-HMAC-SHA256 Credential={key}/{scope}, SignedHeaders={';'.join(names)}, Signature={signature}"


def _request(method: str, object_key: str | None, body: bytes = b"", content_type: str | None = None,
             origem: str = "cof"):
    base, host, path = _target(object_key, origem)
    s = settings(origem)
    now = datetime.now(timezone.utc)
    payload = hashlib.sha256(body).hexdigest() if body else EMPTY_HASH
    headers = {"host": host, "x-amz-content-sha256": payload, "x-amz-date": now.strftime("%Y%m%dT%H%M%SZ")}
    if content_type:
        headers["content-type"] = content_type
    auth = sign_headers(method, path, headers, payload, s["key"], s["secret"], now)
    request = urllib.request.Request(f"{base}{_uri(path)}", data=body or None, method=method,
                                     headers={**{k: v for k, v in headers.items() if k != "host"},
                                              "Authorization": auth})
    return urllib.request.urlopen(request, timeout=TIMEOUT)


def read(object_key: str, origem: str = "cof") -> bytes:
    try:
        with _request("GET", object_key, origem=origem) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        raise R2Error(f"R2 respondeu {exc.code} ao ler {object_key}.") from exc


def save(object_key: str, body: bytes, content_type: str = "application/pdf", origem: str = "cof") -> None:
    try:
        with _request("PUT", object_key, body, content_type, origem=origem):
            return None
    except urllib.error.HTTPError as exc:
        raise R2Error(f"R2 respondeu {exc.code} ao gravar {object_key}.") from exc


def delete(object_key: str, origem: str = "cof") -> None:
    try:
        with _request("DELETE", object_key, origem=origem):
            return None
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise R2Error(f"R2 respondeu {exc.code} ao apagar {object_key}.") from exc


def size(object_key: str, origem: str = "cof") -> int | None:
    """Tamanho do arquivo, ou None se ele não existe no bucket."""
    try:
        with _request("HEAD", object_key, origem=origem) as response:
            return int(response.headers.get("Content-Length") or 0)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise R2Error(f"R2 respondeu {exc.code} ao conferir {object_key}.") from exc


def aceita_envio_de(site: str, origem: str = "cof") -> bool:
    """O bucket deixa o navegador, na página `site`, subir arquivo direto? (regra CORS; é a pergunta que ele faz antes)"""
    request = urllib.request.Request(
        url("teste/cors.txt", 60, method="PUT", origem=origem), method="OPTIONS",
        headers={"Origin": site, "Access-Control-Request-Method": "PUT",
                 "Access-Control-Request-Headers": "content-type"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.headers.get("Access-Control-Allow-Origin") in (site, "*")
    except (urllib.error.URLError, OSError):  # sem regra, o R2 recusa
        return False


def listar(origem: str) -> dict[str, int]:
    """Todos os arquivos do bucket: caminho -> tamanho (de mil em mil, numa requisição só cada)."""
    s = settings(origem)
    if not configured(origem):
        raise R2Error(f"Acesso ao bucket {s['bucket']} não configurado (chaves do R2 na Vercel).")
    host = s["endpoint"].split("://", 1)[1].split("/", 1)[0]
    path, out, token = f"/{s['bucket']}", {}, None
    while True:
        extra = {"list-type": "2", **({"continuation-token": token} if token else {})}
        query = presign("GET", host, path, s["key"], s["secret"], datetime.now(timezone.utc), 60, extra=extra)
        try:
            with urllib.request.urlopen(f"{s['endpoint']}{path}?{query}", timeout=TIMEOUT) as response:
                root = ET.fromstring(response.read())
        except urllib.error.HTTPError as exc:
            raise R2Error(f"O R2 recusou a leitura do bucket {s['bucket']} (resposta {exc.code}). Confira se a chave "
                          "alcança esse bucket.") from exc
        except (urllib.error.URLError, OSError) as exc:
            raise R2Error(f"Não foi possível falar com o R2 ({exc.__class__.__name__}).") from exc
        ns = root.tag.split("}")[0] + "}" if root.tag.startswith("{") else ""
        for item in root.iter(f"{ns}Contents"):
            out[item.findtext(f"{ns}Key")] = int(item.findtext(f"{ns}Size") or 0)
        token = root.findtext(f"{ns}NextContinuationToken")
        if root.findtext(f"{ns}IsTruncated") != "true" or not token:
            return out


def check() -> tuple[bool, str]:
    """O BestPipe consegue abrir o bucket? (ok, explicação curta)"""
    if not configured():
        return False, "Faltam as variáveis R2_ACCOUNT_ID, R2_ACCESS_KEY_ID e R2_SECRET_ACCESS_KEY na Vercel."
    try:
        with _request("HEAD", None):
            return True, f"Bucket {settings()['bucket']} acessível."
    except urllib.error.HTTPError as exc:
        return False, f"O R2 recusou o acesso ao bucket {settings()['bucket']} (resposta {exc.code})."
    except (urllib.error.URLError, OSError) as exc:
        return False, f"Não foi possível falar com o R2 ({exc})."
