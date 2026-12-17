# 2. Infraestrutura e máquinas virtuais

Tudo roda num único notebook. Esta seção descreve o que existe hoje (17/12/2026) e o que mudou desde a N1.

## 2.1 Host físico e hipervisor

| Item | Valor |
|---|---|
| Sistema | Windows 11 (notebook, 8 núcleos lógicos, **3,7 GiB de RAM**) |
| Hipervisor | Oracle VirtualBox 7.2.16 r174877 |
| Python no host | 3.13 (instalado por `winget`), só para o agente do laboratório |
| Agente do laboratório | `C:\Users\<usuário>\lab-agente\agente_lab.py`, escutando em `192.168.56.1:8770`, iniciado pela pasta Inicializar do Windows; regra de firewall "Agente laboratorio N2" |
| Cliente RDP | Windows App (Microsoft Store). O `mstsc.exe` não existe nesta versão do Windows |

A memória é o recurso que limita tudo. Com o Debian ligado e uma instância do laboratório ligada, sobram de 119 a 810 MB no host (ver `docs/05-testes.md`, medições). Por isso o Lubuntu fica desligado durante os testes do laboratório.

## 2.2 Máquinas virtuais

| VM | Sistema | vCPU | RAM | Disco | Papel |
|---|---|---|---|---|---|
| `Debian` | Debian 13 (trixie), kernel 6.12 | como na N1 | 768 MB | `Debian.vdi`, 20 GB dinâmico | Servidor de todos os serviços e do console |
| `Lubuntu` | Lubuntu 26.04.1 LTS (Ubuntu) | como na N1 | 1024 MB | `Lubuntu.vdi`, 25 GB dinâmico | Cliente da rede interna (navegador do console, `dig`, `apt`) |
| `BASE-LINUX-v1` | Lubuntu 26.04.1 LTS generalizado + LXQt + xrdp | 1 | 1024 MB | `BASE-LINUX-v1.vdi`, 10 393 MB, SHA-256 `57529f90afbb1d1a…` | Imagem-base do laboratório; fica sempre desligada; snapshot **`v1`** |
| `LAB-<login>-<6 hex>` | clone vinculado do snapshot `v1` | 1 ou 2 | 768 ou 1024 MB | diferencial sobre `v1` | Desktop sob demanda, criado e apagado pelo console |

As instâncias ficam em `C:\Users\<usuário>\VirtualBox VMs\lab-instancias\`. O agente só aceita operar VMs cujo nome casa com `^LAB-[a-z0-9]{1,16}-[0-9a-f]{6}$` e cuja descrição começa com `lab-n2;`. Assim, ele nunca toca no Debian, no Lubuntu nem na base.

## 2.3 Redes, interfaces e endereços

| Rede | Tipo no VirtualBox | Sub-rede | Quem participa |
|---|---|---|---|
| `lab` | Rede interna | 192.168.100.0/24 | Debian (`enp0s8`), Lubuntu |
| Host-only | Placa exclusiva de hospedeiro | 192.168.56.0/24 | host Windows (`192.168.56.1`), Debian (`enp0s9`), instâncias do laboratório |
| NAT | NAT do VirtualBox | 10.0.2.0/24 | Debian (`enp0s3`), só para atualizações e para o SSH do host |

| Máquina | Interface | Endereço | Origem |
|---|---|---|---|
| Debian | `enp0s3` (NAT) | 10.0.2.15 | DHCP do NAT; redirecionamento `127.0.0.1:2222 → 22` no host |
| Debian | `enp0s8` (`lab`) | **192.168.100.10/24** | estático |
| Debian | `enp0s9` (host-only) | **192.168.56.10/24** | estático (`/etc/network/interfaces.d/hostonly-agente`) |
| Lubuntu | `lab` | **192.168.100.20** | **reserva DHCP no Kea** (antes da N2: estático) |
| Host Windows | VirtualBox Host-Only Adapter | 192.168.56.1 | VirtualBox |
| Instâncias | host-only | 192.168.56.101 em diante (observados .104 a .108) | servidor DHCP do VirtualBox; MAC `080027xxxxxx` gerado pelo console |

Faixas da rede `lab`: infraestrutura `.10` (protegida), reservas fora do pool (ex.: `.20`), pool dinâmico do Kea `.100–.150`.

## 2.4 Serviços, portas e regras de acesso

| Serviço | Onde | Porta | Quem acessa |
|---|---|---|---|
| Console (nginx + TLS) | Debian | **8443/tcp** em 192.168.100.10 e 192.168.56.10 | navegadores; http na 8443 é redirecionado para https |
| Django (`runserver` na unidade `console-n2`) | Debian | 8000/tcp em 127.0.0.1 | só o nginx |
| Apache (site e `/repo/`) | Debian | 80/tcp | rede `lab` |
| vsftpd | Debian | 21/tcp | backend do console |
| Postfix / Dovecot | Debian | 25/tcp, 143/tcp | backend do console e clientes de teste |
| BIND 9 (`empresa.test` e reversa) | Debian | 53/udp e 53/tcp | rede `lab` |
| Kea DHCPv4 | Debian | 67/udp em `enp0s8` | rede `lab` |
| OpenSSH | Debian | 22/tcp | conta técnica `consoleops` (chave) e administração |
| chrony (NTP) | Debian | 123/udp | rede `lab` e host-only |
| Agente do laboratório | Host | **8770/tcp em 192.168.56.1** | **só 192.168.56.10**, com HMAC |
| RDP (xrdp) | instâncias | 3389/tcp | host Windows (terminal) |
| SSH de provisionamento | instâncias | 22/tcp | conta `provisor`, só de 192.168.56.10 (`from=` na chave) |

## 2.5 Topologia

```mermaid
flowchart LR
  subgraph HOST["Notebook Windows (VirtualBox 7.2)"]
    AG["Agente do laboratório\n192.168.56.1:8770\nVBoxManage"]
    WA["Windows App (RDP)"]
    subgraph LAB["rede interna lab 192.168.100.0/24"]
      LU["Lubuntu cliente\n.20 (reserva DHCP)"]
    end
    subgraph DEB["VM Debian"]
      NG["nginx :8443 TLS"] --> DJ["Django 127.0.0.1:8000\n+ trabalhador do laboratório"]
      DJ -->|SSH chave consoleops| SV["Apache, vsftpd, Postfix, Dovecot,\nBIND, Kea, OpenSSH, reprepro"]
    end
    subgraph HO["host-only 192.168.56.0/24"]
      I1["LAB-operador1-xxxxxx\nxrdp :3389, ssh provisor"]
    end
  end
  LU -->|HTTPS 8443| NG
  LU -->|DNS 53, DHCP 67, HTTP 80| SV
  DJ -->|HTTP + HMAC 8770| AG
  AG -->|clonevm, startvm, metrics| I1
  DJ -->|SSH provisor 22| I1
  WA -->|RDP 3389| I1
  DEB -.->|NTP 123 / hora do host| HO
```

Um diagrama em SVG da arquitetura do console está em `docs/diagrama-arquitetura.svg`.

## 2.6 Dependências entre serviços

- O console depende do **SSH** (executor), do **BIND/Kea/Apache/vsftpd/Postfix/Dovecot** (alvos) e, para o laboratório, do **agente do host** e da **rede host-only**.
- O agente aceita só pedidos assinados com carimbo de tempo de ±60 s. Por isso o Debian acerta o relógio pela hora do host a cada minuto (`lab-relogio-host.timer`). Sem isso, um Debian que voltou de "estado salvo" ficava horas atrasado e as operações paravam esperando o agente.
- O índice do repositório APT é assinado com validade. Clientes com relógio errado recusam o índice, e o chrony do Debian serve a hora para a rede `lab`.
- Os desktops dependem do snapshot `v1` da base. A base não pode ser apagada nem ter o snapshot trocado enquanto existirem clones.

## 2.7 O que mudou desde a N1

| Item | N1 | Agora |
|---|---|---|
| Endereço do Lubuntu | estático | DHCP do Kea com reserva `.20` (reversão em 2.8) |
| DNS do cliente | `/etc/hosts` e IP | BIND no Debian (`empresa.test`) |
| Placas do Debian | NAT + `lab` | + host-only `192.168.56.10` (laboratório) |
| Console | — | nginx TLS na 8443 + Django |
| VMs novas | — | `BASE-LINUX-v1` e as instâncias `LAB-*` |
| Host | só VirtualBox | + Python 3.13, agente, regra de firewall, Windows App |

## 2.8 Migração do cliente para DHCP e reversão

1. **No Debian:** o Kea serve o pool `.100–.150` e a reserva `MAC do Lubuntu → 192.168.100.20`, criada pelo console (aba DHCP).
2. **No Lubuntu:** a conexão da rede `lab` foi trocada de "Manual" para "Automático (DHCP)" no NetworkManager, com DNS automático (o Kea entrega `192.168.100.10` e o domínio `empresa.test`). A captura DORA mostrou `Server-ID 192.168.100.10` (T-DHCP-01).
3. **Conferência:** `ip -br a` mostra `.20`; `resolvectl status` mostra o DNS `.10`; `dig site.empresa.test` responde.
4. **Reversão:** no Lubuntu, voltar a conexão para "Manual" com `192.168.100.20/24`, gateway vazio e DNS `192.168.100.10` (ou `/etc/hosts`). No Debian nada precisa mudar: a reserva pode ficar ou ser removida pelo console. Remover a reserva não derruba a concessão ativa.

## 2.9 Recriação das VMs

| Passo | Onde / usuário | Como |
|---|---|---|
| Debian e Lubuntu | VirtualBox (GUI) | Procedimento da N1 (instalação, rede `lab`, serviços) |
| Placa host-only no Debian e IP `.56.10` | PowerShell do Windows | `infra/host/lab-fase1.ps1` (desliga o Debian, acrescenta a placa 3, religa e configura o IP; pede a senha do SSH e do sudo) |
| Imagem-base | VirtualBox: clone completo do Lubuntu → `BASE-LINUX-v1` (1 vCPU, 1024 MB, NAT + host-only); dentro da base, como `douglas` com sudo | `infra/laboratorio/base-setup.sh` instala xrdp, LXQt, OpenSSH, conta `provisor`, scripts `lab-*` e o primeiro boot, generaliza e desliga. Depois, no host: `VBoxManage snapshot BASE-LINUX-v1 take v1` |
| Agente do host | PowerShell do Windows | `infra/host/lab-fase4-agente.ps1` (copia o agente, gera o segredo fora do Git, cria a inicialização automática e a regra de firewall, grava o segredo no `.env` do console e testa) |
| Console e scripts restritos | Debian, como `douglas` com sudo | `infra/laboratorio/instala-debian.sh` (ver `docs/06-implantacao-operacao.md`) |

Para conferir a base antes de usar, calcule o SHA-256 do `BASE-LINUX-v1.vdi` no host (`Get-FileHash`). O valor deve bater com o do catálogo.
