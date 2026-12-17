# Medicoes do laboratorio virtual (16/12/2026, 18:40-18:44)

Ambiente: host Windows com 3797 MB de RAM e 8 nucleos logicos; Debian (console) ligado; perfil basico (1 vCPU / 768 MiB);
instancia LAB-operador1-41993e (clone vinculado da BASE-LINUX-v1, snapshot v1). Coleta: lab-medicoes.py (consumo do host pelo agente,
media de 3 amostras com 2 s de intervalo; "ligada" medido 20 s depois de ficar pronta, desktop ocioso).

| Ciclo | Ligar ate pronto (s) | Pronto segundo o console (s) | Desligar ACPI (s) | CPU host desligada / ligada (%) | RAM livre host desligada / ligada (MB) | RAM usada no convidado (MB) |
|---|---|---|---|---|---|---|
| 1 | 43,1 | 42,5 | 8,0 | 9,4 / 14,3 | 496 / 381 | 246 de 704 |
| 2 | 57,2 | 56,7 | 10,0 | 16,0 / 19,2 | 810 / 320 | 234 de 704 |
| 3 | 39,8 | 39,6 | 14,0 | 19,6 / 28,4 | 567 / 119 | 343 de 704 |
| Media | 46,7 | 46,3 | 10,7 | +5,6 pontos | -351 MB | 274 |

Criacao do zero (clonar + primeiro boot + verificacao): 45,7 s (85c7cd) e 58,7 s (41993e).

Leitura: o tempo ate pronto ficou entre 40 e 57 s, dominado pelo boot do convidado e pela espera do DHCP/SSH. O consumo de memoria
do host variou muito (115 a 490 MB) porque o Windows esta no limite (so 119 a 810 MB livres): o Windows compacta e pagina memoria
enquanto a VM liga, o que distorce a medida. Isso confirma o limite de capacidade configurado no console (1 instancia ativa, 1024 MiB
reservaveis): uma segunda instancia nao caberia neste host.
