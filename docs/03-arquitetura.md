# 3. Arquitetura, dados e decisões

## 3.1 Componentes

| Camada | Componente | Onde roda | Responsabilidade |
|---|---|---|---|
| Frontend | Templates Django + JavaScript sem framework (`painel/templates`, `laboratorio/templates`), Chart.js local | navegador do Lubuntu ou do host | Telas, confirmações com consequência, acompanhamento de tarefas por polling (5 s) |
| Borda | nginx com TLS (8443) | Debian | HTTPS, redireciona http→https (497), serve `/static/`, repassa a `127.0.0.1:8000` |
| Backend | Django 6.1 (`config`, `painel`, `laboratorio`) | Debian, unidade `console-n2` | Autenticação, autorização por perfil em cada rota, validação, auditoria, API JSON |
| Executor remoto | `painel/ssh.py` (paramiko) → scripts restritos em `/usr/local/sbin/console-*` | Debian (SSH para o próprio servidor) | Operações privilegiadas com lista fechada de ações e argumentos; a conta `consoleops` só pode usar `sudo` nesses scripts |
| Tarefas | `painel/tarefas.py` (threads + tabela `Tarefa`) | backend | Iniciar/parar/reiniciar com confirmação de estado e porta; reconciliação de resultado desconhecido |
| Laboratório | `laboratorio/servico.py` (trabalhador), `agente.py` (cliente HMAC), `convidado.py` (SSH ao desktop) | backend | Máquina de estados das instâncias, capacidade, cotas, prontidão, limpeza |
| Agente do host | `infra/agente-host/agente_lab.py` (Python, só biblioteca padrão) | Windows, 192.168.56.1:8770 | Única ponte para o `VBoxManage`; lista fechada de operações sobre VMs `LAB-*` |
| Persistência | SQLite (`db.sqlite3`) | Debian | Usuários, auditoria, tarefas, versões, laboratório |
| Serviços gerenciados | Apache, vsftpd, Postfix, Dovecot, OpenSSH, BIND 9, Kea, reprepro, chrony | Debian | Alvos das operações |

## 3.2 Fronteiras de confiança

```mermaid
flowchart TB
  subgraph Z1["Zona 1: navegador (não confiável)"]
    B[Navegador]
  end
  subgraph Z2["Zona 2: console (Django, usuário douglas)"]
    N[nginx TLS] --> D[Django: perfil + validação + auditoria]
  end
  subgraph Z3["Zona 3: root no Debian"]
    S["/usr/local/sbin/console-* (validam de novo)"]
  end
  subgraph Z4["Zona 4: host Windows"]
    A["agente_lab.py (HMAC, origem 192.168.56.10)"] --> V[VBoxManage]
  end
  subgraph Z5["Zona 5: desktops"]
    G["LAB-* (provisor restrito)"]
  end
  B -- HTTPS + sessão + CSRF --> N
  D -- "SSH chave consoleops + sudo restrito" --> S
  D -- "HTTP + HMAC-SHA256 + nonce + ±60 s" --> A
  D -- "SSH chave provisor (from=192.168.56.10)" --> G
```

Cada fronteira valida de novo o que recebe. O navegador valida por comodidade, o Django valida por segurança, os scripts restritos validam por defesa em profundidade e o agente valida nome, descrição e prefixo da VM antes de qualquer `VBoxManage`.

## 3.3 Implantação

| Artefato | Caminho | Dono / modo |
|---|---|---|
| Aplicação | `/home/douglas/console-n2` (repositório Git) | douglas |
| Segredos | `/home/douglas/console-n2/.env` (600), `chaves/` (700) | douglas, fora do Git |
| Estáticos | `/var/www/console-static` (`collectstatic`) | douglas, lido pelo nginx |
| Unidade | `console-n2.service` (`manage.py runserver 127.0.0.1:8000 --noreload`) | systemd |
| nginx | `/etc/nginx/conf.d/console.conf` | root |
| Scripts restritos | `/usr/local/sbin/console-{servico,config,logs,hostname,dns,dhcp,repo}` | root:root 755 |
| Versões guardadas | `/var/lib/console-config`, `/var/lib/console-dns`, `/var/lib/console-dhcp` | root 700 |
| Relógio pela hora do host | `/usr/local/sbin/lab-relogio-host` + `lab-relogio-host.timer` | root |
| Arquivos publicados para a base | `/var/www/html/lab-n2/` (scripts e chave **pública** de provisionamento) | root 644 |

## 3.4 Modelo de dados

```mermaid
erDiagram
  USER ||--o{ INSTANCIA : "proprietario"
  USER ||--o| COTA : "tem"
  IMAGEM ||--o{ INSTANCIA : "origem"
  PERFIL ||--o{ INSTANCIA : "dimensiona"
  INSTANCIA ||--o{ TRANSICAO : "historico"
  USER }o--o{ GROUP : "perfil e caixas"
  EVENTO { string usuario string perfil string recurso string acao string resultado string correlacao ip ip }
  TAREFA { uuid id string servico string acao string estado }
  CONFIGVERSAO { string servico string parametro string versao bool restaurada }
  DNSVERSAO { string acao string versao }
  CAPACIDADE { int max_ativas int cpus_reservaveis int memoria_reservavel_mb int max_registradas }
```

- **Dados da aplicação (SQLite):** usuários e grupos (`administrador`, `operador`, `leitor`, `caixa_aluno`, `caixa_suporte`), `Evento` (auditoria), `Tarefa`, `ConfigVersao`, `DnsVersao`, `EstadoSistema` e o laboratório (`Imagem`, `Perfil`, `Capacidade` singleton, `Cota`, `Instancia`, `Transicao`).
- **Configuração dos servidores** fica nos arquivos de cada serviço (zona BIND, `kea-dhcp4.conf`, `vsftpd.conf`, `main.cf`, `sshd_config.d/00-console.conf`). As versões ficam em `/var/lib/console-*`, e o banco guarda só o índice (quem, quando, de/para).
- **Concessões DHCP** são do Kea (`/var/lib/kea/kea-leases4.csv`); o console só as lê.
- **Migrações:** `painel/migrations/0001` a `0007` (a `0007` cria as caixas por usuário); `laboratorio/migrations/0001` a `0003` (catálogo inicial e imagem).
- **Retenção:** auditoria e transições são permanentes (só inserção; `UPDATE` e `DELETE` são bloqueados no ORM e por gatilho no SQLite). Instâncias excluídas ficam com estado `excluida` e `excluida_em`. Tarefas presas há mais de 2 min viram `desconhecido`.

## 3.5 Contrato da API

Todas as rotas exigem sessão (sem ela: 302 para o login, ou 401 em API com sessão expirada). Escritas usam `POST` com token CSRF. As respostas são JSON `{"ok": bool, ...}`, com `erro` legível em caso de falha. Os códigos usados são 400 (validação), 403 (perfil ou caixa não atribuída), 404 (recurso de outro usuário ou inexistente), 409 (conflito: operação em andamento, cota, capacidade) e 202 (tarefa aceita).

| Rota | Método | Parâmetros | Perfis | Observação |
|---|---|---|---|---|
| `/api/metricas/` | GET | — | todos | CPU, memória, disco, uptime, serviços (inclui Kea por UDP 67), `instante` e origem |
| `/api/servicos/acao/` | POST | `servico`, `acao` (start/stop/restart) | adm, op | 202 + `tarefa`; 409 se já houver tarefa ativa no serviço |
| `/api/tarefa/<uuid>/` | GET | — | adm, op | `solicitada`, `em_execucao`, `concluida`, `falha`, `desconhecido` |
| `/api/config/info/` · `aplicar/` · `restaurar/` | GET/POST | `servico`, `valor` ou `versao` | todos / adm | faixa validada; SSH exige nova conexão confirmada |
| `/api/http/` | GET | — | todos | código, duração em ms, instante |
| `/api/arquivos/`, `/baixar/<nome>/`, `/api/enviar/` | GET/POST | arquivo | todos / adm, op | SHA-256 enviado = recuperado = publicado |
| `/api/email/estado/` · `listar/` · `ler/` · `enviar/` | GET/POST | `conta`, `pasta`, `uid`, `destino`… | todos / adm, op | só nas caixas atribuídas ao usuário |
| `/api/ssh/info/` · `alterar/` · `restaurar/` | GET/POST | `nome` | todos / adm | identidade do host verificada |
| `/api/logs/` | GET | `servico` (lista fixa), `linhas` 1–200 | todos | texto puro |
| `/api/dns/info/` · `operar/` · `restaurar/` | GET/POST | `op` add/del/edit, `nome`, `tipo` A/CNAME/MX, `valor` | todos / adm, op | `named-checkzone` antes de recarregar; registro confirmado depois |
| `/api/dhcp/info/` · `reserva/` · `restaurar/` | GET/POST | `acao`, `mac`, `ip`, `hostname` | todos / adm | IP fora do pool `.100–.150`, sem conflito; `kea-dhcp4 -t` |
| `/api/repo/info/` · `verificar/` · `publicar/` · `remover/` | GET/POST | `.deb` até 5 MB, `pacote` | todos / adm, op / adm | assinatura e hashes conferidos |
| `/api/lab/info/` | GET | — | todos | host, capacidade, cota, catálogo, instâncias do usuário (todas para o administrador) |
| `/api/lab/solicitar/` | POST | `imagem`, `perfil`, `op_id` (32 hex) | adm, op | **repetição segura:** o mesmo `op_id` devolve a mesma instância (`repetida: true`) |
| `/api/lab/<uuid>/<acao>/` | POST | `iniciar`, `desligar`, `excluir`, `acesso` | dono (adm também, exceto `acesso`) | 404 para quem não é dono; `acesso` devolve uma senha RDP nova, que não é guardada |

**Agente do host** (cliente: `laboratorio/agente.py`). As rotas são `GET /v1/saude`, `GET /v1/inventario`, `POST /v1/instancias`, `GET /v1/instancias/<nome>`, `POST /v1/instancias/<nome>/iniciar|desligar` e `DELETE /v1/instancias/<nome>`. Cada pedido leva os cabeçalhos `X-Lab-Ts`, `X-Lab-Nonce` e `X-Lab-Assinatura` (HMAC-SHA256 de `MÉTODO\ncaminho\nts\nnonce\nsha256(corpo)`). O agente recusa: origem diferente de 192.168.56.10 (403), assinatura inválida, carimbo fora de ±60 s ou nonce repetido (401), corpo acima de 4 KiB (413).

Timeouts e falhas na comunicação com o agente:
- **Antes de enviar:** o cliente testa a conexão TCP. Se o agente não aceita a conexão, o erro é "agente indisponível" e nada foi enviado.
- **Depois de enviar, sem resposta em 20 s:** o resultado é "desconhecido". O trabalhador reconcilia consultando o inventário antes de repetir.
- **Prazos máximos:** 10 min sem agente leva a `falha` com limpeza; 6 min sem prontidão também leva a `falha` com limpeza.

## 3.6 Matriz de permissões

| Ação | Administrador | Operador | Leitor |
|---|---|---|---|
| Ver visão geral, serviços, HTTP, arquivos, DNS, DHCP, repositório, logs, laboratório | ✔ | ✔ | ✔ |
| Iniciar/parar/reiniciar serviços (inclui SSH) | ✔ | ✔ | ✖ 403 |
| Alterar/restaurar configurações (inclui `MaxAuthTries`) e hostname | ✔ | ✖ 403 | ✖ 403 |
| Enviar arquivo FTP, enviar e-mail, publicar pacote | ✔ | ✔ | ✖ 403 |
| Ler e-mail | só caixas atribuídas | só caixas atribuídas | só caixas atribuídas |
| DNS: criar/alterar/remover/restaurar | ✔ | ✔ | ✖ 403 |
| DHCP: reservas e restauração; remover pacote | ✔ | ✖ 403 | ✖ 403 |
| Laboratório: solicitar, iniciar, desligar, excluir | ✔ (qualquer instância) | ✔ (só as próprias) | ✖ 403 |
| Laboratório: gerar acesso ao desktop | só as próprias | só as próprias | ✖ |
| Auditoria | global | só as próprias ações | ✖ 403 |
| Usuários, grupos, cotas (admin do Django) | ✔ | ✖ | ✖ |

A autorização é feita no backend (`requer_perfil` e `_obter` por recurso), não só escondendo botões. Cada negativa vira um evento `negado`.

## 3.7 Auditoria

- **Campos:** usuário, perfil, recurso, ação, instante, resultado (`ok`/`falha`/`negado`), correlação (UUID por requisição) e IP real do cliente (o nginx repassa `X-Forwarded-For`; só `127.0.0.1` é aceito como proxy).
- **Detalhe:** curto e **sem segredos**. As senhas geradas para o RDP aparecem como "senha nova gerada (não registrada)". A regressão confere que nenhum evento contém "senha", "password" ou chave privada.
- **Imutabilidade:** `EventoQuerySet.update/delete` lançam `PermissionError`, e há gatilhos no SQLite que bloqueiam `UPDATE` e `DELETE`.
- **Consultas automáticas** (`/api/metricas/`, `/api/operacoes/`, `/api/lab/info/`) não são auditadas, para não afogar a trilha.

## 3.8 Segredos

| Segredo | Onde fica | Nunca |
|---|---|---|
| `DJANGO_SECRET_KEY` | `.env` (600), gerado pelo instalador | no Git (a chave antiga que ficou no histórico foi trocada) |
| Senhas FTP e das caixas de teste | `.env` | no Git, em logs ou na auditoria |
| Chave SSH `consoleops`, chave `provisor` | `chaves/` (700) | no Git; só a **pública** do `provisor` é publicada para a base |
| Segredo HMAC do agente | `.env` (`LAB_AGENTE_SEGREDO`) e `C:\Users\<usuário>\lab-agente\segredo.txt` | no Git, na URL ou em linha de comando |
| Senha RDP de cada instância | definida no convidado via stdin do `lab-personaliza` | gravada em banco ou log; mostrada uma vez ao dono |
| Chave de assinatura do repositório APT | `/var/lib/repo-n2/gnupg` (conta `repoadm`, 700) | fora dessa conta |

O `.env.example` traz todos os nomes com valores fictícios.

## 3.9 Recuperação

| Situação | Mecanismo |
|---|---|
| Execução remota sem resposta | tarefa vira `desconhecido`; o estado é reconciliado (systemd + porta) antes de repetir |
| Configuração inválida | cada script guarda a versão, valida (`named-checkzone`, `kea-dhcp4 -t`, `postfix check`, `doveconf`, `sshd -t`) e restaura sozinho se falhar |
| SSH alterado que trancaria o console | timer `console-ssh-confirma` restaura em 90 s se o console não confirmar com uma **nova** conexão |
| SSH parado pelo painel | timer `console-ssh-guarda` (systemd, independente do SSH e do console) religa em 2 min |
| Agente do host fora do ar | operação fica "aguardando o agente" e retoma sozinha; após 10 min vira `falha` com limpeza |
| Clone parcial ou VM que não fica pronta | `falha` com limpeza: o agente apaga VM e disco do clone (nunca a base) |
| Console reiniciado no meio de uma operação | o trabalhador retoma pelo estado do banco e reconcilia com o inventário do agente |
| Relógio do Debian atrasado (estado salvo) | `lab-relogio-host.timer` acerta pela hora do host em até 1 min |

## 3.10 Decisões arquiteturais

As decisões estão em `docs/adr/`:

- ADR-001 — comunicação remota por SSH com scripts restritos;
- ADR-002 — BIND 9 e Kea com escrita por script validado;
- ADR-003 — provisionamento de VMs por agente no host com clones vinculados;
- ADR-004 — serviço exclusivo: repositório APT assinado;
- ADR-005 — servidor de aplicação e borda.
