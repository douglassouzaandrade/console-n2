# 4. Implementação e configuração

## 4.1 Organização do código

```
config/            settings (lê o .env), urls, wsgi
painel/            serviços da N1 e Parte 2: telas, API, auditoria, tarefas
  views.py         rotas e regras (perfil, validação, auditoria)
  permissoes.py    perfil_do_usuario, requer_perfil (autorização + auditoria por requisição)
  auditoria.py     registrar(): Evento com correlação e IP real
  middleware.py    IP atrás do proxy, expiração de sessão (15 min inatividade, 8 h total)
  login.py         login com limite de tentativas (5 por usuário / 10 por IP em 5 min)
  tarefas.py       execução assíncrona de start/stop/restart com confirmação e reconciliação
  ssh.py           executor: paramiko, identidade do host, chamadas aos scripts restritos
  coleta.py        métricas (psutil), estado (systemctl show) e saúde (TCP / UDP 67)
  ftp.py           vsftpd: upload, listagem, download com SHA-256
  correio.py       SMTP/IMAP, pasta Enviados, caixas por usuário (grupos caixa_*)
  testehttp.py     teste do site (código, duração, instante)
  models.py        Evento (imutável), Tarefa, ConfigVersao, DnsVersao, EstadoSistema
  migrations/      0001–0007 (0003: gatilhos de imutabilidade; 0007: caixas de e-mail)
laboratorio/       incremento 3
  servico.py       pedidos, capacidade e cota em transação, máquina de estados, trabalhador
  agente.py        cliente HMAC do agente do host (+ teste de conexão antes de enviar)
  convidado.py     SSH ao desktop como provisor: prontidão, informações, usuário RDP
  views.py, urls.py, templates/, tests.py (21 testes no total)
infra/
  sbin/            scripts restritos instalados em /usr/local/sbin (root)
  agente-host/     agente_lab.py (roda no Windows)
  host/            scripts PowerShell do host (inventário, placa host-only, instalação do agente)
  laboratorio/     base-setup.sh, primeiro boot, lab-personaliza, relógio, instalador do Debian
  ntp/, experimento/
docs/, evidencias/
```

## 4.2 Bibliotecas (`requirements.txt`)

| Biblioteca | Versão | Uso |
|---|---|---|
| Django | 6.1.3 | web, ORM, sessão, CSRF, admin |
| paramiko | 5.1.0 | SSH para `consoleops` e `provisor` |
| psutil | 7.2.2 | métricas e sockets UDP (Kea) |
| cryptography, bcrypt, PyNaCl, cffi, pycparser, invoke | fixadas | dependências do paramiko |
| asgiref, sqlparse | fixadas | dependências do Django |
| Chart.js | local em `painel/static/painel/` | gráfico da visão geral, sem CDN |

O agente do host usa só a biblioteca padrão do Python 3.13.

## 4.3 Usuários técnicos e permissões

| Conta | Máquina | Para quê | Restrições |
|---|---|---|---|
| `douglas` | Debian | dono da aplicação e da unidade `console-n2` | sudo do administrador; não usada pelo console para ações |
| `consoleops` | Debian | executor do console | só chave; `sudo -n` apenas em `/usr/local/sbin/console-*` |
| `repoadm` | Debian | dono do repositório e da chave GnuPG | `/var/lib/repo-n2/gnupg` 700 |
| `ftpuser`, `aluno`, `suporte` | Debian | contas de teste FTP/IMAP | senhas no `.env` do console |
| `provisor` | desktops | provisionamento pelo console | senha bloqueada; chave com `restrict,from="192.168.56.10"`; sudo só em `/usr/local/sbin/lab-personaliza` |
| usuário do desktop | desktops | dono da sessão RDP | criado pelo `lab-personaliza usuario <login>`, senha por stdin |

## 4.4 Scripts restritos (`infra/sbin` → `/usr/local/sbin`)

| Script | Ações | Validação e recuperação |
|---|---|---|
| `console-servico` | start/stop/restart de apache2, vsftpd, postfix, dovecot, named, ssh | lista fechada; para o SSH arma o timer `console-ssh-guarda` (religa em 2 min) |
| `console-config` | show/apply/restore/list de `max_per_ip`, `message_size_limit`, `mail_max_userip_connections`, `MaxAuthTries`; confirm/rollback do SSH | faixa numérica; versão em `/var/lib/console-config`; valida e restaura; SSH com rollback em 90 s sem confirmação |
| `console-logs` | apache, vsftpd, postfix, dovecot, named, ssh, repositorio | 1–200 linhas |
| `console-hostname` | define o hostname | regex do nome |
| `console-dns` | list/add/del/edit/restore | nome, tipo (A/CNAME/MX) e IP privado; serial; PTR; `named-checkzone`; registro confirmado após aplicar |
| `console-dhcp` | list/reserva/restore | MAC, IP fora do pool e da infraestrutura, sem duplicata; `kea-dhcp4 -t`; troca atômica |
| `console-repo` | estado/verificar/publicar/remover | `.deb` ≤ 5 MB, nome e versão, arquitetura; reprepro como `repoadm` |

## 4.5 Unidades e serviços

| Unidade | Máquina | Observação |
|---|---|---|
| `console-n2.service` | Debian | Django (`runserver 127.0.0.1:8000 --noreload`); o `apps.ready()` liga o trabalhador do laboratório |
| `nginx`, `apache2`, `vsftpd`, `postfix`, `dovecot`, `ssh`, `named`, `kea-dhcp4-server`, `chrony` | Debian | serviços gerenciados |
| `lab-relogio-host.timer` | Debian | a cada 60 s compara com o cabeçalho `Date` do agente e acerta se a diferença passar de 5 s |
| `console-ssh-guarda` / `console-ssh-confirma` | Debian | timers transitórios criados por `systemd-run` só durante operações de SSH |
| `lab-primeiro-boot.service` | desktops | identidade própria do clone; roda uma vez (`ConditionPathExists=!/var/lib/lab-n2/personalizado`) |
| `xrdp`, `ssh` | desktops | acesso RDP e provisionamento |
| Agente | Windows | `agente-lab-n2.cmd` na pasta Inicializar → `pythonw agente_lab.py` |

## 4.6 Parâmetros (`.env`, ver `.env.example`)

| Variável | Exemplo (fictício) | Observação |
|---|---|---|
| `DJANGO_SECRET_KEY` | gerado pelo instalador | nunca no Git |
| `DJANGO_DEBUG` | `0` | `1` só para depurar |
| `STATIC_ROOT` | `/var/www/console-static` | servido pelo nginx |
| `FTP_HOST`, `FTP_USER`, `FTP_PASS` | `192.168.100.10`, `ftpuser`, `<senha>` | |
| `MAIL_HOST`, `MAIL_PASS_ALUNO`, `MAIL_PASS_SUPORTE` | `192.168.100.10`, `<senha>` | |
| `SSH_HOST`, `SSH_USER`, `SSH_KEY`, `SSH_HOSTKEY_SHA256` | `192.168.100.10`, `consoleops`, caminho, impressão | impressão: `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` sem o prefixo `SHA256:` |
| `LAB_AGENTE_URL`, `LAB_AGENTE_SEGREDO` | `http://192.168.56.1:8770`, 64 hex | o segredo é gerado pelo `lab-fase4-agente.ps1` |
| `LAB_PROVISAO_KEY` | `…/chaves/lab_provisao_ed25519` | gerada pelo instalador |

Agente (`C:\Users\<usuário>\lab-agente\agente.ini`, seção `[agente]`): `escuta = 192.168.56.1`, `porta = 8770`, `origens = 192.168.56.10`, `segredo_arquivo` (o segredo fica num arquivo separado, com no mínimo 32 caracteres), `pasta_instancias`, `base_vm = BASE-LINUX-v1`, `base_snapshot = v1`, `rede_hostonly`, `max_registradas = 3`, `cpus_max = 2`, `memoria_min_mb = 512`, `memoria_max_mb = 2048`, `vboxmanage` (caminho).

## 4.7 Laboratório: catálogo, perfis, cotas, estados e identidade

- **Catálogo:** `Imagem lubuntu2504-lxqt` (o código interno ficou do primeiro cadastro), base `BASE-LINUX-v1`, snapshot `v1`, SHA-256 do disco e tamanho. O nome e o sistema são **atualizados a partir do `/etc/os-release` do desktop** a cada verificação de prontidão (hoje: "Lubuntu 26.04 LTS Desktop", "Ubuntu 26.04.1 LTS · LXQt + xrdp").
- **Perfis:** Básico (1 vCPU, 768 MiB) e Duplo (2 vCPU, 1024 MiB).
- **Capacidade (singleton):** no máximo 1 instância ativa, 2 vCPU e 1024 MiB reserváveis, 3 VMs registradas.
- **Cota padrão por usuário:** 1 instância e 1024 MiB. Pode ser alterada por usuário no admin.
- **Estados:**

```mermaid
stateDiagram-v2
  [*] --> solicitada
  solicitada --> em_criacao
  em_criacao --> iniciando
  iniciando --> disponivel
  disponivel --> desligando
  desligando --> desligada
  desligada --> iniciando
  desligada --> em_exclusao
  em_exclusao --> excluida
  solicitada --> falha
  em_criacao --> falha
  iniciando --> falha
  falha --> em_exclusao
```

Reservam capacidade os estados `solicitada`, `em_criacao`, `iniciando`, `disponivel` e `desligando`.

- **Prontidão:** o DHCP do VirtualBox entrega o IP (lido com `VBoxManage dhcpserver findlease` pelo MAC gerado), a porta 22 responde e o SSH como `provisor` confirma o nome `lab-<MAC>`, as CPUs, a memória, o xrdp ativo e o sistema. Só então a instância vira `disponivel`, e o tempo até a prontidão é guardado em `segundos_ate_pronta`.
- **Identidade do clone:** o `lab-primeiro-boot` gera `machine-id`, hostname, chaves SSH, certificado e chaves do xrdp, remove as contas de instalação e bloqueia o root. A impressão digital da chave SSH do clone é guardada na primeira conexão (TOFU) e conferida nas seguintes.
- **Política de dados:** desligar mantém o disco; excluir apaga VM e disco (só do clone). Instâncias em `falha` são limpas automaticamente.
- **Recuperação de tarefas:** o trabalhador acorda a cada operação e periodicamente, retoma pelo estado do banco e consulta o agente antes de repetir.

## 4.8 Onde e com qual usuário cada comando roda

| Procedimento | Máquina | Usuário |
|---|---|---|
| `infra/host/*.ps1`, `VBoxManage`, Windows App | Windows | usuário do Windows |
| `infra/laboratorio/instala-debian.sh`, `manage.py` | Debian (`~/console-n2`) | `douglas` (pede sudo) |
| `infra/laboratorio/base-setup.sh` | dentro da `BASE-LINUX-v1` | usuário de instalação com sudo (removido no primeiro boot) |
| Navegação no console | Lubuntu ou host | usuários do console |
