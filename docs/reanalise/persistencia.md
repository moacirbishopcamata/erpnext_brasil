# Reanálise — persistência das ferramentas

Lido em 2026-12-22: `persistencia/` inteiro, `soda/registro.py`, `soda/diario.py`. `bancos/` foi só varrido.

| Pergunta | Resposta |
|---|---|
| A escrita é atômica? | Sim: temporário na mesma pasta, `fsync` e `os.replace`; no SQLite, transação |
| JSON → SQLite perde dado? | Não: destino vazio ou subconjunto, transação e releitura de conferência. Se a origem mudar no meio, a divergência é denunciada |
| Dois processos se atropelam? | Não: toda leitura que decide gravação ocorre dentro da trava; há teste de concorrência |
| O teste relê por outro caminho? | Sim: `test_o_que_uma_instancia_grava_a_outra_le` abre outra instância |

### RA-14 — trava vencida era apagada pelo dono antigo — **Médio → corrigido**

Uma operação de mais de 30 s perdia a trava para outro processo e, ao sair, apagava a trava **do outro**, abrindo a porta a um terceiro. Agora só apaga a própria. **Resta** uma janela curta: dois processos que julguem a mesma trava obsoleta no mesmo instante. O SQLite não tem o problema.

### RA-15 — registro malformado derrubava o leitor — **Baixo → corrigido**

JSON aninhado demais (`RecursionError`) e coleção que não é objeto escapavam como erro genérico. Agora são `ArquivoIlegivel`, e o arquivo não é sobrescrito. Achado com mil entradas aleatórias de semente fixa.

### RA-19 — abrir o banco por fora soltava as travas do SQLite — **Alto → corrigido**

Defeito introduzido em 2026-12-22 (PR 40) e corrigido no mesmo dia. Para o banco nascer com `0600`, cada conexão abria e fechava o arquivo. No POSIX, fechar qualquer descritor solta as travas do processo inteiro naquele arquivo, o que pode corromper o banco. Agora o arquivo só é aberto na criação. Nenhuma corrupção foi observada.

Medido junto: no disco do WSL2 (81 ms por `fsync`), quatro fios gravando sem pausa passam dos 5 s de espera, e um deles recebe `database is locked`. É recusa explícita, não perda. O limite padrão ficou como estava.
