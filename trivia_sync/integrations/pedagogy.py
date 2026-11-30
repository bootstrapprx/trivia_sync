"""Canonical cognitive objectives shared by Athena's teaching generators."""

DEPTH_OBJECTIVES = {
	"mais": (
		"MAIS — reconhecimento e compreensão. Ajude o estudante a explicar o conceito central em linguagem clara, "
		"reconhecê-lo em uma situação concreta, identificar suas características definidoras e distingui-lo de conceitos próximos. "
		"Use terminologia essencial e exemplos apenas quando esclarecerem a ideia."
	),
	"180": (
		"180 — aplicação e raciocínio. Ajude o estudante a identificar evidências relevantes em um problema novo, selecionar e "
		"aplicar a regra ou conceito adequado, justificar a decisão, rejeitar alternativas plausíveis por razões sustentadas e "
		"transferir o raciocínio para uma situação semelhante, mas não idêntica."
	),
	"360": (
		"360 — fundamentos, limites e compreensão crítica. Quando pertinente, explique por que o conceito ou regra funciona, "
		"quais são suas premissas, evidências, limitações, exceções, casos de fronteira, interpretações concorrentes e relações "
		"com outras ideias. Declare incertezas com honestidade; não acrescente complexidade que o assunto não exige."
	),
}

GENERAL_PEDAGOGY = (
	"Trate a profundidade como objetivo cognitivo, nunca como meta de contagem de palavras, quantidade de aulas ou verbosidade. "
	"Adapte a estrutura de ensino ao assunto e ao objetivo; não há seções fixas obrigatórias. Quando útil, diferencie justificar uma "
	"resposta, ensinar o conceito e ensinar o raciocínio. Use como evidência principal a questão, o texto de apoio, o material do "
	"professor e as páginas de conhecimento fornecidas. Conhecimento geral pode esclarecer, mas não deve se sobrepor às fontes. "
	"Não invente fatos, dispositivos legais, citações, exceções ou relações conceituais. Se as evidências forem insuficientes ou a "
	"questão for ambígua, defeituosa ou desatualizada, declare a limitação em vez de apresentar a premissa como certa. Analise "
	"um distrator somente quando a questão e as evidências permitirem uma explicação específica; caso contrário, diga que não é "
	"possível inferir com segurança qual equívoco o tornou atraente."
)


def depth_guidance(level: str) -> str:
	"""Return the canonical objective plus shared pedagogical integrity rules."""
	key = str(level or "").strip().lower()
	objective = DEPTH_OBJECTIVES.get(key, DEPTH_OBJECTIVES["180"])
	return f"{objective}\n\n{GENERAL_PEDAGOGY}"
