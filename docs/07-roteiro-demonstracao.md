# 7. Roteiro da demonstração (até 10 minutos)

Roteiro objetivo da apresentação, consistente com a versão marcada pela tag `entrega-final-n2`. Segue a divisão de tempo sugerida no enunciado (seção 13). Tudo é mostrado ao vivo, com dados do ambiente real.

## 7.1 Preparação (antes de começar, fora dos 10 minutos)

| Passo | Onde | Conferência |
|---|---|---|
| Ligar o Debian e esperar o console | VirtualBox | `https://192.168.100.10:8443/` abre a tela de login |
| Conferir o agente do laboratório | Windows (sobe sozinho com o Windows; ver `docs/06`, problemas comuns) | aba Laboratório mostra o host com capacidade disponível, sem "Aguardando o agente do host"; esperar 1 min pelo ajuste do relógio |
| Ligar o Lubuntu | VirtualBox | recebe `192.168.100.20` do Kea; navegador abre `https://site.empresa.test` |
| Deixar abertas no Lubuntu | Firefox | aba 1: console como `douglas` (administrador); aba 2: janela privada para `leitor1`; terminal aberto |
| Ter o pacote da nova versão no Lubuntu | terminal do Lubuntu | `~/hello-empresa_1.2_all.deb` (ver 7.4) |
| Fechar programas desnecessários no Windows | host | memória livre suficiente para um desktop (ver `evidencias/laboratorio/medicoes.md`) |
| Instância reserva | console | `LAB-operador1-c797e0` existe desligada, pronta para ligar se a nova solicitação passar do tempo |

## 7.2 Problema, arquitetura e aplicação (1 min)

- Problema: serviços administrados por comandos manuais, sem rastro e sem volta atrás.
- Mostrar o diagrama `docs/diagrama-arquitetura.svg`: navegador → nginx (HTTPS) → Django → executor por SSH com scripts restritos (`consoleops`) e agente HMAC no host para as VMs.
- Aplicação no Campus Acopiara: um único console para a equipe de TI operar DNS, DHCP, laboratórios virtuais para as turmas e o repositório interno de pacotes, com perfis e auditoria.
- **Nesse momento, iniciar o provisionamento** (aba Laboratório, como `operador1`): solicitar um desktop do catálogo "Lubuntu 26.04 LTS Desktop". Ele segue sozinho enquanto o resto é mostrado.

## 7.3 DNS e DHCP: operação no console e efeito no cliente (2 min)

**DNS (aba DNS):**
1. Criar o registro `demo A 192.168.100.10`. O console valida com `named-checkzone`, incrementa o serial, recarrega o BIND e confirma o registro.
2. No terminal do Lubuntu: `dig +short demo.empresa.test` → `192.168.100.10`.
3. Mostrar o histórico de versões da zona e excluir o registro (ou restaurar a versão anterior); repetir o `dig` → sem resposta.

**DHCP (aba DHCP):**
1. Mostrar as concessões reais do Kea: o Lubuntu aparece com `192.168.100.20`.
2. Mostrar a reserva do MAC do Lubuntu e explicar a diferença entre reserva, concessão e renovação.
3. No Lubuntu: `ip -br address` e `resolvectl status` → endereço e servidor DNS `192.168.100.10` entregues pelo DHCP.

## 7.4 Laboratório virtual: solicitação, perfil, progresso e acesso remoto (3 min)

1. Voltar à aba Laboratório: mostrar o progresso da solicitação feita no início (estados *solicitada → em criação → iniciando → disponível*), o perfil escolhido (vCPU/memória), a cota do usuário e a capacidade do host.
2. Quando estiver *disponível* (medido entre 40 e 58 s): mostrar IP, usuário e o botão de acesso. Abrir a sessão RDP pelo Windows App no host e mostrar o desktop LXQt.
3. Na sessão remota: `hostnamectl`, `nproc`, `free -h`, `ip -br address` → nome da instância, recursos do perfil e rede host-only.
4. Desligar a instância pelo console e mostrar o estado confirmado (*desligada*) e o evento na auditoria.
5. **Se passar do tempo:** mostrar o estado real da nova solicitação e ligar a instância reserva `LAB-operador1-c797e0` para o acesso.

Limitação dita em voz alta: o terminal do desktop é o host Windows (o Lubuntu não alcança a rede host-only) e o host comporta uma instância ativa por vez.

## 7.5 Serviço exclusivo: repositório APT assinado (2 min)

Preparação do pacote (antes da apresentação, no Lubuntu):

```
mkdir -p hello-1.2/DEBIAN hello-1.2/usr/bin
printf 'Package: hello-empresa\nVersion: 1.2\nArchitecture: all\nMaintainer: Douglas <douglas@empresa.test>\nDescription: ferramenta interna de exemplo\n' > hello-1.2/DEBIAN/control
printf '#!/bin/sh\necho "hello-empresa 1.2"\n' > hello-1.2/usr/bin/hello-empresa && chmod 755 hello-1.2/usr/bin/hello-empresa
dpkg-deb --build --root-owner-group hello-1.2 hello-empresa_1.2_all.deb
```

Na apresentação:
1. Aba Repositório: estado atual (`hello-empresa` 1.1, impressão digital da chave, assinatura válida).
2. Publicar `hello-empresa_1.2_all.deb`: o console valida cabeçalho, versão e tamanho e confere o SHA-256 nas duas pontas.
3. No Lubuntu: `sudo apt update && sudo apt install hello-empresa` e depois `hello-empresa` → `hello-empresa 1.2`.
4. Botão "Verificar integridade": assinatura e hashes conferidos.
5. Resultado do experimento (`evidencias/servico24/experimento.md`): o índice cresce linearmente (~400 B por pacote), mas o tempo de `apt update` não mudou de 10 para 200 pacotes nesta escala. O teste de adulteração (T-EXT-02) mostrou o cliente recusando o pacote alterado.

## 7.6 Autorização, auditoria e evidência de recuperação (1 min)

1. Na janela privada, como `leitor1`: tentar uma ação de escrita (por exemplo, parar um serviço ou solicitar desktop) → **403**.
2. Como `douglas`, aba Auditoria: o evento `negado` do `leitor1` com perfil, recurso e correlação, junto com as operações feitas na demonstração.
3. Recuperação (mostrar evidência, sem interromper o SSH ao vivo): a regressão registrou o SSH parado pelo console e restabelecido sozinho em 123 s pelo temporizador de guarda, e a alteração de `MaxAuthTries` com confirmação por nova conexão e reversão automática. Ver `docs/05-testes.md`.

## 7.7 Repositório, documentação, versão, limites e conclusão (1 min)

- Repositório: https://github.com/douglassouzaandrade/console-n2, tag `entrega-final-n2` (`git rev-list -n 1 entrega-final-n2`).
- Documentação: `docs/00` (base da N1 e conferência no Debian) até `docs/06`, ADRs, diagrama e evidências.
- Testes: 14 unitários, regressão de 59/59 contra os serviços reais, T-VDI-01 a 04 aprovados.
- Concluído: base N1 conferida, DNS, DHCP, laboratório virtual, serviço exclusivo e auditoria.
- Limites: uma instância ativa por vez; terminal do desktop no host Windows; Django por `runserver` atrás do nginx; validação da categoria 24 pendente do professor.
