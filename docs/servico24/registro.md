# Registro do serviço exclusivo: categoria 24, repositório de pacotes

| Campo | Conteúdo |
|---|---|
| Responsável | Douglas Souza Andrade |
| Categoria | 24, Repositório de pacotes |
| Software | reprepro (gerência do repositório APT), GnuPG (assinatura), Apache (distribuição HTTP), apt (cliente) |
| Situação da validação | Pendente de validação pelo professor (registrar data e resposta aqui) |
| Segunda opção (reserva) | 14, Firewall de aplicações web (ModSecurity) |

## Problema e utilidade empresarial

Sem um repositório interno, software e atualizações próprias da empresa são copiados à mão para cada máquina Linux, sem controle de versão, sem rastreio de quem publicou o quê e sem garantia de que o arquivo instalado é o original. O repositório assinado resolve três necessidades:

- **Distribuição padronizada:** qualquer cliente Linux configurado instala e atualiza o software interno com `apt`, do mesmo jeito que instala pacotes do sistema.
- **Controle de versões:** a publicação de uma nova versão (por exemplo `hello-empresa` 1.0 para 1.1) chega aos clientes pela atualização normal.
- **Integridade e origem garantidas:** o índice é assinado com a chave da empresa; o cliente recusa pacotes adulterados ou índices sem assinatura válida.

No cenário do Campus, o mesmo mecanismo serviria para distribuir ferramentas padronizadas aos laboratórios e às imagens do laboratório virtual.

## Arquitetura

- Repositório em `/srv/repo-n2` (distribuição `empresa`, componente `main`), mantido pela conta técnica `repoadm`, que é a única com acesso à chave de assinatura (`/var/lib/repo-n2/gnupg`).
- Publicação HTTP pelo Apache em `http://site.empresa.test/repo/`, restrita à rede `192.168.100.0/24`; os diretórios `conf/` e `db/` respondem 403.
- Clientes confiam na chave pública em `/etc/apt/keyrings/empresa.gpg` (opção `signed-by`).
- Console: o backend executa operações por SSH com a conta `consoleops`, que só pode chamar o script restrito `/usr/local/sbin/console-repo` por `sudo`.

## Operações no console

| Operação | Perfis | Validações |
|---|---|---|
| Consultar estado (pacotes, versões, tamanho, data do índice, impressão digital, assinatura) | todos | — |
| Verificar integridade (assinatura, índice e hash de todos os arquivos) | todos | — |
| Publicar pacote `.deb` | administrador e operador | extensão, cabeçalho `.deb`, até 5 MB, nome e versão, arquitetura `all`/`amd64`, versão repetida recusada, SHA-256 conferido nas duas pontas |
| Remover pacote | administrador | nome validado, pacote existente, confirmação com consequência |
| Consultar logs de acesso ao repositório | todos | serviço de lista fixa, linhas limitadas |

Toda operação é registrada na auditoria com usuário, perfil, resultado e identificador de correlação.

## Testes

| ID | Ação | Resultado |
|---|---|---|
| T-EXT-01 | Publicar `hello-empresa` 1.1 pelo console e instalar no Lubuntu | `apt install` instalou a versão nova; `hello-empresa` imprimiu `hello-empresa 1.1` |
| T-EXT-02 | Adulterar o `.deb` publicado | O cliente recusou ("tamanho inesperado 811 != 800", hash diferente do índice assinado); o console acusou "integridade comprometida"; restauração do arquivo e reteste com sucesso |

## Experimento de desempenho

Hipótese, carga (10, 50, 100 e 200 pacotes), métricas, comparação e limites em `evidencias/servico24/experimento.md`. Scripts: `infra/experimento/carga.sh` (servidor) e `infra/experimento/mede-cliente.sh` (cliente).

## Limitações

- Uma única distribuição e componente; o reprepro mantém uma versão por pacote, então publicar uma versão nova substitui a anterior no índice.
- A chave de assinatura não tem frase-senha (assinatura automática); a proteção é a conta isolada `repoadm` com permissão 700.
- A validade do índice depende de relógios coerentes entre servidor e clientes; sem NTP interno, um cliente com relógio atrasado recusa o índice (observado no experimento).
