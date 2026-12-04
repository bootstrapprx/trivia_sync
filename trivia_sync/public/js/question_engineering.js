(() => {
	const statusLabels = {
		Planning: __("Planejando a matriz"),
		Matrix: __("Matriz pronta para conferência"),
		Generating: __("Gerando e verificando os itens"),
		Review: __("Revisão docente"),
		Failed: __("Execução interrompida"),
		Blocked: __("Execução bloqueada"),
		Materialized: __("Avaliação vinculada ao curso"),
		Superseded: __("Avaliação substituída · histórico"),
	};
	const formats = { choice: __("Escolha única"), production: __("Resposta escrita") };
	const purposes = {
		diagnostic: __("Diagnóstico"), practice: __("Prática e verificação de aula"), retrieval: __("Revisão espaçada"),
		summative: __("Avaliação final"), simulation: __("Simulação de concurso"),
	};
	const jurisdictions = {
		auto: __("Detectar pelo tema"), federal: __("Federal"), amazonas: __("Amazonas"),
		manaus: __("Manaus"), outra: __("Outra, com fontes manuais"),
	};
	const verification = { passed: __("Verificado"), unverified: __("Inconclusivo"), blocked: __("Bloqueado") };
	const decisions = { "": __("A decidir"), Approved: __("Aprovar"), Returned: __("Devolver"), Rejected: __("Reprovar") };
	const cards = {
		1: __("Literalidade"), 2: __("Conceito"), 3: __("Caso"), 4: __("Interpretação"),
		5: __("Julgamento"), 6: __("Atualização"), 7: __("Cálculo/Lógica"), 8: __("Produção"), 10: __("Armadilha"),
	};
	let nextFieldId = 0;

	async function rpc(action, args, freeze = false) {
		const { message } = await frappe.call({
			method: "trivia_sync.integrations.question_engineering." + action, args, freeze,
		});
		return message;
	}

	function button(panel, label, click, style = "default") {
		return $("<button>", { type: "button", class: "btn btn-sm btn-" + style + " mr-2 mb-2" })
			.text(label).on("click", click).appendTo(panel);
	}

	function field(panel, label, $input) {
		const id = "athena-assessment-field-" + nextFieldId++;
		$("<div>", { class: "mb-2" }).append(
			$("<label>", { for: id }).text(label),
			$input.attr("id", id),
		).appendTo(panel);
		return $input;
	}

	function select(panel, label, options, value) {
		const $input = $("<select>", { class: "form-control input-with-feedback" });
		for (const [key, text] of Object.entries(options)) {
			$("<option>").val(key).text(text).appendTo($input);
		}
		return field(panel, label, $input.val(value));
	}

	function check(panel, label, checked, value) {
		const $input = $("<input>", { type: "checkbox", class: "mr-2" }).prop("checked", checked).val(value);
		$("<label>", { class: "d-block" }).append($input, document.createTextNode(label)).appendTo(panel);
		return $input;
	}

	function detail(panel, label, value) {
		if (!value) return;
		$("<p>", { class: "mb-2" }).css("white-space", "pre-wrap")
			.append($("<strong>").text(label + " "), document.createTextNode(value)).appendTo(panel);
	}

	function list(panel, heading, values) {
		if (!values.length) return;
		$("<h5>").text(heading).appendTo(panel);
		const $list = $("<ul>").appendTo(panel);
		for (const value of values) $("<li>").text(value).appendTo($list);
	}

	function validated(panel) {
		const invalid = panel.find(":invalid").get(0);
		if (!invalid) return true;
		$(invalid).closest("details").prop("open", true);
		invalid.reportValidity();
		return false;
	}

	function matrixEditor(panel, assessment) {
		const rows = new Map();
		const $rows = $("<div>").appendTo(panel);
		const lessonOptions = Object.fromEntries(assessment.lessons.map(({ name, title }) => [name, title || name]));
		let nextId = Math.max(0, ...assessment.matrix.map(({ id }) => Number(id.slice(1)))) + 1;

		function add(row) {
			const $row = $("<fieldset>", { class: "border rounded p-3 mb-2" }).appendTo($rows);
			$("<legend>", { class: "h6 w-auto" }).text(__("Objetivo {0}", [row.id])).appendTo($row);
			const lesson = select($row, __("Aula"), lessonOptions, row.lesson);
			const text = {};
			for (const [name, label] of Object.entries({
				objective: __("Objetivo observável"),
				evidence: __("Evidência esperada"),
				criterion: __("Critério de sucesso"),
			})) {
				text[name] = field($row, label, $("<textarea>", {
					class: "form-control input-with-feedback", rows: 2, required: true, maxlength: 500,
				}).val(row[name] || ""));
			}
			const format = select($row, __("Formato"), formats, row.format);
			const quantity = field($row, __("Quantidade"), $("<input>", {
				type: "number", class: "form-control input-with-feedback", max: assessment.quantity, min: 1, required: true,
			}).val(row.quantity));
			const essential = check($row, __("Objetivo essencial"), Boolean(row.essential));
			const $cards = $("<details>", { class: "mb-2" }).appendTo($row);
			const summary = $("<summary>").appendTo($cards);
			const checks = Object.entries(cards).map(([id, label]) => check($cards, label, row.cards.includes(id), id));
			const chosen = () => checks.filter(($input) => $input.prop("checked")).map(($input) => $input.val());
			const describeCards = () => summary.text(__("Cartas") + " · " + (chosen().map((id) => cards[id]).join(", ") || __("Selecione")));
			const constrainProduction = () => {
				const production = checks.find(($input) => $input.val() === "8");
				production.prop({ checked: format.val() === "production", disabled: true });
				describeCards();
			};
			$cards.on("change", describeCards);
			format.on("change", constrainProduction);
			constrainProduction();

			rows.set(row.id, () => ({
				id: row.id,
				lesson: lesson.val(),
				...Object.fromEntries(Object.entries(text).map(([name, $input]) => [name, $input.val().trim()])),
				essential: essential.prop("checked"),
				format: format.val(),
				quantity: Number(quantity.val()),
				cards: chosen(),
			}));
			button($row, __("Remover objetivo"), () => {
				rows.delete(row.id);
				$row.remove();
				updateAdd();
			});
		}

		for (const row of assessment.matrix) add(row);
		const $add = button(panel, __("Adicionar objetivo"), () => {
			if (nextId > 99) nextId = Array.from({ length: 99 }, (_, index) => index + 1).find((id) => !rows.has("O" + id));
			add({ id: "O" + nextId++, lesson: assessment.lessons[0].name, format: "choice", quantity: 1, cards: ["2"] });
			updateAdd();
		});
		const updateAdd = () => $add.prop("disabled", rows.size >= assessment.quantity);
		updateAdd();

		return () => {
			if (!validated(panel)) return null;
			const matrix = [...rows.values()].map((read) => read());
			if (!matrix.some(({ essential }) => essential)) {
				frappe.msgprint(__("Marque pelo menos um objetivo como essencial."));
				return null;
			}
			if (matrix.some((row) => !row.cards.length || !row.objective || !row.evidence || !row.criterion)) {
				frappe.msgprint(__("Preencha objetivo, evidência, critério e cartas em cada linha."));
				return null;
			}
			if (matrix.reduce((sum, row) => sum + row.quantity, 0) > assessment.quantity) {
				frappe.msgprint(__("A matriz excede a quantidade solicitada."));
				return null;
			}
			return matrix;
		};
	}

	function reviewEvidence(panel, evidence) {
		if (!evidence.length) return;
		const $evidence = $("<details>", { class: "mb-3" }).appendTo(panel);
		$("<summary>").text(__("Evidência das aulas e fontes")).appendTo($evidence);
		for (const { objective_id, sources, gaps, claims } of evidence) {
			$("<h5>", { class: "mt-3" }).text(__("Objetivo {0}", [objective_id])).appendTo($evidence);
			for (const source of sources) {
				const label = [source.id, source.title, source.locator, source.reference_date, source.edition, source.jurisdiction]
					.filter(Boolean).join(" · ");
				const $line = $("<p>", { class: "mb-1" }).appendTo($evidence);
				let url;
				try { url = new URL(source.url); } catch { /* Evidence may be an excerpt without a public URL. */ }
				if (url?.protocol === "https:" && !url.username && !url.password) {
					$("<a>", { href: url.href, target: "_blank", rel: "noopener noreferrer" }).text(label || source.id).appendTo($line);
				} else {
					$line.text(label || source.id);
				}
				detail($evidence, __("Trecho"), source.text);
				detail($evidence, __("Origem da verificação"), source.verification);
			}
			for (const claim of claims || []) {
				detail($evidence, claim.source_id + " · " + claim.claim, claim.quote);
			}
			list($evidence, __("Lacunas de evidência"), gaps);
		}
	}

	function reviewItems(panel, assessment) {
		const inputs = [];
		for (const item of assessment.items) {
			const $item = $("<details>", { class: "border rounded p-3 mb-2" }).appendTo(panel);
			const summary = $("<summary>").appendTo($item);
			const objective = assessment.matrix.find(({ id }) => id === item.objective_id);
			detail($item, __("Objetivo {0}", [item.objective_id]), objective?.objective);
			detail($item, __("Enunciado"), item.stem);
			for (const [index, option] of (item.options || []).entries()) {
				const letter = String.fromCharCode(65 + index);
				detail($item, letter + ".", option);
				detail($item, __("Justificativa de {0}", [letter]), item.explanations?.[index]);
			}
			if (item.format === "choice" && Number.isInteger(item.key)) {
				detail($item, __("Gabarito"), String.fromCharCode(65 + item.key));
			}
			detail($item, __("Solução"), item.solution);
			detail($item, __("Rubrica docente"), item.rubric);
			detail($item, __("Parecer da Athena"), item.criticism);
			const evidence = assessment.evidence.find(({ objective_id }) => objective_id === item.objective_id);
			const claims = (item.claim_refs || []).map((index) => evidence?.claims?.[index]).filter(Boolean);
			detail($item, __("Afirmações vinculadas às fontes"), claims.map(({ source_id, claim }) => source_id + " · " + claim).join("\n"));

			const describeItem = (decision) => summary.text([
				item.id, formats[item.format], verification[item.verification], decisions[decision || ""],
			].filter(Boolean).join(" · "));
			describeItem(item.decision);
			if (!assessment.can_review) {
				detail($item, __("Motivo da decisão"), item.reason);
				continue;
			}
			const decision = select($item, __("Decisão docente"), decisions, item.decision || "");
			decision.find('option[value="Approved"]').prop("disabled", item.verification !== "passed");
			decision.find('option[value=""]').prop("disabled", Boolean(item.decision));
			const reason = field($item, __("Motivo da decisão"), $("<textarea>", {
				class: "form-control input-with-feedback", rows: 2, maxlength: 1000,
			}).val(item.reason || ""));
			const update = () => {
				reason.prop({ required: Boolean(decision.val()), disabled: !decision.val() });
				describeItem(decision.val());
			};
			decision.on("change", update);
			update();
			inputs.push(() => {
				const selected = decision.val();
				const note = reason.val().trim();
				if (selected && (selected !== item.decision || note !== item.reason)) {
					return { item_id: item.id, decision: selected, reason: note };
				}
				return null;
			});
		}
		return () => inputs.map((read) => read()).filter(Boolean);
	}

	function showAssessment(initialAssessment, onLinked) {
		const dialog = new frappe.ui.Dialog({
			title: __("Engenharia de questões · {0}", [frappe.utils.escape_html(initialAssessment.name)]),
			size: "extra-large",
			fields: [{ fieldname: "workspace", fieldtype: "HTML" }],
		});
		const $panel = dialog.fields_dict.workspace.$wrapper;
		let timer;
		let active = true;
		let busy = false;
		dialog.$wrapper.on("hide.bs.modal", () => {
			active = false;
			clearTimeout(timer);
		});
		dialog.show();

		function render(assessment) {
			if (!active) return;
			const { name, status, revision } = assessment;
			const waiting = status === "Planning" || status === "Generating";
			$panel.off(".athena").empty();
			const $status = $("<p>", { class: "font-weight-bold", role: "status" })
				.text(statusLabels[status] || status).appendTo($panel);
			detail($panel, __("Finalidade"), purposes[assessment.purpose]);
			const $lessons = $("<p>").append($("<strong>").text(__("Aulas da avaliação") + " ")).appendTo($panel);
			for (const lesson of assessment.lessons) {
				$("<a>", {
					href: "/app/course-lesson/" + encodeURIComponent(lesson.name), target: "_blank", rel: "noopener noreferrer", class: "mr-2",
				}).text(lesson.title || lesson.name).appendTo($lessons);
			}
			if (assessment.legal) {
				detail($panel, __("Recorte jurídico"), [
					jurisdictions[assessment.jurisdiction] || assessment.jurisdiction, assessment.reference_date, assessment.comparison_date,
				]
					.filter(Boolean).join(" · "));
			}
			list($panel, __("Limitações"), assessment.limitations);

			async function update(action, args = {}) {
				if (!active || busy) return;
				clearTimeout(timer);
				busy = true;
				try {
					const view = await rpc(action, { name, revision, ...args }, action !== "get_assessment");
					render(view);
					if (action === "materialize_assessment" && view.status === "Materialized") onLinked?.();
				} catch {
					if (waiting && active) $status.text(__("Falha ao consultar o andamento. Atualize para continuar."));
				} finally {
					busy = false;
				}
			}

			if ((waiting && assessment.can_retry) || status === "Failed" || status === "Blocked") {
				button($panel, __("Retomar execução"), () => update("retry_assessment"));
			}
			if (waiting) {
				button($panel, __("Atualizar andamento"), () => update("get_assessment"));
				timer = setTimeout(() => update("get_assessment"), 4000);
				return;
			}
			reviewEvidence($panel, assessment.evidence);
			if (status === "Matrix") {
				$("<p>").text(__("Confira a matriz antes de gerar até {0} itens.", [assessment.quantity])).appendTo($panel);
				const readMatrix = matrixEditor($panel, assessment);
				button($panel, __("Confirmar matriz e gerar itens"), () => {
					const matrix = readMatrix();
					if (matrix) update("generate_assessment", { matrix: JSON.stringify(matrix) });
				}, "primary");
			}
			if (assessment.items.length) {
				$("<h5>").text(__("Itens privados para revisão")).appendTo($panel);
				const readDecisions = reviewItems($panel, assessment);
				if (assessment.can_review) {
					const covered = new Set(assessment.items.filter(({ decision, verification }) =>
						decision === "Approved" && verification === "passed").map(({ objective_id }) => objective_id));
					list($panel, __("Objetivos essenciais aguardando aprovação"), assessment.matrix
						.filter(({ essential, id }) => essential && !covered.has(id)).map(({ id, objective }) => id + " · " + objective));
					const reviewed = check($panel, __("Conferi as aulas e as fontes que sustentam os itens."), Boolean(assessment.source_reviewed));
					button($panel, __("Salvar parecer docente"), () => {
						if (!validated($panel)) return;
						const decisions = readDecisions();
						if (decisions.some(({ reason }) => !reason)) {
							frappe.msgprint(__("Registre um motivo para cada decisão docente."));
							return;
						}
						update("review_assessment", { decisions: JSON.stringify(decisions), source_reviewed: Number(reviewed.prop("checked")) });
					});
					const gated = [];
					if (assessment.can_retry) {
						gated.push(button($panel, __("Gerar nova versão"), () => frappe.confirm(
							__("Gerar uma nova versão a partir da matriz e do parecer docente salvo?"),
							() => update("retry_assessment"),
						)));
					}
					if (assessment.can_materialize) {
						gated.push(button($panel, __("Vincular ao curso"), () => frappe.confirm(
							__("Vincular os itens aprovados a este curso em rascunho? Uma avaliação anterior do mesmo recorte e finalidade sai da ementa atual. As tentativas registradas são preservadas."),
							() => update("materialize_assessment"),
						), "primary"));
					}
					$panel.on("input.athena change.athena", "input, select, textarea", () => {
						const changed = reviewed.prop("checked") !== Boolean(assessment.source_reviewed) || Boolean(readDecisions().length);
						for (const $action of gated) $action.prop("disabled", changed);
					});
				}
			}
			for (const [label, route, value] of [
				[__("Quiz desta oferta"), "lms-quiz", assessment.quiz],
				[__("Aula de avaliação"), "course-lesson", assessment.lesson],
			]) {
				if (value) $("<a>", { href: "/app/" + route + "/" + encodeURIComponent(value), class: "d-block mb-2" }).text(label).appendTo($panel);
			}
		}
		render(initialAssessment);
	}

	window.trivia_sync = window.trivia_sync || {};
	window.trivia_sync.openAthenaAssessment = async (courseName, onLinked) => {
		let workspace;
		try {
			workspace = await rpc("get_assessment_workspace", { course_name: courseName }, true);
		} catch {
			return;
		}
		const options = (entries) => Object.entries(entries).map(([value, label]) => ({ value, label }));
		let busy = false;
		const dialog = new frappe.ui.Dialog({
			title: __("Athena · Engenharia de questões"),
			size: "large",
			fields: [
				{ fieldname: "saved", fieldtype: "HTML" },
				{ fieldname: "lessons", fieldtype: "HTML" },
				{ fieldname: "purpose", fieldtype: "Select", label: __("Finalidade"), options: options(purposes), default: "practice", reqd: 1 },
				{ fieldname: "quantity", fieldtype: "Int", label: __("Quantidade de itens (1 a 15)"), default: 3, reqd: 1 },
				{ fieldname: "legal", fieldtype: "Check", label: __("Pesquisar fontes jurídicas") },
				{ fieldname: "jurisdiction", fieldtype: "Select", label: __("Jurisdição"), options: options(jurisdictions), default: "auto", depends_on: "legal" },
				{ fieldname: "reference_date", fieldtype: "Date", label: __("Data de referência"), depends_on: "legal", mandatory_depends_on: "legal" },
				{ fieldname: "comparison_date", fieldtype: "Date", label: __("Data posterior para comparação"), depends_on: "legal" },
				{
					fieldname: "manual_sources", fieldtype: "Table", label: __("Fontes oficiais complementares"), depends_on: "legal",
					description: __("Para uma redação histórica, informe o trecho conferido ou selecione o PDF oficial privado."),
					fields: [
						{ fieldname: "url", fieldtype: "Data", label: __("URL oficial"), in_list_view: 1, reqd: 1 },
						{ fieldname: "locator", fieldtype: "Data", label: __("Artigo ou página"), in_list_view: 1, reqd: 1 },
						{ fieldname: "reference_date", fieldtype: "Date", label: __("Data da redação"), in_list_view: 1 },
						{ fieldname: "title", fieldtype: "Data", label: __("Título e identificação da norma") },
						{ fieldname: "edition", fieldtype: "Data", label: __("Edição ou período de vigência"), reqd: 1 },
						{ fieldname: "attested", fieldtype: "Check", label: __("Conferi a redação oficial aplicável à data") },
						{ fieldname: "text", fieldtype: "Small Text", label: __("Trecho conferido na publicação") },
						{ fieldname: "file", fieldtype: "Link", options: "File", label: __("PDF privado em Arquivos") },
					],
				},
			],
			primary_action_label: __("Planejar matriz"),
			primary_action(values) {
				const lesson_names = lessons.filter(($input) => $input.prop("checked")).map(($input) => $input.val());
				if (lesson_names.length < 1 || lesson_names.length > 12) {
					frappe.msgprint(__("Escolha de uma a doze aulas salvas."));
					return;
				}
				if (!Number.isInteger(values.quantity) || values.quantity < 1 || values.quantity > 15) {
					frappe.msgprint(__("Indique de 1 a 15 itens."));
					return;
				}
				return open("create_assessment", {
					course_name: courseName, lesson_names: JSON.stringify(lesson_names),
					purpose: values.purpose, quantity: values.quantity, legal: Number(Boolean(values.legal)),
					...(values.legal ? {
						jurisdiction: values.jurisdiction, reference_date: values.reference_date || null,
						comparison_date: values.comparison_date || null,
						manual_sources: JSON.stringify((values.manual_sources || []).map((row) =>
							Object.fromEntries(["url", "locator", "reference_date", "title", "edition", "attested", "text", "file"]
								.map((key) => [key, row[key] || ""]))
						)),
					} : {}),
				});
			},
		});

		async function open(action, args) {
			if (busy) return;
			busy = true;
			try {
				const assessment = await rpc(action, args, true);
				dialog.hide();
				showAssessment(assessment, onLinked);
			} catch {
				// The server reports validation and permission errors through Desk.
			} finally {
				busy = false;
			}
		}

		const $saved = dialog.fields_dict.saved.$wrapper;
		if (workspace.drafts.length) {
			const runs = Object.fromEntries(workspace.drafts.map(({ name, status, modified }) => [
				name, [name, statusLabels[status] || status, modified].filter(Boolean).join(" · "),
			]));
			const run = select($saved, __("Avaliações salvas"), runs, workspace.drafts[0].name);
			button($saved, __("Abrir avaliação"), () => open("get_assessment", { name: run.val() }));
		}
		const $lessons = dialog.fields_dict.lessons.$wrapper;
		$("<h5>").text(__("Aulas da nova avaliação")).appendTo($lessons);
		const lessons = workspace.lessons.map(({ name, title }) => check($lessons, title || name, workspace.lessons.length === 1, name));
		if (!lessons.length) {
			$("<p>").text(__("Salve pelo menos uma aula vinculada a este curso.")).appendTo($lessons);
			dialog.disable_primary_action();
		}
		dialog.show();
	};
})();
