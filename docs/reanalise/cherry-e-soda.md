# Reanálise — Cherry e Soda

Lido em 2026-12-22: `scripts/cherry/{config,instancias,perfis}.py`, trechos de `app.py`, `soda/{registro,diario,plano,leitura}.py`, `sistema/`. Os demais módulos do Soda foram só varridos. O Soda ainda não tem interface nem comando: nada nele cria ou apaga site.

### RA-16 — falha silenciosa e senha em mensagem no Cherry — **Médio → corrigido na `0.5.0`**

Arquivo fora de UTF-8 e exceção não prevista só apareciam no terminal, que quem abre pela janela não vê. Mensagens de driver podiam trazer a senha. Agora há aviso, registro com teto e máscara.

### RA-17 — escrita atômica duplicada — **Baixo → corrigido**

O Cherry tinha cópia própria, sem a nova tentativa que o Windows exige quando outro programa lê o arquivo. Usa a comum.

### RA-18 — `common_site_config.json` sem trava com o `bench` — **Baixo, aceito**

O Cherry lê, mescla e grava; um `bench set-config` no mesmo instante pode ser perdido. O `bench` não oferece trava a respeitar.

Conferido sem achado: identidade da instância (`soda_*` recusadas e verificadas depois de gravar), portas da faixa do Soda, senha fora do argumento da sonda e limpeza da área de transferência.
