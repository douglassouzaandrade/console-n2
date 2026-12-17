# ADR-003 — Provisionamento de VMs: agente no host e clones vinculados

**Situação:** aceita (incremento 3).

## Contexto
O console roda dentro de uma VM (Debian), mas as VMs do laboratório precisam ser criadas no hipervisor do host físico (VirtualBox no Windows), com 3,7 GiB de RAM e disco limitado. O enunciado proíbe dar ao console acesso irrestrito ao host.

## Alternativas
1. Expor o `vboxwebsrv` (API SOAP do VirtualBox) ao Debian.
2. SSH do Debian para o Windows, executando `VBoxManage` livre.
3. **Agente próprio no host**, com HTTP restrito à rede host-only, HMAC, lista fechada de operações e só sobre VMs `LAB-*`.
4. Clones completos ou instalação automática a cada pedido (cloud-init/preseed) em vez de clones vinculados.

## Escolha
Opção 3, com **clones vinculados** (`clonevm BASE-LINUX-v1 --snapshot v1 --options link`) e identidade gerada no primeiro boot (machine-id, hostname `lab-<fim do MAC>`, chaves SSH, certificado do xrdp; exclusão das contas de instalação).

## Justificativa
- O `vboxwebsrv` e o SSH ao Windows dariam poder total sobre o hipervisor. O agente só sabe criar, ligar, desligar, consultar e apagar VMs `LAB-*` com descrição `lab-n2;`.
- O HMAC, com carimbo de ±60 s e nonce de uso único, impede repetição e pedidos de outra origem. O agente só escuta em 192.168.56.1 e só aceita 192.168.56.10.
- O clone vinculado cria a VM em cerca de 4 s, ocupa só o diferencial e fica pronto em 40 a 58 s. Um clone completo copiaria 10 GB a cada pedido.
- O agente usa só a biblioteca padrão do Python, o que dá menos superfície e não precisa de `pip` no host.

## Consequências
- A base e o snapshot `v1` não podem mudar enquanto houver clones; corrigir a base exige apagar os clones e refazer o `v1`.
- O host precisa de Python e de uma regra de firewall, e o relógio do Debian precisa ficar coerente com o do host (ver `lab-relogio-host`).
- Capacidade limitada a uma instância ativa (decisão de capacidade registrada no singleton `Capacidade`).
