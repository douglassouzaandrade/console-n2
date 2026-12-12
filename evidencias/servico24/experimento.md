# Experimento de desempenho: repositório de pacotes (serviço 24)

Data da execução: 12/12/2026, 15:29 a 15:31 (horário de Fortaleza).
Ambiente: Debian 13 (servidor, 192.168.100.10, 715 MB de RAM) e Lubuntu 25.04 (cliente, 192.168.100.20), rede interna `lab` do VirtualBox, no mesmo computador físico.

## Hipótese

O tempo de `apt update` e o tamanho do índice crescem com o número de pacotes publicados, enquanto o tempo de instalação depende do tamanho do pacote, e não da quantidade de pacotes no repositório.

## Método

- **Carga controlada:** rodadas com 10, 50, 100 e 200 pacotes pequenos (`exp-pkg-0001` em diante, cerca de 800 B cada) mais um pacote grande de 2 MB (`exp-grande`), publicados com `reprepro` e assinados com GPG. O `hello-empresa` não é afetado (prefixo `exp-` isolado).
- **Servidor (Debian):** tempo de publicação (`includedeb`), tamanho do índice `Packages` e `Packages.gz`, disco ocupado pelo repositório.
- **Cliente (Lubuntu):** 3 execuções de `apt update` sem cache por rodada (média, mínimo e máximo), quantidade de pacotes vistos no índice, tamanho do índice recebido, tempo de instalação do pacote pequeno e do grande, com confirmação de que o pacote ficou instalado (`dpkg -s`).
- **Sincronização:** servidor e cliente coordenados por arquivos de sinal no Apache (`pronto-N` e `feito-N`), para que cada medição ocorra só depois da publicação da rodada.
- Scripts: `infra/experimento/carga.sh` (servidor) e `exp.sh` (cliente).

## Resultados

### Servidor

| Pacotes | Publicação (s) | Packages (bytes) | Packages.gz (bytes) | Disco do repositório (bytes) |
|---:|---:|---:|---:|---:|
| 10 | 0,06 | 4.793 | 1.471 | 2.481.674 |
| 50 | 0,14 | 20.713 | 5.384 | 2.528.609 |
| 100 | 0,22 | 40.613 | 10.339 | 2.568.206 |
| 200 | 2,77 | 80.413 | 20.138 | 2.736.521 |

### Cliente

| Pacotes | Vistos no cliente | `apt update` média (s) | mín (s) | máx (s) | Índice recebido (bytes) | Instalar pequeno (s) | Instalar 2 MB (s) | Instalados |
|---:|---:|---:|---:|---:|---:|---:|---:|:---:|
| 10 | 10 | 0,978 | 0,198 | 2,492 | 4.793 | 1,158 | 0,574 | sim / sim |
| 50 | 50 | 0,313 | 0,241 | 0,451 | 20.713 | 0,866 | 0,779 | sim / sim |
| 100 | 100 | 0,346 | 0,304 | 0,382 | 40.613 | 0,826 | 0,594 | sim / sim |
| 200 | 200 | 0,187 | 0,177 | 0,201 | 80.413 | 0,558 | 0,516 | sim / sim |

Em todas as rodadas o índice recebido pelo cliente tem exatamente o mesmo tamanho do índice publicado no servidor, e a quantidade de pacotes vistos é igual à da carga.

## Análise

**Índice: a hipótese se confirma.** O `Packages` cresce de forma linear, cerca de 400 bytes por pacote ((80.413 − 4.793) / 190 ≈ 398 B), e o `Packages.gz` cerca de 99 bytes por pacote. O disco do repositório cresceu 255 KB entre 10 e 200 pacotes.

**Tempo de `apt update`: a hipótese não se confirma nesta escala.** O tempo não aumentou com o número de pacotes; os mínimos ficaram entre 0,18 e 0,30 s em todas as rodadas. Com no máximo 80 KB de índice em uma rede virtual local, o custo é dominado por partes fixas (conexão HTTP, verificação da assinatura GPG do `InRelease`, processamento do apt), e não pelo volume transferido. O máximo de 2,49 s na rodada 10 é a primeira execução com cache frio (o primeiro `update` depois de um longo intervalo), e por isso a média dessa rodada fica acima das demais.

**Tempo de instalação: sem dependência clara do tamanho.** O pacote de 2 MB instalou em 0,52 a 0,78 s e o pequeno em 0,56 a 1,16 s. Nesta faixa de tamanho, o tempo é dominado pelo custo fixo do apt e do dpkg (leitura do estado, gatilhos, gravação da base), e não pela cópia dos dados. A quantidade de pacotes no repositório também não alterou o tempo de instalação, o que é coerente com a hipótese.

**Publicação:** cresceu de 0,06 s para 0,22 s entre 10 e 100 pacotes. Os 2,77 s da rodada 200 são uma única amostra e destoam da tendência (numa execução anterior a mesma rodada levou 0,59 s); a causa provável é disputa de disco ou de CPU na VM no momento da assinatura, e não o volume em si.

## Limites do experimento

- Uma amostra por rodada no servidor e três no cliente: variações isoladas (como os 2,77 s) não podem ser separadas do ruído.
- Servidor e cliente são VMs no mesmo computador físico, sem disputa de banda real; em rede física os tempos de transferência pesariam mais.
- A faixa testada é pequena (até 200 pacotes e 2 MB). Para observar o efeito do tamanho, seriam necessários milhares de pacotes e pacotes de dezenas ou centenas de MB.
- Cache do sistema de arquivos e do apt influenciam a primeira execução de cada rodada.
- O servidor tem 715 MB de RAM, compartilhados com Apache, Postfix, Dovecot, vsftpd, BIND, Kea e o console.

## Incidentes durante o experimento (diagnóstico)

1. **Relógio do cliente atrasado (falha da assinatura por data).**
   - Sintoma: o cliente via 0 pacotes; o `apt` respondia "Release file is not valid yet".
   - Causa: o Lubuntu, sem NTP (sem internet), estava um dia atrasado; o `InRelease` assinado parecia vir do futuro e era recusado.
   - Correção: relógio do cliente sincronizado com o do servidor, pelo cabeçalho `Date` do Apache. Diferença final: 1 s.
   - Lição: a validação do repositório depende de relógios coerentes; num ambiente real, servidor e clientes precisam de NTP interno.
2. **Instalação bloqueada pelas atualizações automáticas.**
   - Sintoma: a instalação falhava em cerca de 0,03 s.
   - Causa: ao acertar o relógio, o Lubuntu iniciou as atualizações automáticas (`unattended-upgrades`), que prenderam a trava do `dpkg`.
   - Correção: atualizações automáticas paradas durante o experimento e espera da trava no script (`DPkg::Lock::Timeout`).
3. **Formato numérico.** O cliente em português usa vírgula decimal; o script passou a usar `LC_NUMERIC=C` para gravar os tempos.

As medições feitas antes dessas correções foram descartadas.
