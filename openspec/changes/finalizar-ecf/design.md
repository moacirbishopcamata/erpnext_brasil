## Context

Ver `proposal.md` (Why) e `docs/ecf-fontes.md` (o que o manual diz). Estado e restrições:

- Camada pura em `contabil/` (sem `frappe`) e integração fina em `integracao/` (≤ 320 linhas por módulo, imposto por `tests/test_arquitetura.py`). A pureza de `contabil/` não é imposta por teste (achado da reanálise de 2026-10-26); a change acrescenta o teste.
- **O arquivo que o app gera é de importação para o PVA.** O PVA recupera a ECD (Bloco C), recupera a ECF anterior e calcula o Bloco E, o balanço, a DRE e a apuração. Na entrada, só `0000`, `0001`, `0010`, `0020`, `0030`, `0990`, `C001`, `E001` e o Bloco 9 são obrigatórios; os Blocos J a Y são facultativos (manual, seção 4.2).
- Código existente: `contabil/ecf_bloco_0.py` (`0000`, `0001`, `0030`, `0990`, com os defeitos listados em `docs/ecf-fontes.md`), `contabil/ecf_bloco_j.py`/`ecf_bloco_k.py` (reaproveitam a ECD), `ecf_bloco_l/m/n/p.py` (só abertura e encerramento), `integracao/ecf_dados_empresa.py` (sem teste de bench, RT-08).
- `contabil/sped_texto.py` formata um registro (`montar_linha`) e `contabil/efd_arquivo.py` monta o arquivo da EFD (ordem dos blocos, Bloco 9 derivado). A EFD une as linhas com `\n`; o manual da ECF exige **CR LF** e ISO‑8859‑1 (seção 2.2).
- O `Arquivo SPED` já tem o tipo `ECF` nas opções. `tests/test_whitelist_com_permissao.py` falha se um método `@frappe.whitelist()` de `integracao/` ficar sem checagem (lição de RT-02).
- A ECD é gerada pelo próprio app (`ecd_i050`, `ecd_i150`, `ecd_i200`); o PVA só recupera ECD **transmitida** e ativa na base do SPED.

## Goals / Non-Goals

**Goals:**
- Um arquivo de importação que o PVA aceite, com o Bloco 0 correto e completo para quem o app consegue descrever com segurança.
- Toda pergunta regulatória explícita e recusada quando sem resposta; nenhum padrão inventado.
- Cada regra do manual citada na docstring, com a seção, e os defeitos do código existente corrigidos com teste que falha no código antigo.

**Non-Goals:**
- Calcular balanço, DRE, IRPJ, CSLL ou o controle de saldos da Parte B (do PVA).
- Os registros facultativos de entrada dos Blocos J a Y (decisão: changes próprias, depois da validação do arquivo mínimo).
- `0035` (SCP) e o Bloco S (TEF/SAF): a geração recusa a empresa que os exige em vez de gerá-los incompletos.
- Assinar ou transmitir: é do PVA.
- Qualquer coisa da contabilidade pública do SUS.

## Decisions

1. **Gerar o arquivo de importação, não o de transmissão.** É o que a fonte define como contrato de entrada. Calcular `L100`/`P100` etc. no app contradiria a seção 1.12 ("os valores não serão calculados pelo programa da ECF") e criaria uma segunda implementação da apuração que divergiria da do PVA. *Alternativa*: reimplementar a apuração (o plano original). Rejeitada com a evidência da seção 1.12 e da tabela 4.2.

2. **Blocos C e E vazios, J a Y omitidos.** `C001`/`C990` e `E001`/`E990` com `IND_DAD` = `1`; os demais blocos não entram (facultativos). A ordem dos blocos e o Bloco 9 seguem o desenho de `efd_arquivo`, com **projeção mínima própria** (contextos delimitados: EFD e ECF mudam em calendários diferentes e não devem importar um do outro). O que a ECF e a EFD compartilham de verdade é a formatação de campo, que já vive em `sped_texto.py`.

3. **Serialização do arquivo ECF com CR LF e ISO‑8859‑1.** Uma função própria `serializar_arquivo_ecf` junta com `\r\n` e termina a última linha também com CR LF (o manual: "todos os registros devem conter, ao final de cada linha... CR e LF"); a conversão para bytes Latin‑1 fica na camada que grava, e **recusa** caractere fora de Latin‑1 em vez de trocar. `montar_linha` é reaproveitada. *Alternativa*: mudar `serializar_arquivo_efd` para CR LF. Rejeitada: tocar o EFD fora do escopo.

4. **Registros do Bloco 0 como dataclasses frozen com validação do manual.** Um `Parametros0010`, um `Parametros0020` e o `IdentificacaoEcf` corrigido, cada um com `validar()` que implementa as regras `REGRA_*` do manual que são decidíveis sem o PVA (coerência de `FORMA_TRIB` × `FORMA_TRIB_PER` × `FORMA_APUR`, imune sem `COD_QUALIF_PJ`, etc.), nomeando os campos em conflito. As regras que dependem de registros que o app não gera (por exemplo, `QTD_SCP` × número de `0035`) são recusadas na porta (SCP não suportada) em vez de implementadas pela metade.

5. **Respostas regulatórias como configuração por empresa e ano‑calendário.** Um DocType próprio guarda `0010`/`0020` (e `POSSUI_CEBAS`/`CEBAS`); nenhum campo tem padrão. A tela distingue valor **confirmado** de **sugestão** (pré‑preenchido do cadastro, a confirmar), declara em cada campo o que o manual aceita, e um valor salvo nunca é sobrescrito por sugestão (histórico > cadastro atual). *Alternativa*: Custom Field por indicador em `Company` (≈ 40 campos). Rejeitada: não carrega o ano‑calendário nem o histórico.

6. **Aplicabilidade como porta pura.** Função de natureza jurídica, Simples, atividade no ano e forma de tributação, com a regra da seção 1.1; recusa antes de ler qualquer dado, nomeando o motivo. Imune e isenta **passam**. Inatividade é anual: o app só pergunta, nunca infere. A empresa que exige `0035`/Bloco S é recusada com o que falta implementar.

7. **O app não verifica o que depende do PVA.** Que a ECD esteja transmitida, que a ECF anterior exista (Lucro Real) e que o arquivo passe nas validações de nível 1 a 3 são etapas do PVA. O resultado da geração as lista; nunca se escreve "validado".

8. **Validação em duas camadas.** No CI: dicionário dos registros gerados (nome, ordem, tipo, tamanho, valores válidos), conferido contra o texto emitido, com as contagens do Bloco 9 recalculadas do texto. Fora do CI: o PVA, que **não está disponível nesta máquina**; a execução é registrada em `docs/` com a versão do programa, ou declarada "não executada".

9. **Saúde por configuração.** `TIP_ENT` = `16` (saúde) exige `POSSUI_CEBAS`/`CEBAS`; a Fase de lançamentos de entrada (receita por atividade do Presumido, com a distinção entre serviços hospitalares e os demais) fica para a change seguinte, onde a norma de presunção será lida na fonte.

## Risks / Trade-offs

- [O PVA não está disponível para validar o arquivo] → validação estrutural forte no CI contra o dicionário lido do manual, exemplos literais do manual como casos de teste (`|0000|…|`, `|0010|…|`, `|0020|…|`), e etapa humana registrada; o resultado diz que não foi validado.
- [O manual muda por ano; há notícia secundária de atualização posterior à baixada] → cada arquivo fixa `COD_VER`; tarefa de conferência no portal antes de uso real; recusa de ano sem leiaute conhecido.
- [Divergência interna do manual: `IND_SIT_INI_PER` lista valores `0`–`4` na coluna e `0`–`7` na descrição] → aceitar o conjunto da descrição e registrar a divergência; o PVA decide.
- [Respostas regulatórias erradas são declaração fiscal incorreta] → nenhuma resposta tem padrão, a tela mostra o que cada campo comunica, e o resultado lembra que a responsabilidade é do contribuinte.
- [Escopo menor que o do plano original pode parecer "incompleto"] → declarado na proposta com a evidência; as entradas facultativas de valor ficam em changes próprias, e `docs/gaps.md` registra.

## Migration Plan

Nada a migrar: não há ECF gerada hoje. O DocType novo entra por `bench migrate`; `setup/` declara qualquer Custom Field. Rollback: remover o hook e o botão. A correção dos padrões de `ecf_bloco_0.py` é compatível: nenhum chamador de produção existe além de `integracao/ecf_dados_empresa.py`.

## Open Questions

- Qual ano‑calendário é o primeiro alvo? Não muda requisito nem tarefas; o leiaute 12 cobre o ano‑calendário 2025 e situações especiais de 2026, e a recusa de ano sem leiaute conhecido trata o resto.
