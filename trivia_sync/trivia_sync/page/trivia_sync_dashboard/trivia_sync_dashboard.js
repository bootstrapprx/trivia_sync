frappe.pages["trivia-sync-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Painel Trivia Concursos"),
		single_column: true,
	});
	const main = page.main.addClass("trivia-dashboard-page");

	const OWL_SVG = `<svg class="trivia-dash-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
		<path d="M5 4l3.5 3A7.5 7.5 0 0 1 12 6.2c1.25 0 2.45.28 3.5.8L19 4l-.8 4.4A7.2 7.2 0 0 1 19.5 12.5c0 4.2-3.2 7.5-7.5 7.5s-7.5-3.3-7.5-7.5c0-1.5.45-2.9 1.3-4.1L5 4z"/>
		<circle cx="9.2" cy="11.6" r="1.8"/><circle cx="14.8" cy="11.6" r="1.8"/>
		<path d="M12 13.4l-1.1 1.6L12 16.5l1.1-1.5L12 13.4z"/><path d="M8.5 19.2c1 .5 2.2.8 3.5.8s2.5-.3 3.5-.8"/>
	</svg>`;
	const UPLOAD_SVG = `<svg class="trivia-dash-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>`;
	const REFRESH_SVG = `<svg class="trivia-dash-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="23 4 23 10 17 10"/><polyline points="1 20 1 14 7 14"/><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/></svg>`;
	const LIST_SVG = `<svg class="trivia-dash-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/></svg>`;

	main.html(`
		<header class="trivia-dash-hero frappe-card">
			<div class="trivia-dash-hero-main">
				<span class="trivia-dash-owl-badge">${OWL_SVG}</span>
				<div>
					<div class="trivia-dash-eyebrow">TRIVIA SYNC · ATHENA</div>
					<h2>Central Editorial & Cursos LMS</h2>
					<p>Acompanhe curadoria de questões, enriquecimento pedagógico com a Athena, cursos, simulados e tarefas em segundo plano.</p>
				</div>
			</div>
			<div class="trivia-dash-hero-actions">
				<a class="btn btn-default btn-sm trivia-dash-btn" href="/app/trivia-athena">${__("Central Athena")}</a>
				<button class="btn btn-primary btn-sm trivia-dash-btn" data-action="create-course">${OWL_SVG}<span>Athena · Criar Curso</span></button>
				<button class="btn btn-default btn-sm trivia-dash-btn" data-action="import-exam">${UPLOAD_SVG}<span>Importar Prova Pronta</span></button>
				<button class="btn btn-default btn-sm trivia-dash-btn" data-action="open-questions">${LIST_SVG}<span>Banco de Questões</span></button>
				<button class="btn btn-default btn-sm trivia-dash-btn" data-action="refresh" title="Atualizar agora">${REFRESH_SVG}<span>Atualizar</span></button>
			</div>
		</header>

		<section class="trivia-dash-kpis" data-kpis></section>

		<section class="frappe-card trivia-dashboard-card trivia-dash-runs-section">
			<div class="trivia-dash-section-head">
				<div>
					<h3>Execuções Recentes & Segundo Plano</h3>
					<span class="text-muted small" data-worker-subtitle>Carregando estado dos workers...</span>
				</div>
				<div class="trivia-dash-filter-pills" data-run-filters>
					<button type="button" class="trivia-filter-pill is-active" data-filter="all">Todas</button>
					<button type="button" class="trivia-filter-pill" data-filter="active">Em andamento</button>
					<button type="button" class="trivia-filter-pill" data-filter="failed">Com falha</button>
				</div>
			</div>
			<div class="trivia-dashboard-table-wrap">
				<table class="table trivia-dash-table">
					<thead>
						<tr>
							<th>Origem</th>
							<th>Operação & Etapa Atual</th>
							<th>Status</th>
							<th>Resultado</th>
							<th>Horário</th>
							<th class="text-right">Ações</th>
						</tr>
					</thead>
					<tbody data-runs></tbody>
				</table>
			</div>
		</section>

		<div class="trivia-dash-two-col">
			<section class="frappe-card trivia-dashboard-card">
				<div class="trivia-dash-section-head">
					<div>
						<h3>Dificuldade Classificada pela Athena</h3>
						<span class="text-muted small" data-difficulty-subtitle>Distribuição de 1 a 5 estrelas</span>
					</div>
					<a class="btn btn-xs btn-default" href="/app/lms-question">Abrir questões →</a>
				</div>
				<div data-difficulty></div>
			</section>

			<section class="frappe-card trivia-dashboard-card">
				<div class="trivia-dash-section-head">
					<div>
						<h3>Saúde Editorial, Conhecimento & QAPI</h3>
						<span class="text-muted small">Prontidão do acervo e integrações</span>
					</div>
					<a class="btn btn-xs btn-default" href="/app/trivia-sync-settings">Configurações →</a>
				</div>
				<div data-health></div>
			</section>
		</div>

		<section class="frappe-card trivia-dashboard-card" data-coverage-section>
			<div class="trivia-dash-section-head">
				<div>
					<h3>Cobertura por Cargo de Concurso</h3>
					<span class="text-muted small"> Questões elegíveis e pendentes de revisão por cargo configurado</span>
				</div>
				<a class="btn btn-xs btn-default" href="/app/trivia-contest-position">Gerenciar cargos →</a>
			</div>
			<div data-coverage-body></div>
		</section>

		<details class="frappe-card trivia-dashboard-card trivia-dash-details" data-endpoints-details style="display:none;">
			<summary>Métricas técnicas de endpoints QAPI</summary>
			<div class="trivia-dashboard-table-wrap mt-3">
				<table class="table trivia-dash-table">
					<thead>
						<tr>
							<th>Endpoint</th>
							<th>Recebidos</th>
							<th>Criados</th>
							<th>Atualizados</th>
							<th>Falhas</th>
							<th>Aproveitamento</th>
						</tr>
					</thead>
					<tbody data-endpoints></tbody>
				</table>
			</div>
		</details>

		<div class="trivia-dashboard-updated text-muted small" data-updated></div>
	`);

	const esc = (v) => frappe.utils.escape_html(String(v ?? ""));
	let pollTimer = null;
	let lastData = null;
	let activeRunFilter = "all";

	const STATUS_LABELS = {
		Completed: "Concluído",
		Running: "Executando",
		Queued: "Na fila",
		Partial: "Parcial · Retomável",
		Failed: "Falha · Retomável",
		Error: "Erro · Irrecuperável",
		Blocked: "Pausado · Retomável",
	};

	const OP_LABELS = {
		"Create LMS Course": "Criar Curso no LMS",
		"AI enrichment": "Análise da Athena",
		"QAPI ingestion": "Importação QAPI",
		"Full QAPI sync": "Sincronização completa QAPI",
		"Pull questions": "Importar questões QAPI",
		"Push LMS content": "Sincronizar LMS → Trivia",
		"QAPI reformat": "Reparar formatação QAPI",
	};

	const DIFF_LABELS = {
		"1": "Muito fácil",
		"2": "Fácil",
		"3": "Média",
		"4": "Difícil",
		"5": "Muito difícil",
	};

	const pillClass = (status) => {
		if (status === "Completed") return "green";
		if (status === "Queued") return "blue";
		if (status === "Running") return "orange";
		if (status === "Partial") return "yellow";
		return "red";
	};

	const formatOperation = (op) => {
		const raw = String(op || "");
		if (OP_LABELS[raw]) return OP_LABELS[raw];
		if (raw.startsWith("AI batch")) return raw.replace("AI batch", "Lote Athena");
		return raw || "Operação";
	};

	const formatTimestamp = (ts) => {
		if (!ts) return "—";
		try {
			const d = new Date(String(ts).replace(" ", "T"));
			if (Number.isNaN(d.getTime())) return String(ts).slice(0, 16);
			const pad = (n) => String(n).padStart(2, "0");
			return `${pad(d.getDate())}/${pad(d.getMonth() + 1)} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
		} catch (e) {
			return String(ts).slice(0, 16);
		}
	};

	const formatRunOutcome = (run) => {
		const created = Number(run.records_created || 0);
		const updated = Number(run.records_updated || 0);
		const skipped = Number(run.records_skipped || 0);
		const errors = Number(run.records_errors || 0);
		const parts = [];
		if (created) parts.push(`+${created} criado(s)`);
		if (updated) parts.push(`${updated} atualiz.`);
		if (skipped) parts.push(`${skipped} ignor.`);
		if (errors) parts.push(`<span class="text-danger font-weight-bold">${errors} erro(s)</span>`);
		if (run.source === "QAPI" && Number(run.requests_made || 0) > 0) {
			parts.push(`<span class="text-muted">${esc(run.credits_used || 0)} créd.</span>`);
		}
		return parts.length ? parts.join(" · ") : `<span class="text-muted">—</span>`;
	};

	const renderRuns = (runs) => {
		const filtered = (runs || []).filter((r) => {
			if (activeRunFilter === "active") return r.status === "Running" || r.status === "Queued";
			if (activeRunFilter === "failed") return ["Failed", "Error", "Partial", "Blocked"].includes(r.status);
			return true;
		});

		if (!filtered.length) {
			main.find("[data-runs]").html(
				`<tr><td colspan="6" class="text-center text-muted py-4">Nenhuma execução encontrada para este filtro.</td></tr>`
			);
			return;
		}

		main.find("[data-runs]").html(
			filtered.map((run) => {
				const canResume = Boolean(run.can_resume);
				const hasBlueprint = Boolean(run.has_blueprint);
				const sourceBadge = run.source === "Athena" || run.source === "IA" ? "trivia-source-athena" : "trivia-source-default";
				const sourceLabel = run.source === "IA" ? "Athena" : (run.source || "Sistema");
				const statusTone = run.status === "Failed" ? "orange" : pillClass(run.status);

				return `
					<tr class="trivia-run-row" data-run-name="${esc(run.name)}">
						<td><span class="trivia-source-pill ${sourceBadge}">${esc(sourceLabel)}</span></td>
						<td class="trivia-run-op-cell">
							<div class="font-weight-bold">${esc(formatOperation(run.operation))}</div>
							${run.current_operation ? `<div class="text-muted small">${esc(run.current_operation)}</div>` : ""}
							${run.checkpoint_summary ? `<div class="small text-primary mt-1"><strong>Checkpoint:</strong> ${esc(run.checkpoint_summary)}</div>` : ""}
							${run.error_snippet ? `<div class="trivia-run-error">${esc(run.error_snippet)}</div>` : ""}
						</td>
						<td><span class="indicator-pill ${statusTone}">${esc(STATUS_LABELS[run.status] || run.status)}</span></td>
						<td class="small">${formatRunOutcome(run)}</td>
						<td class="small text-muted text-nowrap">${esc(formatTimestamp(run.finished_at || run.started_at))}</td>
						<td class="text-right text-nowrap">
							${canResume ? `<button type="button" class="btn btn-xs btn-primary mr-1" data-resume-run="${esc(run.name)}" title="Retomar de onde parou aproveitando o checkpoint salvo no banco">↻ Retomar</button>` : ""}
							${hasBlueprint ? `<button type="button" class="btn btn-xs btn-default mr-1" data-edit-blueprint="${esc(run.name)}" title="Reabrir ementa salva no Construtor">✎ Ementa</button>` : ""}
							<a class="btn btn-xs btn-default" href="/app/trivia-sync-run/${encodeURIComponent(run.name)}">Detalhes</a>
						</td>
					</tr>
				`;
			}).join("")
		);
	};

	const kpiCard = ({ label, value, detail, tone = "blue", href = "", progress = null }) => `
		<a class="frappe-card trivia-kpi-card tone-${esc(tone)}" href="${esc(href || "#")}" ${href ? "" : 'onclick="return false;"'}>
			<div class="trivia-kpi-label">${esc(label)}</div>
			<div class="trivia-kpi-value">${esc(value)}</div>
			${progress !== null ? `<div class="trivia-kpi-bar"><i style="width:${Math.max(0, Math.min(100, Number(progress) || 0))}%"></i></div>` : ""}
			<div class="trivia-kpi-detail">${esc(detail)}</div>
		</a>
	`;

	const render = (data) => {
		lastData = data;
		const q = data.questions || {};
		const w = data.workers || {};
		const c = data.catalogs || {};
		const e = data.editorial || {};
		const s = data.source_sync || {};
		const m = data.materials || {};
		const courses = data.courses || {};

		const activeCount = (w.running || 0) + (w.queued || 0);
		const readyPct = q.total ? Math.round(((e.ready_questions || 0) / q.total) * 100) : 0;

		main.find("[data-kpis]").html([
			kpiCard({
				label: "Banco de Questões",
				value: q.total || 0,
				detail: `${q.enriched || 0} analisadas pela Athena (${q.coverage_percent || 0}%) · ${q.pending || 0} pendentes`,
				tone: "blue",
				href: "/app/lms-question",
				progress: q.coverage_percent || 0,
			}),
			kpiCard({
				label: "Prontidão no LMS",
				value: `${e.ready_questions || 0} Prontas`,
				detail: `${e.pending_review || 0} em preparação${e.oldest_pending_days ? ` · mais antiga há ${e.oldest_pending_days}d` : ""}`,
				tone: (e.pending_review || 0) > 0 ? "orange" : "green",
				href: "/app/lms-question?trivia_status=In%20Preparation",
				progress: readyPct,
			}),
			kpiCard({
				label: "Cursos & Quizzes LMS",
				value: `${courses.total || 0} Curso(s)`,
				detail: `${courses.published || 0} publicado(s) · ${courses.draft || 0} rascunho(s) · ${c.quizzes || 0} quiz(zes)`,
				tone: "purple",
				href: "/app/lms-course",
			}),
			kpiCard({
				label: "Base de Conhecimento",
				value: m.knowledge_pages || 0,
				detail: `${m.study_guides || 0} apostila(s) · ${m.published || 0} versão(ões) publicada(s)`,
				tone: "teal",
				href: "/app/trivia-knowledge-page",
			}),
			kpiCard({
				label: "Segundo Plano",
				value: activeCount ? `${activeCount} Ativo(s)` : "Livre",
				detail: `${w.running || 0} executando · ${w.queued || 0} na fila · ${w.failed_recent || 0} falha(s) recente(s)`,
				tone: w.failed_recent ? "red" : (activeCount ? "orange" : "green"),
				href: "/app/trivia-sync-run",
			}),
		].join(""));

		const workerMode = w.rq_worker_online
			? "Worker RQ dedicado online (fila long)"
			: "Modo thread local automático ativo (executa mesmo sem bench worker)";
		main.find("[data-worker-subtitle]").text(workerMode);

		renderRuns(w.recent_runs || []);

		const dist = q.distribution || {};
		main.find("[data-difficulty-subtitle]").text(
			q.enriched
				? `Média geral: ${q.average || 0} ★ em ${q.enriched} questão(ões) avaliada(s)`
				: "Nenhuma questão classificada pela Athena ainda"
		);
		main.find("[data-difficulty]").html(
			["1", "2", "3", "4", "5"].map((stars) => {
				const count = Number(dist[stars] || 0);
				const pct = q.enriched ? Math.round((count / q.enriched) * 100) : 0;
				return `
					<div class="trivia-diff-row">
						<div class="trivia-diff-label">
							<strong>${stars} ★</strong>
							<span class="text-muted small">${DIFF_LABELS[stars]}</span>
						</div>
						<div class="trivia-dashboard-bar"><i style="width:${pct}%"></i></div>
						<div class="trivia-diff-count"><strong>${count}</strong> <span class="text-muted small">(${pct}%)</span></div>
					</div>
				`;
			}).join("")
		);

		main.find("[data-health]").html(`
			<div class="trivia-health-list">
				<div class="trivia-health-item">
					<div>
						<strong>Catálogos Estruturados</strong>
						<div class="text-muted small">${esc(c.bancas || 0)} bancas · ${esc(c.orgaos || 0)} órgãos · ${esc(c.concursos || 0)} concursos · ${esc(c.flashcards || 0)} flashcards</div>
					</div>
					<a class="btn btn-xs btn-default" href="/app/concursos">Workspace</a>
				</div>
				<div class="trivia-health-item">
					<div>
						<strong>Ciclo de Materiais & Apostilas</strong>
						<div class="text-muted small">${esc(m.draft || 0)} rascunho(s) · ${esc(m.pending_approval || 0)} aguardando revisão · ${esc(m.stale || 0)} desatualizado(s)</div>
					</div>
					<a class="btn btn-xs btn-default" href="/app/trivia-study-guide-recipe">Apostilas</a>
				</div>
				<div class="trivia-health-item">
					<div>
						<strong>Sincronização QAPI</strong>
						<div class="text-muted small">
							${s.enabled ? "Agendamento ativo" : "Agendamento desativado"} · Orçamento ${esc(s.request_budget || 0)} / reserva ${esc(s.credit_reserve || 0)}
							${s.last_sync ? ` · Última: ${esc(formatTimestamp(s.last_sync))}` : ""}
						</div>
					</div>
					<span class="indicator-pill ${s.enabled ? "green" : "gray"}">${s.enabled ? "Ativo" : "Manual"}</span>
				</div>
			</div>
		`);

		const covRows = data.syllabus_coverage || [];
		if (!covRows.length) {
			main.find("[data-coverage-body]").html(`
				<div class="trivia-empty-inline">
					<span class="text-muted">Nenhum cargo de concurso vinculado ainda para acompanhamento de cobertura de edital.</span>
					<a class="btn btn-xs btn-default" href="/app/trivia-contest-position/new">+ Configurar Cargo</a>
				</div>
			`);
		} else {
			main.find("[data-coverage-body]").html(`
				<div class="trivia-dashboard-table-wrap">
					<table class="table trivia-dash-table">
						<thead>
							<tr>
								<th>Concurso</th>
								<th>Cargo</th>
								<th>No Banco</th>
								<th>Prontas / Elegíveis</th>
								<th>Em Preparação</th>
								<th>Curso LMS</th>
							</tr>
						</thead>
						<tbody>
							${covRows.map((row) => `
								<tr>
									<td>${esc(row.concurso || "—")}</td>
									<td><strong>${esc(row.cargo || row.concurso_cargo)}</strong></td>
									<td>${esc(row.questions || 0)}</td>
									<td><span class="text-success font-weight-bold">${esc(row.eligible || 0)}</span></td>
									<td>${esc(row.review?.Pending || 0)}</td>
									<td>${row.lms_course ? `<a href="/app/lms-course/${encodeURIComponent(row.lms_course)}">${esc(row.lms_course)}</a>` : `<span class="text-muted">—</span>`}</td>
								</tr>
							`).join("")}
						</tbody>
					</table>
				</div>
			`);
		}

		const endpointEntries = Object.entries(s.endpoint_metrics || {});
		const epWrap = main.find("[data-endpoints-details]");
		if (endpointEntries.length) {
			epWrap.show();
			main.find("[data-endpoints]").html(
				endpointEntries.map(([ep, val]) => `
					<tr>
						<td><code>${esc(ep)}</code></td>
						<td>${esc(val.received || 0)}</td>
						<td>${esc(val.created || 0)}</td>
						<td>${esc(val.updated || 0)}</td>
						<td>${esc(val.failed || 0)}</td>
						<td>${esc(val.utilization_percent || 0)}%</td>
					</tr>
				`).join("")
			);
		} else {
			epWrap.hide();
		}

		main.find("[data-updated]").text(`Atualizado em ${formatTimestamp(data.generated_at)}`);
	};

	const scheduleNext = (active) => {
		if (pollTimer) clearTimeout(pollTimer);
		pollTimer = setTimeout(load, active ? 5000 : 25000);
	};

	const load = () =>
		frappe.call("trivia_sync.dashboard.metrics").then(({ message }) => {
			const data = message || {};
			render(data);
			const active = ((data.workers?.running || 0) + (data.workers?.queued || 0)) > 0;
			scheduleNext(active);
		});

	main.on("click", "[data-filter]", (ev) => {
		const btn = $(ev.currentTarget);
		activeRunFilter = btn.attr("data-filter") || "all";
		main.find("[data-filter]").removeClass("is-active");
		btn.addClass("is-active");
		if (lastData) renderRuns(lastData.workers?.recent_runs || []);
	});

	main.on("click", "[data-resume-run]", (ev) => {
		ev.stopPropagation();
		const runName = ev.currentTarget.getAttribute("data-resume-run");
		if (!runName) return;
		frappe.call({
			method: "trivia_sync.api.resume_run",
			args: { run_name: runName },
			freeze: true,
			freeze_message: __("Retomando execução a partir do checkpoint salvo no banco..."),
		}).then(() => {
			frappe.show_alert({ message: __("Retomada iniciada! O trabalho salvo está sendo reaproveitado."), indicator: "green" });
			load();
		});
	});

	main.on("click", "[data-edit-blueprint]", (ev) => {
		ev.stopPropagation();
		const runName = ev.currentTarget.getAttribute("data-edit-blueprint");
		if (!runName) return;
		window.trivia_sync?.reopenCourseRunInBuilder?.(runName, load);
	});

	main.find('[data-action="create-course"]').on("click", () => {
		window.trivia_sync?.openAthenaCourseBuilder?.({ onCreated: load });
	});
	main.find('[data-action="import-exam"]').on("click", () => {
		window.trivia_sync?.openExamImporterDialog?.({ onImported: load });
	});
	main.find('[data-action="open-questions"]').on("click", () => {
		frappe.set_route("List", "LMS Question");
	});
	main.find('[data-action="refresh"]').on("click", load);

	load();
};
