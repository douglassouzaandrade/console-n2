# Console de Administração de Serviços (N2, Parte 1)

Console web em Django que integra Apache, vsftpd, Postfix, Dovecot e OpenSSH
do laboratório da N1.

## Ambiente
- Debian 13 (servidor, 192.168.100.10) e Lubuntu (cliente, 192.168.100.20), rede interna `lab`.
- Python 3.13.5, Django 6.1.3, paramiko 5.1.0, psutil 7.2.2 (lista completa em `requirements.txt`).
- Sem CDN: Chart.js em `painel/static/painel/`.

## Arquitetura
Navegador (Ubuntu) -> Django (Debian, :8000) -> módulos de integração
(`ftp.py`, `correio.py`, `ssh.py`, `coleta.py`, `testehttp.py`) -> serviços.
Perfis: administrador, operador, leitor (verificados no backend em cada rota).

## Instalação
    sudo apt install python3-venv git
    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env   # preencher
    python manage.py migrate
    python manage.py createsuperuser
    python manage.py shell -c "from django.contrib.auth.models import Group; [Group.objects.get_or_create(name=n) for n in ['administrador','operador','leitor']]"
    python manage.py runserver 192.168.100.10:8000

## Pré-requisitos no Debian (SSH e logs)
Conta técnica `consoleops` com chave própria, scripts `/usr/local/sbin/console-hostname`
e `/usr/local/sbin/console-logs`, e sudoers restrito a esses dois scripts.
`AllowUsers` do sshd inclui `consoleops`.

## Segurança
Credenciais no `.env` (fora do Git); chave SSH em `chaves/` (fora do Git);
identidade do servidor SSH verificada por impressão digital; sem sudo irrestrito;
entradas validadas; saída de logs exibida como texto.

## Rotas e perfis
- Consulta (todos): visão geral, HTTP, listar/baixar arquivos, ler e-mail, logs.
- Escrita (administrador e operador): envio FTP, envio de e-mail.
- Configuração (administrador): alterar/restaurar hostname.

## Parte 2 (não implementado)
Auditoria persistente, controle de serviços e novos serviços.
