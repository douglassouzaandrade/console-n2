# ADR-004 — Serviço exclusivo: repositório APT assinado (categoria 24)

**Situação:** aceita pelo grupo; validação da categoria pelo professor pendente.

## Contexto
Cada estudante integra um serviço exclusivo ao console. O serviço escolhido precisa ter utilidade empresarial e caber no Debian de 768 MB.

## Alternativas
Categoria 24 (repositório de pacotes) e, como reserva, 14 (WAF ModSecurity). Para o repositório: diretório simples + `dpkg-scanpackages`, **reprepro + GnuPG**, aptly.

## Escolha
reprepro com assinatura GnuPG, publicado pelo Apache em `/repo/` e gerido pelo console (`console-repo`), com publicação, remoção, estado e verificação de integridade.

## Justificativa
- Resolve um problema real: distribuir software interno com versão e garantia de origem. O cliente recusa índice sem assinatura ou pacote adulterado (T-EXT-02).
- O reprepro é leve e empacotado no Debian. O aptly traz mais recursos do que o necessário.
- A chave de assinatura fica isolada na conta `repoadm`.

## Consequências
- Uma versão por pacote no índice; a chave fica sem frase-senha (assinatura automática), protegida pela conta isolada.
- A validade do índice depende de relógios coerentes (NTP do Debian).
Detalhes, testes e experimento: `docs/servico24/registro.md` e `evidencias/servico24/`.
