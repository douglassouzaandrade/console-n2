# 6. Implantação e operação

## 6.1 Versões

| Componente | Versão |
|---|---|
| Debian | 13 (trixie), kernel 6.12 |
| Python / Django | 3.13 / 6.1.3 (demais em `requirements.txt`) |
| nginx, Apache, vsftpd, Postfix, Dovecot, OpenSSH, BIND 9, Kea, reprepro, chrony | pacotes do Debian 13 |
| Base dos desktops | Lubuntu 26.04.1 LTS, snapshot `v1`, SHA-256 do disco `57529f90afbb1d1a…` |
| VirtualBox / Python no host | 7.2.16 / 3.13 |
| Versão implantada | commit e tag `entrega-final-n2` registrados no `README.md` |

## 6.2 Implantação a partir de um clone limpo (Debian, usuário `douglas`)

Pré-requisitos (N1 e Parte 2): serviços instalados e configurados (Apache, vsftpd, Postfix, Dovecot, BIND, Kea, reprepro, nginx com certificado), conta `consoleops` com a chave pública do console e o sudoers restrito.

```bash
sudo apt install python3-venv git nginx
git clone <URL do repositório> ~/console-n2 && cd ~/console-n2
git checkout entrega-final-n2
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env && chmod 600 .env       # preencher; DJANGO_SECRET_KEY é gerado pelo instalador
mkdir -m 700 chaves                          # chave do consoleops (ssh-keygen -t ed25519)
.venv/bin/python manage.py migrate
.venv/bin/python manage.py createsuperuser
.venv/bin/python manage.py shell -c "from django.contrib.auth.models import Group; [Group.objects.get_or_create(name=n) for n in ['administrador','operador','leitor']]"
```

Em seguida, o instalador faz o resto: scripts restritos, chave de provisionamento, segredo do Django, nginx (host-only, http→https, estáticos), NTP, relógio pela hora do host, `collectstatic`, migrações, testes, reinício e commit.

```bash
MSG="implantação inicial" bash infra/laboratorio/instala-debian.sh   # sem pacote, usa o código do clone
```

**Teste de saúde:** no fim, o instalador imprime `console: HTTP 302` (vai para o login), `estatico: HTTP 200`, `http na 8443: HTTP 301` e `DEBUG desligado`. Depois rode a regressão (`docs/05-testes.md`, 5.6) e confira `RESUMO: N de N`.

**No host Windows:** `infra/host/lab-fase1.ps1` (placa host-only), base conforme `docs/02`, 2.9, e `infra/host/lab-fase4-agente.ps1` (agente, segredo, inicialização automática, firewall).

## 6.3 Atualização, backup e retorno

- **Atualizar:** do Windows, `scp -P 2222 lab-console.tar.gz lab-fase3-debian.sh douglas@127.0.0.1:` e `ssh -t -p 2222 douglas@127.0.0.1 "MSG='descrição' bash lab-fase3-debian.sh"`. Cada atualização vira um commit no repositório do Debian. Cada script restrito trocado mostra o `diff` antes e guarda a cópia anterior em `/var/backups/`.
- **Backup** (antes de atualizar): `cp db.sqlite3 ~/backup/db-$(date +%F-%H%M).sqlite3`; `sudo tar czf ~/backup/conf-$(date +%F).tgz /etc/bind/zones /etc/kea /etc/nginx/conf.d /usr/local/sbin/console-* /var/lib/console-*`; snapshot das VMs no VirtualBox (com o Debian desligado).
- **Retornar a uma versão:** `git checkout <commit ou tag>` e reinstale os scripts (`sudo install -m 755 infra/sbin/console-* /usr/local/sbin/`); `sudo systemctl restart console-n2`.
- **Compatibilidade do banco ao reverter:** as migrações desta entrega só **acrescentam** (tabelas, grupos `caixa_*`, catálogo). Uma versão anterior continua funcionando com o banco novo, porque ignora o que não conhece. Para desfazer de fato, use `manage.py migrate painel 0006` antes do `checkout` ou restaure o backup do `db.sqlite3`.

## 6.4 Manual operacional

| Tarefa | Como |
|---|---|
| Ligar o ambiente | Ligar o Debian (o agente sobe com o Windows). Esperar 1 min pelo relógio. Ligar o Lubuntu só se for usar o console por ele |
| Desligar | Pelo VirtualBox: "Desligamento ACPI". **Evite "Salvar estado" no Debian** (o relógio para) |
| Iniciar/parar/reiniciar serviços | Aba Serviços (tarefa acompanhada); no terminal: `sudo systemctl <ação> <serviço>` |
| Consultar logs | Aba Logs técnicos ou o link "Ver logs" de cada aba; terminal: `journalctl -u <serviço>`, `journalctl -u console-n2` |
| Restaurar configuração | Abas Configurações, DNS e DHCP → "Versões anteriores" → Restaurar |
| Recuperar o SSH | Automático: religa em até 2 min após uma parada; alteração sem confirmação volta em 90 s. Manual: console do VirtualBox → `sudo systemctl start ssh` |
| Agente do host fora do ar | `Get-NetTCPConnection -LocalPort 8770 -State Listen`; religar: `Start-Process "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\agente-lab-n2.cmd" -WindowStyle Hidden`; log em `C:\Users\<usuário>\lab-agente\agente.log` |
| Laboratório | Aba Laboratórios: Solicitar, Iniciar, Desligar, Excluir, "Gerar acesso". Conectar pelo Windows App no IP mostrado |
| Usuários, perfis, caixas e cotas | `https://192.168.100.10:8443/admin/` (administrador): grupos `administrador`/`operador`/`leitor`, `caixa_aluno`/`caixa_suporte`, `Cota` |
| Repetir os testes | `docs/05-testes.md`, 5.6 |

## 6.5 Diagnóstico de falhas

| Sintoma | Causa provável | Ação |
|---|---|---|
| "Perda de comunicação" no painel | Django reiniciando ou SSH indisponível | `systemctl status console-n2`; `ss -tlnp \| grep :22` |
| Laboratório "Aguardando o agente do host" | agente parado ou relógio fora de ±60 s | ver agente (acima); `journalctl -u lab-relogio-host -n 3` |
| Instância em `falha` após 6 min | desktop não ficou pronto (DHCP, SSH ou xrdp) | ver o detalhe na tabela; a limpeza é automática; ver `agente.log` |
| "Validação falhou" ao aplicar configuração | valor recusado pelo validador do serviço | nada a fazer: a versão anterior foi preservada |
| "Nova conexão SSH não confirmada" | `MaxAuthTries` ou sshd recusou o console | aguardar 90 s (rollback automático) |
| Repositório "integridade comprometida" | arquivo alterado fora do console | "Verificar integridade" mostra qual; republicar o pacote |
| `http://…:8443` mostra erro 400 | nginx antes desta versão | já redireciona para https (`error_page 497`) |

## 6.6 Evidência de reprodução

- **Validado em cópia isolada:** os 14 testes unitários rodam do zero numa cópia limpa do repositório (ambiente de desenvolvimento separado do Debian) a cada pacote, antes da implantação.
- **Validado no ambiente real:** a cada implantação, o instalador roda migrações e testes no Debian, e a regressão contra os serviços reais grava `evidencias/regressao/*.json`.
- **Permanece manual:** instalação inicial dos serviços da N1, criação da base (`base-setup.sh` dentro da VM, com o snapshot tirado no host) e instalação do agente no Windows.
