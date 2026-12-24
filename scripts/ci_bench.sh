#!/usr/bin/env bash
# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt
#
# Monta um bench do zero e roda `tests_bench/` nele. É o que `.github/workflows/bench.yml` chama.
#
#   bash scripts/ci_bench.sh montar <postgres|mariadb>
#   bash scripts/ci_bench.sh testar
#
# ⚠️ Só para máquina descartável: cria `~/frappe-bench` e usa senhas fixas, que só existem no contêiner do CI.
# Na sua máquina, o caminho é `docs/como-rodar.md`.
#
# As versões são fixas e iguais às do bench de desenvolvimento. Com `version-16` flutuante, um commit do Frappe reprovaria
# o nosso, e os patches de `contrib/` deixariam de se aplicar sem aviso.

set -euo pipefail

FRAPPE="${FRAPPE:-v16.68.0}"
ERPNEXT="${ERPNEXT:-v16.64.0}"
HRMS="${HRMS:-v16.61.0}"
APP="${GITHUB_WORKSPACE:-$(cd "$(dirname "$0")/.." && pwd)}"
PASTA="$HOME/frappe-bench"
SITE=teste.localhost
SENHA_DO_BANCO=ci

# Fora do CI, `montar` sobrescreveria o `~/.my.cnf` e mexeria no `~/frappe-bench` de quem o rodasse por engano.
if [ "${CI:-}" != true ]; then
	echo "ci_bench.sh só roda no CI (variável CI=true). Na sua máquina: docs/como-rodar.md" >&2
	exit 2
fi

aplicar_patches() {
	# O PostgreSQL não tem suporte oficial na v16 do ERPNext: sem estas correções, falharia por defeito que não é do app.
	# O 0003 do Frappe só troca versões de bibliotecas, e fica de fora.
	# Os testes que os patches trazem também ficam: são do upstream, mudam mais, e não rodam aqui.
	local app=$1 patch
	for patch in "$APP/contrib/$app"/*.patch; do
		case "$patch" in */frappe/0003-*) continue ;; esac
		git -C "$PASTA/apps/$app" apply --whitespace=nowarn --exclude='*/test_*.py' "$patch"
		echo "aplicado: $app/$(basename "$patch")"
	done
}

montar() {
	local banco=$1
	bench init --skip-assets --frappe-branch "$FRAPPE" --python "$(command -v python)" "$PASTA"
	cd "$PASTA"
	# Só os do Frappe: a impressão do cupom lê o estilo deles. Os dos outros apps nenhum teste usa.
	bench build --app frappe
	bench get-app --skip-assets --branch "$ERPNEXT" erpnext
	bench get-app --skip-assets --branch "$HRMS" hrms

	if [ "$banco" = postgres ]; then
		aplicar_patches frappe
		aplicar_patches erpnext
		aplicar_patches hrms
	fi

	bench get-app --skip-assets erpnext_brasil "$APP"
	bench setup requirements --dev

	# O cliente do MariaDB passou a exigir TLS, e o contêiner do CI não o oferece.
	[ "$banco" = postgres ] || printf '[client-mariadb]\nskip-ssl\n' > "$HOME/.my.cnf"

	redis-server config/redis_cache.conf --daemonize yes
	redis-server config/redis_queue.conf --daemonize yes

	local acesso=(--db-type postgres --db-root-username postgres)
	[ "$banco" = postgres ] || acesso=(--db-type mariadb --db-root-username root --mariadb-user-host-login-scope=%)

	bench new-site "$SITE" "${acesso[@]}" --db-host 127.0.0.1 --db-root-password "$SENHA_DO_BANCO" \
		--admin-password "$SENHA_DO_BANCO" --install-app erpnext --install-app hrms --install-app erpnext_brasil
	bench --site "$SITE" set-config allow_tests true

	# A instalação e a atualização percorrem caminhos diferentes: o erro 1118 do MariaDB só apareceu no `migrate`.
	bench --site "$SITE" migrate

	bench --site "$SITE" execute erpnext_brasil.tests_bench._cadastros.preparar_site_novo
}

testar() {
	cd "$PASTA"
	local arquivo modulo registro falhas=() resumo="${GITHUB_STEP_SUMMARY:-/dev/null}"
	registro=$(mktemp)
	printf '| Módulo | Resultado |\n|---|---|\n' >> "$resumo"

	# Um processo por módulo, como no bench local: o cache e as substituições de um não vazam para o outro.
	for arquivo in "$APP"/erpnext_brasil/tests_bench/test_*.py; do
		modulo=$(basename "$arquivo" .py)
		local situacao=ok
		timeout 900 bench --site "$SITE" run-tests --app erpnext_brasil \
			--module "erpnext_brasil.tests_bench.$modulo" > "$registro" 2>&1 < /dev/null || situacao=FALHOU

		# Módulo que não executa teste nenhum sai com sucesso, e passaria por aprovado.
		grep -qE '^Ran [1-9][0-9]* test' "$registro" || situacao=FALHOU

		local contagem
		contagem=$(grep -E '^(Ran [0-9]+ test|OK|FAILED)' "$registro" | tr '\n' ' ' || true)
		echo "$situacao  $modulo  $contagem"
		echo "| $modulo | $situacao $contagem |" >> "$resumo"

		if [ "$situacao" != ok ]; then
			falhas+=("$modulo")
			echo "::group::$modulo"
			tail -n 150 "$registro"
			echo "::endgroup::"
		fi
	done

	if [ "${#falhas[@]}" -gt 0 ]; then
		echo "::error::${#falhas[@]} módulos falharam: ${falhas[*]}"
		return 1
	fi
}

case "${1:-}" in
montar) montar "${2:?uso: ci_bench.sh montar <postgres|mariadb>}" ;;
testar) testar ;;
*)
	echo "uso: ci_bench.sh montar <postgres|mariadb> | testar"
	exit 2
	;;
esac
