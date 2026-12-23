# Segurança e desempenho: verificação de 2026-12-22

O que foi conferido no app, o que estava errado, o que foi corrigido e o que depende de quem administra o site.

## Corrigido na versão 0.231.0

| Achado | Risco | Correção |
|---|---|---|
| Os 42 métodos expostos aceitavam `GET` | O Frappe só confere o token CSRF em `POST`, `PUT`, `PATCH` e `DELETE`. Os nossos transmitem e fazem `commit` sozinhos: um link aberto por quem está logado emitiria ou cancelaria uma nota | Os 29 que gravam só aceitam `POST`; os 13 de leitura continuam livres |
| Os relatórios não conferiam a permissão sobre a empresa | Usuário restrito a uma filial lia os números de outra | `integracao/filtro_de_relatorio.py` |
| Papéis de contas podiam criar, alterar e excluir `Transmissao Fiscal` | Forjar uma autorização ou perder o XML que a lei manda guardar | Só leitura; quem grava é a integração |
| Nome do emitente do XML entrava como HTML na tela de importação | Um XML de fornecedor rodaria script na sessão de quem importa | Texto escapado |
| O certificado A1 podia ficar em arquivo público | Download sem login, por quem tivesse o endereço | A troca é recusada; quem já estava assim é avisado ao salvar a empresa |
| Os relatórios não tinham filtros na tela | Exigiam a empresa e não davam onde informá-la | Um `.js` por relatório |
| A EFD carregava cada documento inteiro, duas vezes | Seis notas custavam 251 consultas e 244 ms | Leitura em lote: 8 consultas e 20 ms, e o número não cresce com as notas até 500 |
| "Lacunas de Numeracao" relia a empresa inteira para cada série | Lento com muitas notas | Uma leitura só |
| O eSocial consultava a rubrica a cada linha de holerite | Uma consulta por verba | Lida do cache |

## Conferido, sem problema

- **CORS**: o app não libera origem nenhuma e os sites do bench não têm `allow_cors`. Sem essa chave, o navegador
  bloqueia a leitura por outro site. Não a ligue com `"*"`: o Frappe responde com credenciais.
- **Cookie de sessão**: `SameSite=Lax`, do Frappe. Barra o `POST` vindo de outro site, mas não o link, daí a restrição.
- **SQL**: três consultas escritas à mão, todas com parâmetros. Nenhum `eval`, `pickle` ou `shell=True`.
- **XML**: sem DTD, entidade externa nem rede (`fiscal/documento/xml_seguro.py`).
- **TLS**: nenhum `verify=False`; toda chamada externa tem tempo limite.
- **Segredos**: senha do certificado e CSC em campo `Password`; nada disso vai para o log.
- **Sem acesso anônimo**: nenhum método com `allow_guest`.
- **CI**: permissão só de leitura e sem `pull_request_target`.

## Método HTTP `QUERY`

O [RFC 10008](https://datatracker.ietf.org/doc/html/rfc10008.html) (junho/2026) define o `QUERY`: seguro como o `GET`, com
corpo como o `POST`. Serve para consulta com filtro grande ou com dado que não deve ir no endereço, onde fica em log.

- O Frappe o aceita desde a **16.63.0**, em todo método que aceita `GET`, e as telas dele já o usam. A linha 15 não o
  conhece.
- Os 13 métodos de leitura do app já respondem a `QUERY` no Frappe 16. Os 29 que gravam o recusam, porque ele também
  não leva token CSRF.
- As telas do app continuam com `POST`, o padrão do `frappe.call`: o piso declarado é o Frappe 15, e lá o `QUERY`
  falharia. O CNPJ e o CEP consultados já vão no corpo. Vale trocar quando o piso subir para 16.63.
- SEFAZ e eSocial são SOAP, que exige `POST`; ViaCEP e consulta de CNPJ só oferecem `GET`.

## Negação de serviço (DDoS)

Ataque volumétrico se barra **antes** do Frappe, na rede. O app só pode evitar que um pedido ocupe o servidor sozinho.

**No app**
- Nenhum método é anônimo: sem login, nada do app executa.
- A geração da EFD e da ECF aceita 10 pedidos por minuto por endereço; CNPJ e CEP já tinham limite.
- "Lacunas de Numeracao" percorria todos os números até o contador, que vai a 999.999.999: um valor digitado errado
  prendia o processo. Agora percorre só os conhecidos.
- Planilha importada que passe de 50 MB descompactada é recusada, porque um ZIP pequeno pode se expandir a gigabytes.
- A emissão em massa tem teto de documentos e vai para a fila; o bloqueio 656 da SEFAZ suspende as chamadas.

**No site e na rede**, com quem administra:
- Ponha o site atrás de um serviço com proteção contra DDoS (Cloudflare, AWS Shield ou o do provedor) e feche a porta do
  servidor para o resto, ou o atacante o contorna pelo IP.
- Ligue o limite global do Frappe, que conta segundos de processamento por janela e vem desligado. O valor depende do
  servidor: `bench --site <site> set-config -p rate_limit '{"window": 3600, "limit": 3600}'`.
- No `nginx`, use `limit_req` em `/api/method/login` e em `/api/`, com o IP real do visitante configurado. Sem ele, atrás
  de um proxy todos parecem o mesmo endereço, e o limite por IP bloqueia todo mundo junto.
- Mais de um processo web: com um só, um relatório longo para o site.

## Telas em celular

Conferidas a 360 px, com o CSS real do Frappe e dados simulados, só as telas próprias do app; as demais são do Frappe.

- A simulação de split payment alargava a página para 484 px; agora a tabela rola dentro da caixa.
- No Navegador de Estoque, "Topo" criava um passo vazio na trilha em vez de voltar, e os links tinham 19 px de altura;
  agora têm 40 px.

## Depende de quem administra

- **GitHub**: a varredura de segredos, o bloqueio de push com segredo e os alertas do Dependabot estão desligados no
  repositório, que é público. Ligue em *Settings > Code security*.
- **HTTPS e cabeçalhos** (`HSTS`, `Content-Security-Policy`) são do proxy à frente do Frappe, não do app.
- **`developer_mode`** está ligado no bench de teste. Em produção, precisa ficar desligado.
- **`docker-compose.yml`** usa senha `admin` e só escuta em `127.0.0.1`: é para teste, não para produção.

## Não verificado

- Os botões e os filtros novos num navegador, com um site real.
- Volume de produção: a medida é do bench, com poucas notas.
- Teste de invasão. Isto foi leitura de código com prova em testes.
