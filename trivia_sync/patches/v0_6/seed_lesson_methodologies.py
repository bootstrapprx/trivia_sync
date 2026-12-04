import frappe

LESSON_TEMPLATES = (
	(
		"Athena · mais · Contraste concreto",
		"mais",
		"Use um exemplo concreto do cotidiano e um contraexemplo próximo; explicite o indício decisivo que os distingue e feche com uma verificação de reconhecimento.",
	),
	(
		"Athena · mais · Sala de aula invertida",
		"mais",
		"Apresente primeiro uma situação concreta para o aluno observar o fenômeno antes da definição formal; depois nomeie o conceito e contraste com um erro comum.",
	),
	(
		"Athena · 180 · Prática guiada",
		"180",
		"Mostre um caso resolvido passo a passo destacando os indícios relevantes e a regra aplicada; proponha em seguida um caso novo com apoio parcial e peça justificativa.",
	),
	(
		"Athena · 180 · Resolução de problemas",
		"180",
		"Parta de um problema com dados e condições reais de decisão; conduza o aluno a selecionar o critério adequado, calcular ou decidir e transferir a estratégia para outro par de condições.",
	),
	(
		"Athena · 360 · Investigação de fundamentos",
		"360",
		"Investigue por que a regra funciona, derive a condição geral quando aplicável e explicite os pressupostos que sustentam a conclusão.",
	),
	(
		"Athena · 360 · Análise de limites e contraexemplos",
		"360",
		"Confronte interpretações concorrentes, exceções e casos de fronteira; mostre onde a evidência deixa de sustentar a conclusão e exija justificativa crítica.",
	),
)


def execute():
	for title, depth, instructions in LESSON_TEMPLATES:
		if frappe.db.exists("Trivia Methodology", title):
			continue
		frappe.get_doc({
			"doctype": "Trivia Methodology",
			"title": title,
			"activity_type": "Lesson",
			"course_depth": depth,
			"instructions": instructions,
			"active": 1,
			"is_default": 0,
		}).insert(ignore_permissions=True)
