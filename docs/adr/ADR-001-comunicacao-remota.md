# ADR-001 — Comunicação remota: SSH com chave e scripts restritos

**Situação:** aceita (N2, Parte 1), estendida na Parte 2.

## Contexto
O console precisa executar ações privilegiadas (systemctl, editar zona DNS, reservas DHCP, reprepro, sshd) num servidor Linux, sem dar ao processo web poder de root e sem montar comandos a partir do texto digitado pelo usuário (OWASP: injeção de comandos).

## Alternativas
1. Rodar o Django como root e chamar `subprocess` direto.
2. Agente HTTP próprio no Debian, com API e autenticação.
3. **SSH com chave para uma conta técnica (`consoleops`) que só pode usar `sudo` em scripts restritos `/usr/local/sbin/console-*`**, que recebem argumentos de lista fechada e validam de novo.
4. Ferramentas de automação (Ansible, Salt).

## Escolha
Opção 3.

## Justificativa
- Privilégio mínimo: o Django roda como usuário comum; a conta técnica não tem shell útil fora dos scripts.
- A identidade do servidor é verificada por impressão digital fixa, e uma divergência recusa a conexão.
- O protocolo é padrão, auditável no próprio `journalctl -u ssh` e funciona igual se o console for para outra máquina.
- Cada script é pequeno, testável e faz validação, versão e restauração no mesmo lugar.
- Ansible seria pesado para 768 MB de RAM e demorado por operação.

## Consequências
- O SSH vira dependência crítica do console. Para poder parar e alterar o SSH pelo painel, a Parte 2 acrescentou **recuperação independente**: timers do systemd (`console-ssh-guarda`, `console-ssh-confirma`) que religam ou restauram o SSH sem depender do console nem do próprio SSH.
- Toda ação nova exige um script novo (ou uma ação nova num script) e a entrada correspondente no sudoers.
