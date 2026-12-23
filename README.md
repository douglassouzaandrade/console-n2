# Console integrado de serviços — Projeto final N2

Console web para administrar os serviços do laboratório de redes (`empresa.test`) e oferecer desktops Linux sob demanda. Tudo é operado pelo navegador, com efeito verificável nos servidores, autorização por perfil e trilha de auditoria.

![Diagrama da arquitetura do console](docs/relatorio/img/arq-final.png)

**Responsável:** Douglas Souza Andrade · IFCE · Engenharia de Software / Redes
**Versão apresentada:** tag `entrega-final-n2` (o hash é o do commit marcado pela tag: `git rev-list -n 1 entrega-final-n2`)
**Repositório:** https://github.com/douglassouzaandrade/console-n2

## Problema

Os serviços da empresa fictícia eram administrados por comandos manuais, sem rastro e com conhecimento concentrado. O console centraliza a operação, valida antes de aplicar, guarda versões para voltar atrás e registra quem fez o quê.

## Funcionalidades

| Área | O que faz |
|---|---|
| Visão geral | CPU, memória, disco, uptime e estado/saúde de Apache, vsftpd, Postfix, Dovecot, OpenSSH, BIND 9 e Kea |
| Serviços | Iniciar/parar/reiniciar com confirmação e tarefa verificada; SSH com recuperação independente |
| Configurações | Limites do vsftpd, Postfix, Dovecot e `MaxAuthTries` do SSH, com versão e restauração |
| HTTP, Arquivos, E-mail, SSH, Logs | Teste do site; FTP com SHA-256 ponta a ponta; SMTP/IMAP com caixas por usuário e fila do Postfix; hostname; logs de 7 serviços |
| DNS (incremento 1) | Registros A/CNAME/MX na zona `empresa.test`, PTR, serial, validação e versões |
| DHCP (incremento 2) | Concessões reais do Kea, reservas validadas, versões |
| Laboratório virtual (incremento 3) | Catálogo (Lubuntu 26.04 LTS + LXQt + xrdp), perfis, cotas, capacidade, estados, prontidão, acesso RDP, recuperação, indicadores do host |
| Repositório APT (incremento 4, serviço exclusivo) | Publicar, remover, verificar assinatura e integridade |
| Auditoria | Trilha imutável com usuário, perfil, recurso, resultado e correlação |

## Arquitetura resumida

```
Navegador ──HTTPS 8443──> nginx (TLS, estáticos) ──> Django 127.0.0.1:8000 (console-n2)
                                                     ├─SSH chave consoleops──> /usr/local/sbin/console-* (root) ──> serviços
                                                     ├─HTTP+HMAC──> agente no host Windows ──> VBoxManage ──> VMs LAB-*
                                                     └─SSH provisor──> desktops (prontidão, usuário RDP)
```

Detalhes em [`docs/03-arquitetura.md`](docs/03-arquitetura.md) e na topologia em [`docs/02-infraestrutura.md`](docs/02-infraestrutura.md).

## Execução rápida

No Debian, como `douglas`, a partir de um clone:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env && chmod 600 .env        # preencher (valores fictícios no exemplo)
MSG="implantação" bash infra/laboratorio/instala-debian.sh
```

Acesse `https://192.168.100.10:8443/`. O procedimento completo, com os pré-requisitos e o host Windows, está em [`docs/06-implantacao-operacao.md`](docs/06-implantacao-operacao.md).

## Testes

- Unitários: `python manage.py test laboratorio painel` (14 testes).
- Regressão contra os serviços reais: `tests/integracao/regressao-site.py`. Última rodada: **59 de 59** (17/12/2026), mais a parada real do SSH com recuperação em 123 s (57 de 57).
- Laboratório: T-VDI-01 a 04 aprovados; pronto em 40–58 s. Ver [`docs/05-testes.md`](docs/05-testes.md) e `evidencias/`.

## Documentação

0. [Base: N1 (servidores) e N2 Parte 1 (console)](docs/00-base-n1-e-parte1.md)
1. [Visão, requisitos e rastreabilidade](docs/01-visao-requisitos.md)
2. [Infraestrutura e máquinas virtuais](docs/02-infraestrutura.md)
3. [Arquitetura, dados, API, permissões, auditoria, segredos e recuperação](docs/03-arquitetura.md)
4. [Implementação e configuração](docs/04-implementacao.md)
5. [Testes e resultados](docs/05-testes.md)
6. [Implantação e operação](docs/06-implantacao-operacao.md)
7. [Roteiro da demonstração (10 min)](docs/07-roteiro-demonstracao.md)
8. [Relatório do projeto, da N1 à entrega final (PDF)](docs/relatorio-projeto-n1-n2.pdf) · fonte em [`docs/relatorio/`](docs/relatorio/)
- Decisões: [`docs/adr/`](docs/adr/) (ADR-001 a 005)
- Serviço exclusivo: [`docs/servico24/registro.md`](docs/servico24/registro.md)

## Limitações conhecidas

- O terminal do desktop virtual é o host Windows (Windows App): o cliente Lubuntu não alcança a rede host-only e o host tem só 3,7 GiB de RAM. É a alternativa prevista no enunciado.
- Uma instância ativa por vez (capacidade de memória).
- O Django roda com `runserver` em 127.0.0.1 dentro da unidade systemd, atrás do nginx, com `DEBUG=False` ([ADR-005](docs/adr/ADR-005-servidor-aplicacao.md)).
- Validação da categoria 24 pelo professor: pendente.

## Segurança

Segredos só no `.env` e em `chaves/` (fora do Git; `.env.example` com valores fictícios). A `SECRET_KEY` antiga, que chegou a ser versionada, foi substituída e não vale mais. Nenhuma senha, chave privada ou captura com credencial está no repositório.
