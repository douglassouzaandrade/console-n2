# ADR-002 — DNS e DHCP: BIND 9 e Kea, escrita por script validado

**Situação:** aceita (incrementos 1 e 2).

## Contexto
O enunciado pede DNS interno (`empresa.test`) e DHCP com concessões reais e reservas, operados pelo console com validação, versão e reversão. O cliente Lubuntu migra de IP estático para DHCP.

## Alternativas
- DNS: dnsmasq (DNS+DHCP juntos), **BIND 9** com zona em arquivo, BIND com atualização dinâmica (nsupdate/TSIG).
- DHCP: isc-dhcp-server (descontinuado), dnsmasq, **Kea DHCPv4** (sucessor do ISC, configuração JSON).
- Escrita: API de controle do Kea, nsupdate, ou **edição do arquivo por script restrito com validação**.

## Escolha
BIND 9 com zona direta e reversa em arquivo, e Kea DHCPv4 com `kea-dhcp4.conf`. Os dois são editados por `console-dns` e `console-dhcp`, que guardam a versão, validam (`named-checkzone`, `kea-dhcp4 -t`), aplicam e restauram sozinhos se a validação ou o recarregamento falhar.

## Justificativa
- São os servidores de referência do material de apoio, com validadores oficiais.
- O arquivo versionado mostra exatamente o que foi aplicado, e restaurar é copiar uma versão.
- Os PTR são sincronizados pelo mesmo script, e o serial é incrementado a cada mudança.
- O nsupdate exigiria zona dinâmica (arquivo `.jnl`) e chave TSIG a mais, e gravar reservas pela API de controle do Kea exigiria hooks adicionais (`host_cmds`) e um backend de reservas, sem ganho para um único servidor.

## Consequências
- O DHCP reinicia o Kea para aplicar reservas (uma interrupção de cerca de 1 s), e remover uma reserva não revoga a concessão ativa (documentado).
- Os testes de hoje acharam e corrigiram dois bugs do script DNS: linha sem quebra no fim e nome com 8 ou mais caracteres colado ao `IN`. Agora o script **confirma o registro na zona depois de aplicar**.
