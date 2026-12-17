# 1. Visão, requisitos e rastreabilidade

## 1.1 Problema

A empresa fictícia `empresa.test` mantém serviços de arquivos (FTP), site (HTTP), correio (SMTP/IMAP) e acesso remoto (SSH) administrados por comandos manuais, com conhecimento concentrado em poucas pessoas. Isso gera erros de operação, alterações sem rastro e dificuldade de repetir procedimentos.

## 1.2 Público-alvo

- **Administrador:** responsável pelo servidor; altera configurações e gerencia usuários.
- **Operador:** executa a rotina (iniciar/parar serviços, enviar arquivos e mensagens de teste, publicar pacotes).
- **Leitor:** acompanha métricas, logs e estado, sem alterar nada.
- **Usuário do laboratório:** solicita um desktop virtual (incremento 3).

## 1.3 Objetivos

1. Operar os serviços por um console web único, com efeito verificável no servidor.
2. Acompanhar a saúde do servidor e dos serviços em tempo quase real.
3. Rastrear toda ação por uma trilha de auditoria persistente.
4. Aplicar autorização por perfil no backend e no executor remoto.
5. Acrescentar DNS, DHCP, laboratório virtual e um serviço exclusivo (repositório de pacotes).

## 1.4 Escopo e restrições

- Ambiente: VirtualBox 7.2 num notebook Windows com 3,7 GiB de RAM; Debian 13 (servidor gerenciado e console) e Lubuntu 26.04 LTS (cliente), rede interna `lab` 192.168.100.0/24; rede host-only 192.168.56.0/24 só para o laboratório virtual.
- O console roda no próprio Debian; frontend, backend, executor e camada remota têm responsabilidades separadas, mesmo na mesma VM.
- Serviços legados sem TLS (HTTP 80, FTP 21, SMTP 25, IMAP 143) ficam restritos à rede interna; o console e a comunicação administrativa usam HTTPS e SSH.
- Dados de teste fictícios; credenciais descartáveis de laboratório.

## 1.5 Funcionalidades

| Grupo | Funcionalidades | Situação |
|---|---|---|
| Base (N1/Parte 1) | Login, perfis, visão geral com métricas e gráfico, HTTP, FTP com hash, e-mail SMTP/IMAP/Enviados, SSH com hostname, logs, operações recentes e notificações | Concluído |
| Parte 2, núcleo | Auditoria persistente, controle de serviços com tarefas, configurações com versão e restauração, HTTPS e segurança de sessão | Concluído |
| Incremento 1 | DNS (BIND 9) com CRUD de registros, serial, PTR e restauração | Concluído |
| Incremento 2 | DHCP (Kea) com concessões, reservas, versões e restauração | Concluído |
| Incremento 3 | Laboratório virtual sob demanda: agente no host, imagem-base, catálogo, perfis, cotas, capacidade, estados, prontidão, recuperação e indicadores | Concluído (T-VDI-01 a 04 e medições) |
| Incremento 4 | Repositório de pacotes assinado (categoria 24) | Concluído; validação da categoria pelo professor pendente |

## 1.6 Requisitos funcionais

Prioridade: A (obrigatório), M (importante), B (desejável).

| ID | Requisito | Prioridade | Critério de aceitação | Situação |
|---|---|---|---|---|
| RF-ACE-01 | Autenticar com usuário e senha e exibir o perfil | A | Login válido mostra usuário e perfil; inválido mostra mensagem sem detalhes internos | Concluído |
| RF-ACE-02 | Autorizar por perfil em cada requisição | A | Leitor recebe 403 em rotas de escrita mesmo por acesso direto | Concluído |
| RF-ACE-03 | Limitar tentativas de login | A | 5 falhas por usuário (10 por IP) em 5 min bloqueiam temporariamente | Concluído |
| RF-ACE-04 | Expirar sessão por inatividade e por tempo absoluto | A | 15 min de inatividade ou 8 h totais devolvem ao login sem executar a ação | Concluído |
| RF-MON-01 | Exibir CPU, memória, disco e uptime com horário e origem | A | Valores próximos de `free`, `df`, `uptime`; aviso de dados desatualizados | Concluído |
| RF-MON-02 | Estado e saúde de cada serviço | A | Ativo/inativo/falha/desconhecido e teste de porta | Concluído |
| RF-SRV-01 | Iniciar, parar e reiniciar serviços permitidos | A | Confirmação com consequência; tarefa com identificador; sucesso só após verificação | Concluído (Apache, vsftpd, Postfix, Dovecot, BIND e SSH) |
| RF-SRV-02 | Alterar configuração básica com versão e restauração | A | Valor fora da faixa recusado; validação falha preserva versão anterior | Concluído |
| RF-HTTP-01 | Testar o site com código, duração e instante | M | Código 200 e duração em ms | Concluído |
| RF-FTP-01 | Enviar, listar e baixar arquivos pelo vsftpd | A | Hash enviado = recuperado = publicado | Concluído |
| RF-MAIL-01 | Enviar por SMTP, ler por IMAP e salvar em Enviados | A | Três evidências distintas: aceite, entrega e cópia | Concluído |
| RF-SSH-01 | Consultar e alterar o hostname por operação predefinida | A | Valor anterior guardado; restauração | Concluído |
| RF-SSH-02 | Controlar o SSH com recuperação independente | A | Parar pelo painel e o SSH voltar sozinho, sem depender do console | Concluído (religado em 123 s pelo timer do systemd) |
| RF-SSH-03 | Alterar `MaxAuthTries` com validação e confirmação por nova conexão | A | `sshd -t`; sem nova conexão confirmada, rollback automático em 90 s | Concluído |
| RF-MAIL-02 | Postfix e Dovecot separados, com estado, porta, fila e logs | A | Tabela própria na aba E-mail | Concluído |
| RF-MAIL-03 | Caixas de teste atribuídas por usuário | A | Administrador não lê caixa não atribuída (403 auditado) | Concluído |
| RF-LOG-01 | Consultar logs por serviço com limite e filtro | A | Lista fixa de serviços, 20 a 200 linhas | Concluído |
| RF-AUD-01 | Registrar ações em trilha imutável | A | Evento com usuário, perfil, recurso, ação, resultado e correlação; UPDATE/DELETE bloqueados | Concluído |
| RF-AUD-02 | Consultar auditoria por perfil | A | Administrador global; operador as próprias; leitor 403 | Concluído |
| RF-DNS-01 | Criar, alterar e remover registros | A | Consulta do Ubuntu reflete a versão aplicada | Concluído |
| RF-DNS-02 | Validar, versionar e restaurar a zona | A | Entrada inválida recusada; NXDOMAIN para nome inexistente; restauração | Concluído |
| RF-DHCP-01 | Listar concessões reais | A | Tabela com IP, MAC, cliente, validade e situação | Concluído |
| RF-DHCP-02 | Criar, alterar e remover reservas validadas | A | Conflitos recusados; reserva observada após renovação | Concluído |
| RF-EXT-01 | Publicar, remover e listar pacotes do repositório | A | Cliente instala a versão publicada | Concluído |
| RF-EXT-02 | Verificar integridade do repositório | A | Adulteração detectada pelo console e recusada pelo cliente | Concluído |
| RF-VDI-01 | Catálogo de imagens e perfis | A | Uma imagem Linux versionada e dois perfis | Concluído (Lubuntu 26.04 LTS, SHA-256 do disco; Básico e Duplo) |
| RF-VDI-02 | Criar, iniciar, desligar e excluir instâncias | A | VM com UUID e proprietário próprios | Concluído |
| RF-VDI-03 | Cota, reserva de capacidade e recusa | A | Sem duplicação nem reserva acima do limite | Concluído (T-VDI-02) |
| RF-VDI-05 | Agente do host fora do ar não falha nem duplica | A | Operação aguarda e retoma sozinha | Concluído (T-VDI-03) |
| RF-VDI-06 | Isolamento entre usuários | A | Outro usuário recebe 404; leitor 403; auditado | Concluído (T-VDI-04) |
| RF-VDI-04 | Desktop remoto acessível | A | Sessão RDP funcional | Concluído, com adaptação: o terminal é o host Windows (Windows App), ver 1.10 |

## 1.7 Requisitos não funcionais

| ID | Requisito | Critério | Situação |
|---|---|---|---|
| RNF-01 | HTTPS no console | nginx com TLS 1.2/1.3 na porta 8443; Django só em 127.0.0.1 | Concluído |
| RNF-02 | Cookies seguros | `Secure`, `HttpOnly`, `SameSite=Lax`, CSRF | Concluído |
| RNF-03 | Segredos fora do Git | `.env` e `chaves/` no `.gitignore`; `.env.example` sem valores | Concluído |
| RNF-04 | Privilégio mínimo | Conta `consoleops` só executa scripts restritos por `sudo` | Concluído |
| RNF-05 | Identidade do servidor SSH | Impressão digital fixa; divergência recusa a conexão | Concluído |
| RNF-06 | Atualização ≤ 5 s | Polling de métricas a cada 5 s | Concluído |
| RNF-07 | Acessibilidade | Rótulos, estado por texto além da cor, uso por teclado | Concluído |
| RNF-08 | Responsividade | Layout utilizável abaixo de 700 px | Concluído |
| RNF-09 | `DEBUG=False` e segredos fora do código | Páginas de erro genéricas; `SECRET_KEY` no `.env` | Ver 1.10 |
| RNF-10 | Relógios coerentes | Debian acerta o relógio pela hora do host a cada minuto (`lab-relogio-host`) | Concluído |

## 1.8 Casos de uso

### UC-01 Alterar registro DNS (incremento 1)
- **Ator:** administrador. **Pré-condição:** autenticado; BIND ativo.
- **Fluxo principal:** abre DNS → informa nome, tipo e valor → confirma → o script restrito valida, incrementa o serial, verifica com `named-checkzone`, guarda a versão anterior e recarrega → o console mostra o registro e o Ubuntu o resolve.
- **Alternativa de falha:** valor inválido ou duplicado é recusado sem tocar na zona; falha de validação restaura a versão anterior.
- **Resultado:** registro aplicado e evento de auditoria.

### UC-02 Criar reserva DHCP (incremento 2)
- **Ator:** administrador. **Pré-condição:** Kea ativo.
- **Fluxo principal:** informa MAC, IP fora da faixa dinâmica e nome → confirma → validação, cópia, `kea-dhcp4 -t`, troca atômica e reinício → o cliente recebe o IP reservado na renovação.
- **Alternativa de falha:** IP na faixa dinâmica, de infraestrutura ou duplicado é recusado; serviço que não sobe volta à versão anterior.
- **Resultado:** reserva gravada, concessão observada e auditoria. Remover a reserva não revoga a concessão ativa.

### UC-03 Solicitar desktop virtual (incremento 3)
- **Ator:** usuário do laboratório. **Pré-condição:** cota disponível; agente do host ativo.
- **Fluxo principal:** escolhe imagem e perfil → o backend reserva capacidade e cota numa transação (com identificador de operação para repetição segura) → o trabalhador pede ao agente o clone vinculado do snapshot `v1` e liga a VM → o IP vem da concessão DHCP host-only → o console entra por SSH com chave própria, confere nome, CPU, memória, xrdp e sistema → estado `disponivel` → o usuário gera uma senha RDP de uso único e conecta.
- **Alternativa de falha:** sem capacidade ou cota, recusa; agente fora do ar, a tarefa fica pendente e é reconciliada; clone parcial é limpo.
- **Resultado:** instância com UUID e proprietário próprios.

### UC-04 Publicar pacote (incremento 4)
- **Ator:** operador ou administrador.
- **Fluxo principal:** envia o `.deb` → validação no navegador e no backend → transferência por SFTP à pasta de entrada da conta técnica → validação de nome, versão, arquitetura e tamanho no script restrito → `reprepro includedeb` com assinatura → hash conferido nas duas pontas.
- **Alternativa de falha:** arquivo não `.deb`, versão repetida ou acima de 5 MB é recusado.
- **Resultado:** cliente instala com `apt`; evento de auditoria.

### UC-05 Consultar auditoria
- **Ator:** administrador (global) ou operador (próprias ações).
- **Fluxo:** filtra por resultado e texto → pagina os eventos.
- **Falha:** leitor recebe 403, e a tentativa é registrada como `negado`.

### UC-06 Recuperar de falha de serviço
- **Ator:** operador.
- **Fluxo:** a visão geral mostra o serviço inativo → o operador inicia pela tela Serviços → a tarefa confirma estado e porta → a auditoria registra.
- **Falha:** executor sem resposta → resultado desconhecido; o sistema reconcilia o estado antes de nova tentativa.

## 1.9 Rastreabilidade

Versão de referência: a tag `entrega-final-n2` (a criar; ver `docs/06-implantacao-operacao.md`).

| Requisito | Componente | Teste | Evidência |
|---|---|---|---|
| RF-ACE-02 | `painel/permissoes.py` (`requer_perfil`) | T-SEG | 403 do leitor e evento `negado` na auditoria |
| RF-ACE-03/04 | `painel/login.py`, `painel/middleware.py` | T-SEG | eventos `login falha/negado` e `sessao expirada` |
| RF-SRV-01 | `painel/tarefas.py`, `infra/sbin/console-servico` | T-BASE | vsftpd parado/iniciado, `421`/envio falho, auditoria `tarefa` |
| RF-SRV-02 | `infra/sbin/console-config`, `ConfigVersao` | T-BASE | `421 too many connections` com `max_per_ip=1`; restauração |
| RF-FTP-01 | `painel/ftp.py` | T-BASE | SHA-256 iguais (enviado, recuperado, publicado) |
| RF-MAIL-01 | `painel/correio.py` | T-BASE | `doveadm search` INBOX UID 11 e Sent UID 4; fila vazia |
| RF-AUD-01 | `Evento` + gatilhos SQLite | T-AUD | UPDATE bloqueado no ORM e no banco |
| RF-DNS-01/02 | `infra/sbin/console-dns`, tela `/dns/` | T-DNS-01, T-DNS-02 | `dig` no Ubuntu, NXDOMAIN, restauração |
| RF-DHCP-01/02 | `infra/sbin/console-dhcp`, tela `/dhcp/` | T-DHCP-01, T-DHCP-02 | captura DORA com `Server-ID 192.168.100.10`; IP `.30` após alterar a reserva; recusas na auditoria |
| RF-EXT-01/02 | `infra/sbin/console-repo`, tela `/repositorio/` | T-EXT-01, T-EXT-02 | `hello-empresa 1.1` no cliente; "tamanho inesperado 811 != 800" |
| RF-SSH-02/03 | `infra/sbin/console-servico`, `infra/sbin/console-config`, `painel/ssh.py` | T-SSH, T-CFG-SSH | regressão 57/57: `MaxAuthTries` 6→5 confirmado e restaurado; SSH parado e religado sozinho em 123 s |
| RF-MAIL-02/03 | `painel/correio.py`, `api_email_estado`, migração `0007_caixas_email` | T-BASE, T-SEG | regressão 59/59: administrador 403 na caixa do aluno; fila do Postfix |
| RF-VDI-01/02 | `laboratorio/servico.py`, `infra/agente-host/agente_lab.py` | T-VDI-01 | pronto em 45,7 s, 58,7 s e 52,8 s; desktop LXQt por RDP (`evidencias/laboratorio/`) |
| RF-VDI-03 | `servico.solicitar` (transação, `op_id`) | T-VDI-02 | repetição devolve a mesma instância; cota e capacidade 409 |
| RF-VDI-05 | `agente.py` (`_conectavel`), trabalhador | T-VDI-03 | desligamento aguardou o agente e concluiu 15 s após a volta |
| RF-VDI-06 | `views._obter`, auditoria | T-VDI-04 | operador2 404, leitor1 403, 6 eventos `negado` |

## 1.10 Pendências e limitações

- **Terminal do desktop virtual:** o enunciado pede acesso pelo Ubuntu cliente. Os desktops ficam na rede host-only 192.168.56.0/24, que o Lubuntu (só na rede interna `lab`) não alcança, e o host tem só 3,7 GiB de RAM para Debian, Lubuntu e um desktop ao mesmo tempo. Adotou-se a alternativa prevista no enunciado: o host Windows é o terminal (Windows App, já que o `mstsc` não existe mais nesta versão do Windows). O console continua sendo usado pelo Lubuntu.
- **Capacidade:** uma instância ativa por vez (1 vCPU/768 MiB ou 2 vCPU/1024 MiB); a medição mostrou só 119 a 810 MB livres no host com uma VM ligada.
- **Validação da categoria 24** (serviço exclusivo) pelo professor: pendente.
- **Repositório remoto, tag `entrega-final-n2` e hash:** registrar em `README.md` quando publicados.
- O console é servido pelo `runserver` do Django dentro da unidade systemd `console-n2`, atrás do nginx com TLS (ver ADR-005).
