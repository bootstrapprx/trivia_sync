(() => {
	window.trivia_sync = window.trivia_sync || {};

	const OWL_SVG = `<svg class="trivia-svg-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
		<path d="M5 4l3.5 3A7.5 7.5 0 0 1 12 6.2c1.25 0 2.45.28 3.5.8L19 4l-.8 4.4A7.2 7.2 0 0 1 19.5 12.5c0 4.2-3.2 7.5-7.5 7.5s-7.5-3.3-7.5-7.5c0-1.5.45-2.9 1.3-4.1L5 4z"/>
		<circle cx="9.2" cy="11.6" r="1.8"/>
		<circle cx="14.8" cy="11.6" r="1.8"/>
		<path d="M12 13.4l-1.1 1.6L12 16.5l1.1-1.5L12 13.4z"/>
		<path d="M8.5 19.2c1 .5 2.2.8 3.5.8s2.5-.3 3.5-.8"/>
	</svg>`;

	const esc = (v) => frappe.utils.escape_html(String(v ?? ""));

	window.trivia_sync.reopenCourseRunInBuilder = (runName, onCreated) => {
		if (!runName) return;
		frappe.call({
			method: "trivia_sync.api.get_saved_athena_course_blueprint",
			args: { run_name: runName },
			freeze: true,
			freeze_message: __("Carregando ementa e progresso salvos..."),
		}).then(({ message }) => {
			if (!message?.blueprint) return;
			window.trivia_sync.openAthenaCourseBuilder({
				seedQuestion: message.seed_question || "",
				targetCourse: message.target_course || "",
				defaultPrompt: message.prompt || "",
				defaultLevel: message.level || "180",
				defaultMethodology: message.methodology || "",
				defaultTheme: message.theme || "",
				useTeacherMaterials: message.use_teacher_materials,
				includeQuiz: message.include_quiz,
				initialBlueprint: message.blueprint,
				initialResearch: message,
				cachedLessonsCount: message.cached_lessons_count || 0,
				reuseFromRun: runName,
				onCreated,
			});
		});
	};

	window.trivia_sync.openAthenaCourseBuilder = (options = {}) => {
		const initialResearch = options.initialResearch || {};
		const researchOptions = initialResearch.research_options || {};
		let researchEnabled = false;
		let planning = false;
		let acceptedResearchControls;
		let acceptedCourseControls;
		let loadingTarget = false;
		let currentPlan = options.initialBlueprint
			? {
					blueprint: JSON.parse(JSON.stringify(options.initialBlueprint)),
					bank_candidates: initialResearch.bank_candidates?.length ? initialResearch.bank_candidates
						: (options.initialBlueprint.recommended_question_names || []).map((qName) => ({
						name: qName,
						qcode: qName,
						title: __("Questão selecionada anteriormente"),
					})),
					research_run: initialResearch.research_run,
					plan_token: initialResearch.plan_token,
					evidence: initialResearch.evidence,
					gaps: initialResearch.gaps,
					model: initialResearch.model || "checkpoint",
					cachedLessonsCount: options.cachedLessonsCount || 0,
			  }
			: null;

		const dialog = new frappe.ui.Dialog({
			title: options.targetCourse
				? __("Athena · Gerar Capítulos no Curso ({0})", [options.targetCourse])
				: __("Athena · Criar Curso no LMS"),
			size: "extra-large",
			fields: [
				{
					fieldname: "intro_html",
					fieldtype: "HTML",
					options: `<div class="trivia-athena-dialog-intro">
						<span class="trivia-athena-emblem">${OWL_SVG}</span>
						<div class="text-muted small">
							${__("Escolha uma questão do banco (engenharia reversa) e/ou escreva uma pergunta norteadora. Primeiro a Athena monta a ementa e seleciona questões reais do banco para você revisar; depois redige todas as aulas e o Quiz em rascunho.")}
						</div>
					</div>`,
				},
				{
					fieldname: "seed_question",
					fieldtype: "Link",
					options: "LMS Question",
					label: __("Questão-base do banco (opcional se informar pergunta abaixo)"),
					default: options.seedQuestion || "",
				},
				{
					fieldname: "col_break_1",
					fieldtype: "Column Break",
				},
				{
					fieldname: "target_course",
					fieldtype: "Link",
					options: "LMS Course",
					label: __("Adicionar em curso existente (em branco = criar novo curso)"),
					default: options.targetCourse || "",
					change: () => { void loadTargetIdentity(); },
				},
				{
					fieldname: "theme",
					fieldtype: "Link",
					options: "Trivia Course Theme",
					label: __("Tema do curso"),
					default: options.defaultTheme || "",
					description: __("Selecione um tema existente ou crie um novo nesta lista."),
				},
				{
					fieldname: "sec_prompt",
					fieldtype: "Section Break",
				},
				{
					fieldname: "prompt",
					fieldtype: "Small Text",
					label: __("Pergunta norteadora, tema ou instruções para a Athena"),
					default: options.defaultPrompt || "",
					description: __("Ex.: 'Como funcionam os créditos adicionais na Lei 4.320/64?' ou orientações específicas sobre o foco didático."),
				},
				{
					fieldname: "sec_controls",
					fieldtype: "Section Break",
					label: __("Controles Didáticos"),
				},
				{
					fieldname: "level",
					fieldtype: "Select",
					label: __("Profundidade do curso"),
					options: [
						{ label: __("mais · Reconhecer e compreender"), value: "mais" },
						{ label: __("180 · Aplicar e justificar"), value: "180" },
						{ label: __("360 · Fundamentos, limites e análise crítica"), value: "360" },
					],
					default: options.defaultLevel || "180",
					reqd: 1,
				},
				{
					fieldname: "methodology",
					fieldtype: "Link",
					options: "Trivia Methodology",
					label: __("Metodologia"),
					default: options.defaultMethodology || "",
					description: __("Em branco, usa o template padrão da profundidade."),
					get_query: () => ({ filters: [
						["Trivia Methodology", "active", "=", 1],
						["Trivia Methodology", "activity_type", "=", "Lesson"],
						["Trivia Methodology", "course_depth", "in", ["", dialog.get_value("level")]],
					] }),
				},
				{
					fieldname: "col_break_2",
					fieldtype: "Column Break",
				},
				{
					fieldname: "use_teacher_materials",
					fieldtype: "Check",
					label: __("Usar meu Comentário do Professor e Páginas de Conhecimento como base didática"),
					default: options.useTeacherMaterials !== undefined ? options.useTeacherMaterials : 1,
				},
				{
					fieldname: "include_quiz",
					fieldtype: "Check",
					label: __("Criar aula prática final com LMS Quiz usando questões Prontas do banco"),
					default: options.includeQuiz !== undefined ? options.includeQuiz : 1,
				},
				{
					fieldname: "sec_research",
					fieldtype: "Section Break",
					label: __("Pesquisa jurídica"),
				},
				{
					fieldname: "jurisdiction",
					fieldtype: "Select",
					label: __("Jurisdição"),
					options: [
						{ label: __("Detectar pelo tema"), value: "auto" },
						{ label: __("Federal"), value: "federal" },
						{ label: __("Amazonas"), value: "amazonas" },
						{ label: __("Manaus"), value: "manaus" },
						{ label: __("Outra, com fontes manuais"), value: "outra" },
					],
					default: researchOptions.jurisdiction || "auto",
				},
				{
					fieldname: "reference_date",
					fieldtype: "Date",
					label: __("Data de referência"),
					default: researchOptions.reference_date || "",
					description: __("Em branco usa a data de hoje. Para pesquisar a redação histórica, indique a data aplicável."),
				},
				{
					fieldname: "comparison_date",
					fieldtype: "Date",
					label: __("Data posterior para comparação (opcional)"),
					default: researchOptions.comparison_date || "",
				},
				{
					fieldname: "manual_sources",
					fieldtype: "Table",
					label: __("Fontes oficiais adicionais"),
					data: researchOptions.manual_sources || [],
					description: __("Para consultar uma redação histórica, acrescente o trecho conferido ou indique um PDF privado da publicação oficial."),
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
				{
					fieldname: "sec_blueprint",
					fieldtype: "Section Break",
					label: __("Ementa Planejada pela Athena"),
				},
				{
					fieldname: "blueprint_html",
					fieldtype: "HTML",
					options: `<div class="text-muted small">${__("Clique em '1. Planejar Ementa com a Athena' para visualizar e editar os capítulos, aulas e questões sugeridas antes de criar o curso.")}</div>`,
				},
			],
			primary_action_label: __("1. Planejar Ementa com a Athena"),
			primary_action(values) {
				if (planning || loadingTarget) return;
				if (!values.target_course && !values.theme) {
					frappe.msgprint(__("Selecione ou crie o tema para o novo curso."));
					return;
				}
				const seed = (values.seed_question || "").trim();
				const promptText = (values.prompt || "").trim();
				if (!seed && !promptText) {
					frappe.msgprint(__("Selecione uma questão-base ou digite uma pergunta/tema norteador."));
					return;
				}
				planning = true;
				const requestedResearchControls = researchControlValues();
				const requestedCourseControls = courseControlValues();
				const manualSources = manualSourceRows();
				const supplyResearch = researchEnabled && Boolean(currentPlan?.research_run || values.jurisdiction !== "auto"
					|| values.reference_date || values.comparison_date || manualSources.length);
				frappe.call({
					method: "trivia_sync.api.plan_athena_course",
					freeze: true,
					freeze_message: __("Athena está estruturando a ementa e buscando questões correlatas..."),
					args: {
						seed_question: seed || null,
						prompt: promptText,
						level: values.level || "180",
						methodology: values.methodology || null,
						use_teacher_materials: values.use_teacher_materials ? 1 : 0,
						target_course: values.target_course || null,
						theme: values.theme || null,
						include_quiz: values.include_quiz ? 1 : 0,
						...(supplyResearch ? {
							jurisdiction: values.jurisdiction,
							reference_date: values.reference_date,
							comparison_date: values.comparison_date,
							manual_sources: manualSources.length ? JSON.stringify(manualSources) : null,
							edited_blueprint: currentPlan?.research_run && acceptedCourseControls === requestedCourseControls
								? JSON.stringify(currentPlan.blueprint) : null,
						} : {}),
					},
				}).then(async ({ message }) => {
					if (message?.run) {
						const alert = renderPlanProgress(message.run);
						message = await waitForCoursePlan(message.run, alert);
					}
					if (!message?.blueprint) return;
					currentPlan = message;
					acceptedResearchControls = requestedResearchControls;
					acceptedCourseControls = requestedCourseControls;
					renderBlueprintEditor();
				}).finally(() => {
					planning = false;
				});
			},
		});

		const courseControlValues = () => JSON.stringify(
			["target_course", "theme", "level", "methodology", "seed_question", "prompt", "use_teacher_materials"]
				.map((key) => dialog.get_value(key) || "")
		);
		const loadTargetIdentity = async () => {
			const target = dialog.get_value("target_course");
			if (!target) {
				loadingTarget = false;
				for (const key of ["theme", "level", "methodology"]) dialog.set_df_property(key, "read_only", 0);
				return;
			}
			loadingTarget = true;
			try {
				const { message } = await frappe.db.get_value("LMS Course", target, [
					"trivia_course_theme", "trivia_course_depth", "trivia_course_methodology",
				]);
				if (dialog.get_value("target_course") !== target) return;
				for (const [key, value] of Object.entries({
					theme: message?.trivia_course_theme,
					level: message?.trivia_course_depth,
					methodology: message?.trivia_course_methodology,
				})) {
					await dialog.set_value(key, value || (key === "level" ? "180" : ""));
					dialog.set_df_property(key, "read_only", Number(key === "theme" || Boolean(value)));
				}
			} catch {
				if (dialog.get_value("target_course") === target) {
					await dialog.set_value("target_course", "");
					frappe.msgprint(__("Não foi possível consultar os vínculos do curso de destino."));
				}
			} finally {
				if (dialog.get_value("target_course") === target) loadingTarget = false;
			}
		};

		const researchControlNames = ["jurisdiction", "reference_date", "comparison_date", "manual_sources"];
		const manualSourceRows = () => (dialog.get_value("manual_sources") || []).map((row) =>
			Object.fromEntries(
				["url", "locator", "reference_date", "title", "edition", "attested", "text", "file", "jurisdiction"]
					.map((key) => [key, row[key] || ""])
			)
		);
		const researchControlValues = () => JSON.stringify([
			...researchControlNames.slice(0, -1).map((name) => dialog.get_value(name) || ""),
			manualSourceRows(),
		]);

		const renderPlanProgress = (runName) => {
			const panel = dialog.fields_dict.blueprint_html.$wrapper;
			const alert = $('<div class="alert alert-info py-2 small" role="status"></div>');
			alert.text(__("Pesquisando fontes oficiais. Execução {0}", [runName]));
			panel.empty().append(alert);
			return alert;
		};

		const waitForCoursePlan = async (runName, alert) => {
			while (dialog.display) {
				await new Promise((resolve) => setTimeout(resolve, 3500));
				if (!dialog.display) return null;
				const { message: run } = await frappe.call({
					method: "trivia_sync.api.get_athena_course_run_status", args: { run_name: runName },
				});
				alert.text(run.current_operation || __("Pesquisando fontes oficiais"));
				if (run.status === "Completed" || run.status === "Blocked") {
					const { message } = await frappe.call({
						method: "trivia_sync.api.get_saved_athena_course_blueprint", args: { run_name: runName },
					});
					return message;
				}
				if (["Failed", "Error"].includes(run.status)) {
					alert.removeClass("alert-info").addClass("alert-warning").text(
						__("A pesquisa foi interrompida. Consulte a execução {0} no Dashboard.", [runName])
					);
					return null;
				}
			}
			return null;
		};

		const sourceLabel = (source) => [source.title, source.locator, source.reference_date].filter(Boolean).join(" · ");

		const countLessons = (bp) =>
			(bp?.chapters || []).reduce((acc, ch) => acc + ((ch.lessons || []).length), 0);

		const renderBlueprintEditor = () => {
			if (!currentPlan) return;
			const bp = currentPlan.blueprint;
			const candidates = currentPlan.bank_candidates || [];
			const selectedSet = new Set(bp.recommended_question_names || []);
			const totalLessons = countLessons(bp);
			const targetCourse = (dialog.get_value("target_course") || "").trim();

			const gaps = currentPlan.gaps || [];
			const evidence = currentPlan.evidence || [];
			const sources = new Map(evidence.map((source) => [source.id, source]));
			const sourcesHtml = currentPlan.research_run ? `
				<div class="mb-3">
					${gaps.length ? `<div class="alert alert-warning py-2 small">
						<strong>${__("Ementa salva. Revise o escopo ou acrescente fontes e pesquise novamente.")}</strong>
						<ul class="mb-0">${gaps.map((gap) => `<li>${esc(gap)}</li>`).join("")}</ul>
					</div>` : ""}
					${evidence.length ? `<details class="small">
						<summary>${__("Fontes oficiais encontradas")}</summary>
						<ul class="mb-0">${evidence.map((source) => {
							const label = esc(sourceLabel(source));
							const url = String(source.url || "");
							return `<li>${url.startsWith("https://")
								? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${label}</a>`
								: label}</li>`;
						}).join("")}</ul>
					</details>` : ""}
				</div>` : "";

			const chaptersHtml = (bp.chapters || []).map((ch, cIdx) => {
				const lessonsHtml = (ch.lessons || []).map((les, lIdx) => `
					<div class="p-2 mb-2 rounded border" style="background: var(--card-bg);" data-chapter="${cIdx}" data-lesson="${lIdx}">
						<div class="d-flex align-items-center justify-content-between mb-1" style="gap: 8px;">
							<input type="text" class="form-control form-control-sm font-weight-bold" data-edit="lesson-title" data-chapter="${cIdx}" data-lesson="${lIdx}" value="${esc(les.title)}" placeholder="${esc(__("Título da aula"))}">
							<button type="button" class="btn btn-xs btn-default text-danger" data-action="remove-lesson" data-chapter="${cIdx}" data-lesson="${lIdx}" title="${esc(__("Remover aula"))}">✕</button>
						</div>
						<input type="text" class="form-control form-control-sm text-muted" data-edit="lesson-objective" data-chapter="${cIdx}" data-lesson="${lIdx}" value="${esc(les.objective || "")}" placeholder="${esc(__("Objetivo da aula"))}">
						<input type="text" class="form-control form-control-sm mt-1" data-edit="lesson-retrieval" data-chapter="${cIdx}" data-lesson="${lIdx}" value="${esc(les.retrieval || "")}" placeholder="${esc(__("Prática planejada (opcional)"))}" aria-label="${esc(__("Prática planejada"))}">
						${(les.legal_points || []).map((point) => `<p class="small text-muted mb-1">
							${esc(point.point)} · ${esc(point.source_ids.map((id) => sources.get(id)?.locator).filter(Boolean).join(", ")
								|| __("Evidência insuficiente"))}
						</p>`).join("")}
					</div>
				`).join("");

				return `
					<div class="frappe-card p-3 mb-3" data-chapter-card="${cIdx}">
						<div class="d-flex align-items-center justify-content-between mb-2" style="gap: 8px;">
							<div class="d-flex align-items-center flex-grow-1" style="gap: 8px;">
								<span class="badge badge-secondary">${__("Cap. {0}", [cIdx + 1])}</span>
								<input type="text" class="form-control form-control-sm font-weight-bold" data-edit="chapter-title" data-chapter="${cIdx}" value="${esc(ch.title)}" placeholder="${esc(__("Título do capítulo"))}">
							</div>
							<button type="button" class="btn btn-xs btn-default text-danger" data-action="remove-chapter" data-chapter="${cIdx}">${__("Remover capítulo")}</button>
						</div>
						<div class="pl-2">${lessonsHtml}</div>
						<button type="button" class="btn btn-xs btn-default mt-1" data-action="add-lesson" data-chapter="${cIdx}">${__("+ Adicionar aula")}</button>
					</div>
				`;
			}).join("");

			const questionsHtml = candidates.length
				? candidates.map((q) => {
					const checked = selectedSet.has(q.name) ? "checked" : "";
					return `
						<label class="d-flex align-items-start p-2 mb-1 rounded border small" style="gap: 8px; cursor: pointer; margin: 0;">
							<input type="checkbox" class="mt-1" data-question-check="${esc(q.name)}" ${checked}>
							<div>
								<strong>${esc(q.qcode)}</strong> · ${esc(q.title)}
								<div class="text-muted">${esc([q.banca, q.materia, q.assunto, q.ano].filter(Boolean).join(" · "))}</div>
								${q.learning_objective ? `<div class="text-muted">${esc(q.learning_objective)}</div>` : ""}
							</div>
						</label>
					`;
				}).join("")
				: `<div class="text-muted small">${__("Nenhuma questão Pronta correlata encontrada no banco para o Quiz.")}</div>`;

			const defaultBg = totalLessons >= 5 ? "checked" : "";

			dialog.fields_dict.blueprint_html.$wrapper.html(`
				<div class="p-3 rounded border" style="background: var(--control-bg);">
					${currentPlan.cachedLessonsCount ? `<div class="alert alert-info py-2 small mb-3">${__("Aulas salvas podem ser reaproveitadas se o plano e as fontes continuarem compatíveis.")}</div>` : ""}
					<div class="d-flex flex-wrap justify-content-between align-items-center mb-3" style="gap: 8px;">
						<span class="indicator-pill blue">${__("Ementa gerada pela Athena")} (${esc(currentPlan.model)})</span>
						<span class="text-muted small">${__("{0} capítulo(s) · {1} aula(s) teórica(s)", [(bp.chapters || []).length, totalLessons])}</span>
					</div>

					${!targetCourse ? `
					<div class="row mb-3">
						<div class="col-md-6 mb-2">
							<label class="small font-weight-bold">${__("Título do Curso")}</label>
							<input type="text" class="form-control form-control-sm" data-edit="course-title" value="${esc(bp.course_title || "")}">
						</div>
						<div class="col-md-6 mb-2">
							<label class="small font-weight-bold">${__("Introdução curta")}</label>
							<input type="text" class="form-control form-control-sm" data-edit="short-intro" value="${esc(bp.short_introduction || "")}">
						</div>
					</div>` : `<div class="alert alert-info py-2 small mb-3">${__("Os capítulos abaixo serão adicionados ao curso existente:")} <strong>${esc(targetCourse)}</strong></div>`}

					<div class="mb-3">
						<label class="small font-weight-bold" for="athena-learning-outcome">${__("Resultado de aprendizagem")}</label>
						<input id="athena-learning-outcome" type="text" class="form-control form-control-sm" data-edit="learning-outcome" value="${esc(bp.learning_outcome || "")}">
						${bp.source_limitations ? `<p class="small text-muted mt-2 mb-0">${esc(bp.source_limitations)}</p>` : ""}
					</div>
					${sourcesHtml}
					<div class="mb-2 d-flex justify-content-between align-items-center">
						<strong class="small text-uppercase text-muted">${__("Capítulos & Aulas")}</strong>
						<button type="button" class="btn btn-xs btn-default" data-action="add-chapter">${__("+ Adicionar capítulo")}</button>
					</div>
					<div>${chaptersHtml}</div>

					<div class="mt-3 mb-3">
						<div class="row mb-2">
							<div class="col-md-7">
								<strong class="small text-uppercase text-muted">${__("Questões do Banco para o LMS Quiz")} (${selectedSet.size}/${candidates.length})</strong>
							</div>
							<div class="col-md-5">
								<input type="text" class="form-control form-control-sm" data-edit="quiz-title" value="${esc(bp.quiz_title || "")}" placeholder="${esc(__("Título do Quiz"))}">
							</div>
						</div>
						<div style="max-height: 210px; overflow-y: auto; display: flex; flex-direction: column; gap: 4px;">
							${questionsHtml}
						</div>
					</div>

					<div class="pt-3 border-top d-flex flex-wrap justify-content-between align-items-center" style="gap: 12px;">
						<label class="d-flex align-items-center small mb-0" style="gap: 6px; cursor: pointer;">
							<input type="checkbox" data-edit="run-in-background"
								${currentPlan.research_run ? "checked disabled" : defaultBg}>
							<span>${__("Gerar em segundo plano (recomendado para 5+ aulas para evitar timeout)")}</span>
						</label>
						<button type="button" class="btn btn-primary btn-sm font-weight-bold" data-action="materialize-course" ${gaps.length ? "disabled" : ""}>
							${targetCourse ? __("2. Gerar e Anexar Capítulos no LMS") : __("2. Gerar Curso Completo em Rascunho")}
						</button>
					</div>
				</div>
			`);
		};

		const wrap = dialog.$wrapper;

		wrap.on("input change", "[data-edit]", (ev) => {
			if (!currentPlan) return;
			const el = ev.currentTarget;
			const kind = el.getAttribute("data-edit");
			const bp = currentPlan.blueprint;
			if (kind === "course-title") bp.course_title = el.value;
			else if (kind === "short-intro") bp.short_introduction = el.value;
			else if (kind === "learning-outcome") bp.learning_outcome = el.value;
			else if (kind === "quiz-title") bp.quiz_title = el.value;
			else if (kind === "chapter-title") {
				const cIdx = Number(el.getAttribute("data-chapter"));
				if (bp.chapters[cIdx]) bp.chapters[cIdx].title = el.value;
			} else if (kind === "lesson-title") {
				const cIdx = Number(el.getAttribute("data-chapter"));
				const lIdx = Number(el.getAttribute("data-lesson"));
				if (bp.chapters[cIdx]?.lessons?.[lIdx]) bp.chapters[cIdx].lessons[lIdx].title = el.value;
			} else if (kind === "lesson-objective" || kind === "lesson-retrieval") {
				const cIdx = Number(el.getAttribute("data-chapter"));
				const lIdx = Number(el.getAttribute("data-lesson"));
				const lesson = bp.chapters[cIdx]?.lessons?.[lIdx];
				if (lesson) lesson[kind === "lesson-objective" ? "objective" : "retrieval"] = el.value;
			}
		});

		wrap.on("change", "[data-question-check]", () => {
			if (!currentPlan) return;
			const checked = [];
			wrap.find("[data-question-check]:checked").each((_, node) => {
				checked.push(node.getAttribute("data-question-check"));
			});
			currentPlan.blueprint.recommended_question_names = checked;
		});

		wrap.on("click", '[data-action="add-chapter"]', () => {
			if (!currentPlan) return;
			currentPlan.blueprint.chapters.push({
				title: __("Novo Capítulo"),
				description: "",
				lessons: [{ title: __("Nova Aula"), objective: "", key_points: [__("Conceito central"), __("Aplicação em prova")] }],
			});
			renderBlueprintEditor();
		});

		wrap.on("click", '[data-action="remove-chapter"]', (ev) => {
			if (!currentPlan) return;
			const cIdx = Number(ev.currentTarget.getAttribute("data-chapter"));
			if (currentPlan.blueprint.chapters.length <= 1) {
				frappe.msgprint(__("O curso precisa ter ao menos um capítulo."));
				return;
			}
			currentPlan.blueprint.chapters.splice(cIdx, 1);
			renderBlueprintEditor();
		});

		wrap.on("click", '[data-action="add-lesson"]', (ev) => {
			if (!currentPlan) return;
			const cIdx = Number(ev.currentTarget.getAttribute("data-chapter"));
			currentPlan.blueprint.chapters[cIdx]?.lessons.push({
				title: __("Nova Aula"),
				objective: "",
				key_points: [__("Fundamentação"), __("Pegadinhas da banca")],
			});
			renderBlueprintEditor();
		});

		wrap.on("click", '[data-action="remove-lesson"]', (ev) => {
			if (!currentPlan) return;
			const cIdx = Number(ev.currentTarget.getAttribute("data-chapter"));
			const lIdx = Number(ev.currentTarget.getAttribute("data-lesson"));
			const lessons = currentPlan.blueprint.chapters[cIdx]?.lessons || [];
			if (lessons.length <= 1) {
				frappe.msgprint(__("Cada capítulo precisa ter ao menos uma aula."));
				return;
			}
			lessons.splice(lIdx, 1);
			renderBlueprintEditor();
		});

		wrap.on("click", '[data-action="materialize-course"]', () => {
			if (!currentPlan || planning || loadingTarget) return;
			if (acceptedCourseControls !== courseControlValues()) {
				frappe.msgprint(__("Planeje a ementa novamente após alterar os dados do curso."));
				return;
			}
			if (currentPlan.research_run && acceptedResearchControls !== researchControlValues()) {
				frappe.msgprint(__("Pesquise a ementa novamente para aplicar as alterações de jurisdição, data ou fontes."));
				return;
			}
			const values = dialog.get_values() || {};
			if (!values.target_course && !values.theme) {
				frappe.msgprint(__("Selecione ou crie o tema para o novo curso."));
				return;
			}
			const runBg = wrap.find('[data-edit="run-in-background"]').is(":checked");
			const args = {
				blueprint: JSON.stringify(currentPlan.blueprint),
				target_course: values.target_course || null,
				seed_question: values.seed_question || null,
				prompt: values.prompt || "",
				level: values.level || "180",
				methodology: values.methodology || null,
				use_teacher_materials: values.use_teacher_materials ? 1 : 0,
				include_quiz: values.include_quiz ? 1 : 0,
				reuse_from_run: options.reuseFromRun || null,
				research_run: currentPlan.research_run || null,
				theme: values.theme || null,
				plan_token: currentPlan.plan_token || null,
			};

			if (runBg) {
				frappe.call({
					method: "trivia_sync.api.enqueue_athena_course",
					args,
				}).then(({ message }) => {
					dialog.hide();
					const runName = message?.run;
					const modeNote = message?.executor === "local_thread" ? __("thread local ativa") : __("worker RQ");
					frappe.show_alert({
						message: __("Geração iniciada em segundo plano ({0} · Run {1}). Acompanhe no Dashboard!", [modeNote, runName || "—"]),
						indicator: "blue",
					});
					if (typeof options.onCreated === "function") options.onCreated(message);

					if (runName) {
						let lastOp = "";
						const watch = setInterval(() => {
							frappe.call({
								method: "trivia_sync.api.get_athena_course_run_status",
								args: { run_name: runName },
							}).then(({ message: st }) => {
								if (!st) return;
								if (st.status === "Running" && st.current_operation && st.current_operation !== lastOp) {
									lastOp = st.current_operation;
									frappe.show_alert({ message: `Athena: ${st.current_operation}`, indicator: "blue" });
								} else if (st.status === "Completed") {
									clearInterval(watch);
									frappe.show_alert({
										message: __("Athena concluiu a geração! ({0})", [st.current_operation || runName]),
										indicator: "green",
									});
									if (typeof options.onCreated === "function") options.onCreated(st);
								} else if (["Failed", "Error", "Blocked"].includes(st.status)) {
									clearInterval(watch);
									frappe.msgprint({
										title: __("Falha na geração do curso ({0})", [runName]),
										indicator: "red",
										message: `<pre class="small" style="white-space: pre-wrap;">${esc(st.error_log || "Verifique os detalhes em Trivia Sync Run.")}</pre>
											<a href="/app/trivia-sync-run/${encodeURIComponent(runName)}">${__("Abrir execução e editar ementa salva")}</a>`,
									});
								}
							}).catch(() => clearInterval(watch));
						}, 4500);
					}
				});
				return;
			}

			frappe.call({
				method: "trivia_sync.api.create_athena_course",
				freeze: true,
				freeze_message: __("Athena está redigindo as aulas completas e montando o Quiz no LMS..."),
				args,
			}).then(({ message }) => {
				if (!message) return;
				dialog.hide();
				frappe.show_alert({
					message: __("Curso '{0}' pronto ({1} capítulo(s), {2} aula(s))!", [
						message.course_title || message.course_name,
						message.chapters_created || 0,
						message.lessons_created || 0,
					]),
					indicator: "green",
				});
				if (typeof options.onCreated === "function") {
					options.onCreated(message);
				} else if (message.course_name) {
					frappe.set_route("Form", "LMS Course", message.course_name);
				}
			});
		});

		for (const name of ["sec_research", ...researchControlNames]) {
			dialog.fields_dict[name].df.hidden = 1;
			dialog.fields_dict[name].refresh();
		}
		frappe.call({ method: "trivia_sync.api.athena_course_research_enabled" }).then(({ message }) => {
			researchEnabled = Boolean(message);
			if (!researchEnabled) return;
			for (const name of ["sec_research", ...researchControlNames]) {
				dialog.fields_dict[name].df.hidden = 0;
				dialog.fields_dict[name].refresh();
			}
		});
		dialog.show();
		acceptedResearchControls = researchControlValues();
		acceptedCourseControls = courseControlValues();
		if (options.targetCourse) void loadTargetIdentity().then(() => { acceptedCourseControls = courseControlValues(); });
		if (currentPlan) {
			renderBlueprintEditor();
		}
	};
})();
