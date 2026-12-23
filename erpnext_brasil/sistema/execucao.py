# Copyright (c) 2026, ERPNext Brasil contributors
# License: MIT. See license.txt

"""Executor único de comandos externos das ferramentas de operação.

Contratos
---------
- O comando é uma **lista de argumentos**; texto solto é recusado, e nunca há shell.
- Todo comando tem prazo. Esgotado, o processo é encerrado e o resultado diz isso, sem exceção.
- A saída guardada tem teto. O excedente é lido e descartado: parar de ler travaria o processo com o cano cheio.
- Comando inexistente é resultado (`codigo` nulo e `motivo`), não exceção: o programa ausente é estado normal.

Limite conhecido: no prazo esgotado encerra-se o processo chamado, não os netos dele. Um neto que segure a saída
não prende quem chamou, porque a espera pela leitura também tem prazo.
"""

import subprocess
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

__all__ = ["LIMITE_DE_SAIDA", "ResultadoDoComando", "executar"]

LIMITE_DE_SAIDA = 1024 * 1024
_BLOCO = 65536
_ESPERA_PELA_LEITURA = 1.0


@dataclass(frozen=True)
class ResultadoDoComando:
	"""Como o comando terminou. `codigo` é `None` se ele nem chegou a terminar; `motivo` explica."""

	comando: tuple[str, ...]
	codigo: int | None
	saida: str = ""
	erro: str = ""
	truncada: bool = False
	estourou_o_prazo: bool = False
	duracao: float = 0.0
	motivo: str = ""

	@property
	def ok(self) -> bool:
		return self.codigo == 0 and not self.estourou_o_prazo


class _Leitura(threading.Thread):
	"""Lê um cano até o fim, guardando só os primeiros `limite` bytes."""

	def __init__(self, cano, limite: int):
		super().__init__(daemon=True)
		self._cano = cano
		self._limite = limite
		self._guardado = bytearray()
		self.truncada = False
		self.start()

	def run(self) -> None:
		with self._cano:
			while bloco := self._cano.read1(_BLOCO):
				cabe = self._limite - len(self._guardado)
				self._guardado += bloco[:cabe]
				self.truncada = self.truncada or len(bloco) > cabe

	def texto(self) -> str:
		return bytes(self._guardado).decode("utf-8", errors="replace")


def executar(
	comando: Sequence[str],
	*,
	prazo: float,
	limite_de_saida: int = LIMITE_DE_SAIDA,
	ambiente: Mapping[str, str] | None = None,
) -> ResultadoDoComando:
	"""Roda o comando e devolve o que aconteceu; só levanta por erro de quem chama."""
	if isinstance(comando, str | bytes) or not comando or not all(isinstance(p, str) for p in comando):
		raise ValueError("o comando deve ser uma lista de argumentos de texto, não uma linha de shell")

	if prazo <= 0 or limite_de_saida <= 0:
		raise ValueError("prazo e limite de saída devem ser maiores que zero")

	argumentos = tuple(comando)
	inicio = time.monotonic()

	try:
		processo = subprocess.Popen(
			argumentos,
			stdin=subprocess.DEVNULL,
			stdout=subprocess.PIPE,
			stderr=subprocess.PIPE,
			env=dict(ambiente) if ambiente is not None else None,
		)
	except (OSError, ValueError) as erro:
		return ResultadoDoComando(
			argumentos, None, motivo=f"não foi possível iniciar {argumentos[0]}: {type(erro).__name__}"
		)

	saida, erros = (_Leitura(cano, limite_de_saida) for cano in (processo.stdout, processo.stderr))
	estourou = False

	try:
		processo.wait(timeout=prazo)
	except subprocess.TimeoutExpired:
		estourou = True
	finally:
		# Também em Ctrl+C: ninguém fica rodando sem dono.
		if processo.poll() is None:
			processo.kill()
			processo.wait()

	for leitura in (saida, erros):
		leitura.join(_ESPERA_PELA_LEITURA)

	return ResultadoDoComando(
		argumentos,
		processo.returncode,
		saida=saida.texto(),
		erro=erros.texto(),
		truncada=saida.truncada or erros.truncada,
		estourou_o_prazo=estourou,
		duracao=time.monotonic() - inicio,
		motivo=f"{argumentos[0]} não terminou em {prazo:g} s e foi encerrado" if estourou else "",
	)
