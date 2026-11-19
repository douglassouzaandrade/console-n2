import time
from datetime import datetime
from urllib import request, error

URL = "http://site.empresa.test/"


def testar_http(url=URL, timeout=5):
    """Requisicao GET real ao Apache. Mede a duracao em ms."""
    inicio = time.perf_counter()
    resultado = {
        "url": url,
        "ponto_medicao": "Debian (backend do console)",
        "instante": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
    }
    try:
        with request.urlopen(url, timeout=timeout) as r:
            r.read(2048)
            resultado.update(ok=True, codigo=r.status)
    except error.HTTPError as e:
        resultado.update(ok=False, codigo=e.code, erro="Resposta HTTP de erro")
    except Exception:
        resultado.update(ok=False, codigo=None,
                         erro="Sem resposta (timeout ou conexao recusada)")
    resultado["duracao_ms"] = round((time.perf_counter() - inicio) * 1000, 1)
    return resultado
