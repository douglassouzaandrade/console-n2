# ADR-005 — Servidor de aplicação e borda

**Situação:** aceita.

## Contexto
O console precisa de HTTPS, cookies seguros e páginas de erro genéricas, numa VM de 768 MB que já roda nove serviços. O enunciado pede servidor adequado à produção e `DEBUG=False`.

## Alternativas
1. gunicorn atrás do nginx.
2. **`runserver --noreload` só em 127.0.0.1, dentro da unidade systemd `console-n2`, atrás do nginx com TLS**, com `DEBUG=False` e estáticos servidos pelo nginx.
3. Apache + mod_wsgi (o Apache já serve o site).

## Escolha
Opção 2 nesta entrega.

## Justificativa
- O trabalhador do laboratório é uma thread do próprio processo Django e precisa de **um único processo** (trava de escrita no SQLite e máquina de estados num só lugar). O gunicorn com vários workers duplicaria o trabalhador.
- O tráfego é de laboratório (poucas sessões). TLS, limite de corpo, redirecionamento http→https e estáticos ficam no nginx.
- Com `DEBUG=False`, o segredo no `.env` e o Django escutando só em 127.0.0.1, o servidor de desenvolvimento não fica exposto.

## Consequências
- O caminho de evolução é o gunicorn com **1 worker e threads** (`--workers 1 --threads 4`), ou o trabalhador separado numa unidade própria. Fica registrado como limitação conhecida.
