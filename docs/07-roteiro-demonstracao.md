# 7. Roteiro da demonstração (até 10 minutos)

**Antes de começar (5 min antes):**
- Debian ligado há pelo menos 1 minuto (relógio acertado).
- Agente rodando: `Get-NetTCPConnection -LocalPort 8770 -State Listen`.
- **Uma instância já criada e desligada**, para usar como reserva se a criação ao vivo passar do tempo.
- Lubuntu ligado com o Firefox no console (janela da VM em modo escalonado).
- Windows App aberto.
- Commit e tag à mão: `git -C ~/console-n2 log -1 --oneline`.

| Min | Onde | O que mostrar | O que dizer |
|---|---|---|---|
| 0:00 | Lubuntu, login como administrador | Visão geral: métricas reais, horário da coleta, 7 serviços (inclui Kea por UDP 67) | Versão = tag `entrega-final-n2`, commit X |
| 0:45 | Laboratórios | **Solicitar** (perfil Básico) e deixar rodando: *solicitada → em criação → iniciando* | A criação segue enquanto mostramos o resto (~50 s) |
| 1:15 | DNS | Criar `demo A 192.168.100.30` → no terminal do Lubuntu: `dig demo.empresa.test` | Versão guardada, serial, `named-checkzone`, confirmação |
| 2:15 | DHCP | Concessão do Lubuntu (`.20`), reservas; tentar reservar `.20` para outro MAC → recusa | IP fora do pool, `kea-dhcp4 -t`, restauração |
| 3:00 | Laboratórios | Instância **disponível** → "Gerar acesso" → Windows App → desktop LXQt | Clone vinculado, identidade própria, senha de uso único não registrada. Se demorar: usar a instância de reserva (Iniciar) |
| 4:30 | Serviços | Reiniciar o vsftpd (confirmação com consequência → tarefa concluída) | Sucesso só depois de conferir estado e porta |
| 5:15 | Configurações | `MaxAuthTries` do SSH | `sshd -t`, nova conexão confirma; sem confirmação volta em 90 s |
| 6:00 | Repositório (serviço exclusivo) | Pacotes, "Verificar integridade" ✔ assinatura | Problema que resolve: software interno com origem garantida |
| 6:45 | Arquivos e E-mail | Upload com hash igual; Postfix/Dovecot com fila; caixa por usuário | Administrador não lê caixa não atribuída |
| 7:30 | Sair → entrar como **leitor1** | Botões somem; tentativa direta recusada | Autorização no backend, 403 |
| 8:15 | Entrar como administrador → **Auditoria** | Eventos da demonstração com usuário, perfil, correlação; o `negado` do leitor | Trilha só de inclusão (gatilhos no SQLite) |
| 9:00 | Laboratórios | Desligar → Excluir a instância criada; histórico de estados | VM e disco removidos pelo agente; base intocada |
| 9:45 | — | Limitações: terminal RDP no host; 1 instância ativa por memória | Documentadas em `docs/01`, 1.10 |

**Se algo der errado ao vivo:**
- Agente fora do ar → mostrar o "Aguardando o agente do host" (é o T-VDI-03) e religá-lo.
- Desktop lento → usar a instância de reserva.
- Sem rede no Lubuntu → usar o console pelo host em `https://192.168.56.10:8443`.
