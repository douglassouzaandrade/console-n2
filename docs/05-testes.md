# 5. Testes

## 5.1 Estratégia

| Nível | O que cobre | Como rodar |
|---|---|---|
| Unitários e de integração com dublês (`laboratorio/tests.py` e `painel/tests.py`, 21 testes) | registros DNS protegidos, operações recentes e exportação CSV da auditoria (por perfil), máquina de estados, repetição por `op_id`, cota e capacidade, perfil acima do permitido, prazos, agente fora do ar, falha com limpeza, isolamento entre usuários, leitor 403, API, HMAC, agente sem conexão | `python manage.py test laboratorio painel` (Debian, `douglas`) |
| Regressão do site contra os **serviços reais** (`tests/integracao/regressao-site.py`) | todas as abas e permissões; cada alteração é desfeita no fim do próprio teste | `gc tests\integracao\regressao-site.py \| ssh -p 2222 douglas@127.0.0.1 "cd console-n2; .venv/bin/python manage.py shell"` (PowerShell do Windows). `PARAR_SSH=0` pula a parada real do SSH (2 min) |
| Laboratório ponta a ponta (`tests/integracao/lab-*.py`) | T-VDI-01 a 04, medições, teste final pela API do site | idem, um script por teste |
| Exploratório no cliente | navegação pelo Firefox do Lubuntu e RDP pelo host | manual, com prints em `evidencias/` |

Os mocks só isolam os testes unitários. As demonstrações usam o ambiente real.

## 5.2 Resultados da regressão (17/12/2026)

| Rodada | Resultado | Observação |
|---|---|---|
| 16/12 19:20 | 46 de 49 | falhas reais: logs do BIND sem opção no script; registro DNS "ok" sem efeito (corrigidas) |
| 17/12 08:32 | 47 de 49 | causa do DNS achada: nome com 8 ou mais caracteres colado ao `IN` (corrigida) |
| 17/12 08:39 | **49 de 49** | |
| 17/12 08:44 | **57 de 57** | + SSH: `MaxAuthTries`, reinício e **parada real com recuperação independente em 123 s** |
| 17/12 08:51 | **59 de 59** | + e-mail separado com fila, caixas por usuário e Kea no painel (`PARAR_SSH=0`) |

A partir desta versão, cada rodada grava `evidencias/regressao/<instante>.json` com o commit testado.

## 5.3 Casos de teste

| ID | Requisito | Preparação | Passos | Esperado | Obtido | Evidência |
|---|---|---|---|---|---|---|
| T-BASE (HTTP) | RF-HTTP-01 | Apache ativo | `/api/http/` | 200 e duração | 200, ~10 ms | regressão |
| T-BASE (FTP) | RF-FTP-01 | vsftpd ativo | enviar → listar → baixar → abrir em `site.empresa.test/arquivos/` | 3 hashes iguais | iguais (`40a4b52e…`) | regressão; navegador do Lubuntu |
| T-BASE (e-mail) | RF-MAIL-01/02 | caixas `aluno` e `suporte` | aluno → suporte; ler INBOX e Enviados | aceite, entrega e cópia | as três | regressão |
| T-BASE (serviços) | RF-SRV-01 | — | reiniciar vsftpd pelo painel | tarefa `concluida` só após estado e porta | concluída | regressão e tela Serviços |
| T-CFG | RF-SRV-02 | — | `max_per_ip` 0→1, valor 25, restaurar | aplica, recusa 25, restaura | idem | regressão |
| T-CFG-SSH | RF-SSH-03 | SSH ativo | `MaxAuthTries` 6→5, valor 50, restaurar | `sshd -t`, nova conexão confirmada; 50 recusado | idem | regressão |
| T-SSH | RF-SSH-02 | — | reiniciar SSH; **parar SSH** pelo painel | porta 22 fecha e volta sozinha | voltou em 123 s; console operou de novo | regressão 57/57 |
| T-LOG | RF-LOG-01 | — | logs dos 7 serviços; serviço inválido; 500 linhas | ok; 400; 400 | idem | regressão |
| T-DNS-01 | RF-DNS-01 | BIND ativo | criar `regrHHMMSS A 192.168.100.99` pelo console; `dig` UDP e TCP | resposta `.99` | NOERROR `.99` | regressão |
| T-DNS-02 | RF-DNS-02 | — | entrada inválida; remover; nome inexistente | recusa; NXDOMAIN; NXDOMAIN | idem | regressão |
| T-DHCP-01 | RF-DHCP-01 | Lubuntu em DHCP | renovar e capturar DORA | Server-ID `.10`, IP da reserva | `.20`; após alterar a reserva, `.30` | N2 parte 2 (`docs/01`, 1.9) |
| T-DHCP-02 | RF-DHCP-02 | — | reserva em IP reservado; MAC inválido; criar e remover reserva | recusas; criada e removida | idem | regressão |
| T-EXT-01/02 | RF-EXT-01/02 | repositório | publicar `hello-empresa 1.1` e instalar; adulterar | instala; cliente recusa adulterado | idem | `docs/servico24/registro.md` |
| T-SEG | RF-ACE-*, RF-MAIL-03 | — | sem sessão; leitor em 9 escritas; operador em configuração e DHCP; administrador na caixa do aluno | 302; 403 em todas; 403; 403 | idem | regressão |
| T-AUD | RF-AUD-* | — | contar eventos da rodada; negados; segredos; apagar evento | ≥ 20; negados presentes; 0 segredos; `PermissionError` | 119 eventos, 14 negados, 0 segredos | regressão |
| T-VDI-01 | RF-VDI-01/02/04 | base `v1`, agente ativo | pedir pelo console, aguardar, gerar acesso, conectar por RDP | `disponivel` e desktop | 45,7 s, 58,7 s e **52,8 s**; desktop LXQt | `evidencias/laboratorio/*.jpg` |
| T-VDI-02 | RF-VDI-03 | instância disponível | repetir o pedido com o mesmo `op_id`; novo pedido; outro operador | mesma instância; cota 409; capacidade 409 | idem, 6→6 instâncias | `tests/integracao/lab-t02-t04.py` (12/12) |
| T-VDI-03 | RF-VDI-05 | parar o agente | desligar a instância; religar o agente | aguarda sem falhar nem duplicar; conclui | voltou aos 73 s, concluiu 15 s depois; 1 VM no host | `lab-t03.py` |
| T-VDI-04 | RF-VDI-06 | `operador2` sem senha utilizável | acessar/desligar/excluir instância alheia; leitor solicitar/desligar | 404; 403; auditado | idem; 6 eventos `negado` | `lab-t02-t04.py` |
| T-VDI-05 (recuperação) | RF-VDI-02 | console reiniciado e relógio atrasado | religar o Debian vindo de estado salvo | operações retomam | achou-se o problema do relógio (401 do agente) → `lab-relogio-host` | `docs/06`, 6.6 |

## 5.4 Medições do laboratório

3 ciclos de ligar e desligar com o perfil Básico (`tests/integracao/lab-medicoes.py`; detalhes em `evidencias/laboratorio/medicoes.md`):

| Métrica | Média | Faixa |
|---|---|---|
| Ligar até pronto | 46,7 s | 39,8 a 57,2 s |
| Desligar (ACPI) | 10,7 s | 8 a 14 s |
| CPU a mais no host com o desktop ocioso | +5,6 pontos | +3,2 a +8,8 |
| Memória do host usada pela VM ligada | ~350 MB | 115 a 490 MB |
| Criação do zero (clone + primeiro boot + verificação) | — | 45,7 / 58,7 / 52,8 s |

A memória variou porque o host está no limite. Isso confirma o limite de capacidade de 1 instância ativa.

## 5.5 Defeitos encontrados pelos testes e corrigidos

| Defeito | Onde apareceu | Correção |
|---|---|---|
| SSH dos clones recusava conexão (ordem `Before=ssh.socket` criava ciclo) | T-VDI-01 | unidade do primeiro boot corrigida; snapshot `v1` refeito |
| `lab-personaliza info` quebrava em pt_BR (`Mem.:`) | T-VDI-01 | leitura sem sudo com `LC_ALL=C` |
| Agente fora do ar classificado como "resultado desconhecido" (firewall descarta o SYN) | T-VDI-03 | teste de conexão antes de enviar; prazo também para resultado desconhecido |
| Relógio do Debian horas atrasado após estado salvo (HMAC 401) | retomada | `lab-relogio-host.timer` |
| Logs do BIND sem opção no script | regressão | `console-logs named` |
| Registro DNS com nome de 8 ou mais caracteres virava `nomeIN` | regressão | espaço garantido; confirmação do registro; backup no mesmo segundo |
| Horários do DNS e das configurações em UTC | passada visual | `localtime` |
| DHCP oferecia restaurar cópias `manual-*` que o backend recusava | passada visual | lista só versões restauráveis |
| Catálogo dizia "Lubuntu 25.04" | passada visual | nome e sistema lidos do `/etc/os-release` |

## 5.6 Como repetir

1. Ligue o Debian e espere 1 minuto (o relógio se acerta sozinho).
2. No PowerShell, na pasta do projeto: `gc tests\integracao\regressao-site.py | ssh -p 2222 douglas@127.0.0.1 "cd console-n2; PARAR_SSH=0 .venv/bin/python manage.py shell"`.
3. O laboratório, por último (é o que mais consome memória): `lab-final.py`, conectar pelo Windows App e depois `lab-desligar.py`.
