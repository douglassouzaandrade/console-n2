# 0. Base do projeto: N1 (servidores) e N2 Parte 1 (console)

Esta seção registra o ponto de partida sobre o qual a N2 foi construída: a infraestrutura da N1 e o console da Parte 1. Os resultados da N1 foram demonstrados na avaliação da N1. Aqui ficam a configuração adotada, os procedimentos para repetir os testes e a conferência atual. A configuração efetiva do Debian é conferida por `tests/integracao/verifica-base-n1.sh`, que grava `evidencias/n1/verificacao-<data>.txt` a cada implantação (somente leitura, sem segredos).

## 0.1 N1 — infraestrutura e servidores

### Ambiente e rede

- **VMs:** Debian 13 como servidor multihomed e Ubuntu (Lubuntu) como cliente, no VirtualBox.
- **Adaptadores do Debian:** o 1 é NAT (`enp0s3`, endereço dinâmico, rota padrão via 10.0.2.2) e o 2 é a rede interna `lab` (`enp0s8`, **192.168.100.10/24**).
- **Cliente:** Lubuntu na rede interna `lab`, **192.168.100.20/24**.
- **Camada 2:** as duas VMs estão no mesmo segmento por estarem na mesma rede interna `lab`. Estar na mesma sub-rede não basta se a rede interna for outra.
- **Roteamento:** o Debian alcança o cliente pela rota conectada `192.168.100.0/24 dev enp0s8` e a Internet pela rota padrão da NAT (maior prefixo vence). Não há gateway na rede `lab` e o Debian não roteia entre as redes.
- **Persistência:** os endereços ficam no gerenciador de rede de cada máquina (`/etc/network/interfaces` no Debian; NetworkManager no Lubuntu), e não em `ip addr add`. Todos os serviços ficam habilitados no boot.
- **Nomes:** na N1 os nomes vinham do `/etc/hosts` (`192.168.100.10 site.empresa.test mail.empresa.test`). Na N2 passaram para o BIND (ver `docs/02`, 2.7).

### Mapa dos serviços

| Serviço | Portas | Papel |
|---|---|---|
| Apache | 80 | site da empresa e listagem `/arquivos/` |
| vsftpd | 21 e passivas 30000–30010 | upload/download de `ftpuser` |
| Postfix | 25 | entrega interna para `empresa.test` |
| Dovecot | 143 | leitura IMAP das caixas Maildir, pasta Enviados |
| OpenSSH | 22 | administração por chave |

### FTP e publicação pelo Apache, sem programação

- **Diretórios:** `/srv/portal` (root, 755, não gravável) e `/srv/portal/arquivos` (`ftpuser:portal`, **2750**, com setgid para os arquivos novos herdarem o grupo `portal`). O `www-data` está no grupo `portal`: **lê, mas não grava**.
- **vsftpd:** escuta só em 192.168.100.10, sem anônimo, `chroot_local_user`, `local_root=/srv/portal`, `local_umask=027` (arquivos 640), modo passivo 30000–30010, `port_enable=NO`. Só `ftpuser` está em `/etc/vsftpd.user_list`.
- **Apache** (`conf-available/arquivos-n1.conf`): `Alias /arquivos/`, listagem automática restrita a 192.168.100.0/24. Só nomes simples com extensão pdf, txt, png, jpg ou jpeg são servidos (`SetHandler default-handler`); scripts nunca são executados.
- **Prova da integração:** o mesmo arquivo enviado por FTP aparece em `http://site.empresa.test/arquivos/`. Os três SHA-256 (original, cópia por FTP e cópia por HTTP) coincidem. `sudo -u www-data test -r` dá 0 e `test -w` no diretório dá diferente de 0.

### Correio: Postfix e Dovecot

- **Contas:** `aluno` e `suporte`, com `~/Maildir/{cur,new,tmp}` em 700. O Apache não acessa as caixas.
- **Postfix:** `myhostname = mail.empresa.test`, `mydomain = empresa.test`, `inet_interfaces = 127.0.0.1, 192.168.100.10` (ver a conferência abaixo), `home_mailbox = Maildir/`. Sem relay (`reject_unauth_destination`), e só aceita clientes de 127.0.0.0/8 e 192.168.100.0/24 (`/etc/postfix/clientes-n1`, mapa CIDR).
- **Dovecot 2.4:** `conf.d/99-laboratorio.conf` com `protocols = imap`, `listen = 127.0.0.1, 192.168.100.10`, `mail_driver = maildir`, `mail_path = ~/Maildir`, autenticação em texto claro aceita **só** nesta rede isolada (`ssl = no`). Mantém a autenticação das contas Linux do pacote.
- **Cliente:** Thunderbird no Lubuntu com as duas contas (IMAP 143, SMTP 25 sem autenticação, só no laboratório), com cópia em **Enviados do servidor IMAP**, e não em Pastas locais. Aceitação, fila, entrega e cópia em Enviados são evidências distintas (`postqueue -p`, `doveadm search`, `doveadm mailbox list`).

### SSH

- **Acesso:** conta administrativa com sudo. A impressão digital da chave do servidor foi comparada no console antes da primeira conexão (`ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`).
- **Chave:** chave ed25519 exclusiva do cliente com frase-senha.
- **Configuração:** `/etc/ssh/sshd_config.d/00-n1.conf` com `PermitRootLogin no`, `PubkeyAuthentication yes` e `AllowUsers`, validado com `sshd -t` e `sshd -T` antes do `reload`, mantendo uma sessão aberta até a segunda conexão funcionar.
- **N2:** o `AllowUsers` foi revisado para incluir a conta técnica `consoleops` do console.

### Falhas, observabilidade e recuperação

- **Experimentos de falha da N1:** parar o vsftpd (o upload falha e o HTTP continua lendo); parar o Apache (o site cai e o FTP continua); parar o Dovecot (nova consulta IMAP falha e o SMTP continua entregando); tirar a leitura do grupo de um PDF (o FTP lê e o HTTP recusa). O registro segue sintoma, hipótese, diagnóstico, causa, correção e reteste. Na N2, os mesmos efeitos podem ser repetidos pela aba Serviços, e a regressão confere o restart do vsftpd.
- **Captura:** `tcpdump -ni enp0s8 -w n1-servicos.pcap` com ARP, ICMP, HTTP, FTP (controle e passivas), SMTP, IMAP e SSH. Os protocolos sem TLS mostram o conteúdo e o SSH não. Uma captura assim contém credenciais de teste e, por isso, **não** vai para o repositório.
- **Recuperação:** restaurar só o arquivo afetado, validar (`apache2ctl configtest`, `postfix check`, `doveconf -n`, `sshd -t`) e reiniciar o serviço correspondente. Snapshot não substitui diagnóstico.

### Conferência no Debian (17/12/2026, `evidencias/n1/verificacao-20261217-0937.txt`)

| Item | Encontrado | Situação |
|---|---|---|
| Interfaces | `enp0s3` 10.0.2.15 (NAT, rota padrão via 10.0.2.2), `enp0s8` 192.168.100.10/24, `enp0s9` 192.168.56.10/24 | conforme (a `enp0s9` é da N2) |
| Gerenciador de rede | `networking` (ifupdown) ativo; NetworkManager e systemd-networkd inativos | conforme: só um mecanismo |
| Serviços no boot | apache2, vsftpd, postfix, dovecot, ssh, named, kea-dhcp4-server, nginx, console-n2, chrony: todos `enabled` e `active` | conforme |
| vsftpd | todas as diretivas da seção acima, uma vez cada; `user_list` = `ftpuser`; escuta só em 192.168.100.10:21 | conforme |
| `/srv/portal/arquivos` | `drwxr-s--- ftpuser portal`; `www-data` no grupo `portal` | conforme (2750 com setgid) |
| Apache | `arquivos-n1.conf` e `repo-n2.conf` habilitados; `Syntax OK` | conforme |
| Postfix | `myhostname`, `mydomain`, `myorigin`, `mydestination`, `home_mailbox`, `smtpd_relay_restrictions` e o mapa `clientes-n1` (127/8 e 192.168.100.0/24 OK, resto REJECT); `postfix check` ok | conforme; **`inet_interfaces` estava `all`**: ajustado para `127.0.0.1, 192.168.100.10` |
| Dovecot 2.4 | `protocols = imap`, `mail_driver = maildir`, `mail_path = ~/Maildir`, `auth_mechanisms = plain login`, `auth_allow_cleartext = yes`; caixas INBOX e Sent em `aluno` e `suporte` | conforme; **escutava em todas as interfaces**: `listen = 127.0.0.1, 192.168.100.10` aplicado |
| SSH | `sshd -t` ok; `PermitRootLogin no`, `PubkeyAuthentication yes`, `AllowUsers douglas consoleops`, `MaxAuthTries 6`; arquivos `00-n1.conf` e `00-console.conf`; chave ED25519 `SHA256:8isyuAIja5Cw4jB072DNxA7Jeria7QFN8N4LAuclFa0` | conforme. A autenticação por senha continua permitida para a conta administrativa (recurso de recuperação pelo console da VM) |
| DNS | `site`, `correio` e `ns1` → 192.168.100.10; PTR de .10 → `debian.empresa.test` | **`mail.empresa.test` não existia no BIND** (vinha do `/etc/hosts` da N1): registro criado pelo console |
| Kea | `kea-dhcp4 -t` ok | conforme |
| Contas | `douglas` (sudo), `consoleops`, `repoadm`, `ftpuser`, `aluno`, `suporte`, todas sem sudo exceto `douglas`; `consoleops` só com `sudo` em `/usr/local/sbin/console-*` | conforme |

O cliente Lubuntu é conferido pelo uso: o navegador abre `site.empresa.test` pelo nome (DNS) e recebe `.20` do Kea.

## 0.2 N2 Parte 1 — console integrado

- **Mockup avançado:** `docs/mockup/mockup-console-n2.html`, com menu, servidor selecionado sempre visível, estados por texto e cor, e telas de HTTP, arquivos, e-mail, SSH e logs.
- **Aplicação:** Django com login, sessão e saída, e perfis administrador, operador e leitor verificados no backend.
  - **HTTP:** estado do Apache, código, duração e instante do teste, link para o site e para os arquivos.
  - **FTP:** envio pelo formulário, transferido ao vsftpd **por FTP** (sem cópia direta no disco), listagem e download, com o hash conferido.
  - **E-mail:** envio SMTP, leitura IMAP, cópia em Enviados pelo backend, e a interface distingue falha de envio de falha ao salvar a cópia (sem reenvio automático).
  - **SSH:** conexão real com identidade verificada; altera e restaura o hostname por operação predefinida, com privilégio limitado.
  - **Logs técnicos:** lista fixa de serviços e limite de linhas.
- **Acompanhamento:** estado de cada serviço (ativo/inativo/falha/desconhecido), CPU, memória, disco e uptime com unidades e o nome do servidor, duração do teste HTTP, gráfico com amostras reais de CPU e memória, instante da última atualização com aviso de dados desatualizados, operações recentes e notificações.
- **Segredos:** chave SSH e senhas no `.env` e em `chaves/`, fora do Git e do navegador.

A Parte 2 evoluiu esse mesmo código. Ela acrescentou auditoria persistente, controle de serviços (incluindo o SSH com recuperação independente), configurações versionadas, HTTPS, DNS, DHCP, laboratório virtual e o repositório de pacotes (ver `docs/01`).
