frappe.pages["trivia-athena"].on_page_load = (wrapper) => {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Central Athena"), single_column: true });
	const main = page.main.addClass("trivia-athena");
	main.html(`
		<header class="trivia-athena-hero">
			<div>
				<h2>${__("Engenharia pedagógica")}</h2>
				<p>${__("Analise questões, prepare cursos e monte avaliações para concursos.")}</p>
				<p class="trivia-athena-state" data-state role="status">${__("Carregando configuração da Athena…")}</p>
				<a class="btn btn-default btn-sm" href="/app/trivia-sync-settings#athena_tab">${__("Configurações da Athena")}</a>
			</div>
		</header>
		<section class="trivia-athena-tools" aria-label="${__("Ferramentas da Athena")}">
			<article class="frappe-card trivia-athena-card">
				<h3>${__("Análise de questões")}</h3>
				<p>${__("Classifique a dificuldade, revise as explicações e extraia conceitos do banco de questões.")}</p>
				<div class="trivia-athena-actions">
					<button type="button" class="btn btn-primary btn-sm" data-batch disabled>${__("Analisar em lote")}</button>
					<a class="btn btn-default btn-sm" href="/app/lms-question">${__("Abrir banco de questões")}</a>
				</div>
			</article>
			<article class="frappe-card trivia-athena-card">
				<h3>${__("Cursos e avaliações")}</h3>
				<p>${__("Planeje uma ementa a partir de um tema ou questão-base. Para elaborar uma avaliação, abra um curso em rascunho.")}</p>
				<div class="trivia-athena-actions">
					<button type="button" class="btn btn-primary btn-sm" data-course disabled>${__("Criar curso")}</button>
					<a class="btn btn-default btn-sm" href="/app/lms-course?published=0">${__("Ver cursos em rascunho")}</a>
				</div>
			</article>
			<article class="frappe-card trivia-athena-card">
				<h3>${__("Editais e simulados")}</h3>
				<p>${__("Abra um cargo para analisar o edital, planejar trilhas, elaborar questões inéditas e montar simulados.")}</p>
				<div class="trivia-athena-actions">
					<a class="btn btn-default btn-sm" href="/app/trivia-contest-position">${__("Escolher cargo")}</a>
				</div>
			</article>
			<article class="frappe-card trivia-athena-card">
				<h3>${__("Conhecimento e apostilas")}</h3>
				<p>${__("Revise os conceitos extraídos das questões e organize os materiais por metodologia e profundidade.")}</p>
				<div class="trivia-athena-actions">
					<a class="btn btn-default btn-sm" href="/app/trivia-knowledge-page">${__("Páginas de conhecimento")}</a>
					<a class="btn btn-default btn-sm" href="/app/trivia-study-guide-recipe">${__("Apostilas")}</a>
				</div>
			</article>
		</section>
		<section class="frappe-card trivia-athena-card" aria-labelledby="trivia-athena-run-title">
			<div class="trivia-athena-run-heading">
				<h3 id="trivia-athena-run-title">${__("Execuções recentes")}</h3>
				<a class="btn btn-default btn-sm" href="/app/trivia-sync-run">${__("Histórico de execuções")}</a>
			</div>
			<p class="text-muted" data-run-message role="status">${__("Carregando execuções…")}</p>
			<div class="table-responsive" data-run-table hidden>
				<table class="table mb-0">
					<thead><tr><th scope="col">${__("Operação")}</th><th scope="col">${__("Status")}</th><th scope="col">${__("Início")}</th></tr></thead>
					<tbody data-runs></tbody>
				</table>
			</div>
		</section>
	`);

	const statuses = {
		Queued: [__("Na fila"), "blue"],
		Running: [__("Em andamento"), "orange"],
		Completed: [__("Concluída"), "green"],
		Partial: [__("Parcial"), "yellow"],
		Failed: [__("Falha"), "red"],
		Error: [__("Erro"), "red"],
		Blocked: [__("Bloqueada"), "red"],
	};
	const operations = {
		"Create LMS Course": __("Geração de curso"),
		"AI enrichment": __("Análise de questões"),
		"AI batch (full)": __("Lote · análise completa"),
		"AI batch (difficulty)": __("Lote · dificuldade"),
		"AI batch (explanations)": __("Lote · explicações"),
		"AI batch (knowledge)": __("Lote · conhecimento"),
	};
	let batchSize;
	let loading = false;
	const load = async () => {
		if (loading) return;
		loading = true;
		const state = main.find("[data-state]");
		const runMessage = main.find("[data-run-message]");
		const table = main.find("[data-run-table]");
		const actionButtons = main.find("[data-batch], [data-course]");
		table.attr("aria-busy", "true");
		try {
			const { message } = await frappe.call({
				method: "trivia_sync.trivia_sync.page.trivia_athena.trivia_athena.overview",
				type: "GET",
			});
			batchSize = message.batch_size;
			actionButtons.prop("disabled", !message.enabled);
			state.text([
				message.enabled ? __("Athena ativa") : __("Athena desativada nas configurações"),
				message.backend,
				message.research_enabled ? __("Pesquisa jurídica ativada") : __("Pesquisa jurídica desativada"),
			].join(" · "));
			const rows = main.find("[data-runs]").empty();
			for (const run of message.runs) {
				const [label, color] = statuses[run.status] || [run.status, "gray"];
				const row = $("<tr>").appendTo(rows);
				$("<a>", { href: `/app/trivia-sync-run/${encodeURIComponent(run.name)}` })
					.text(operations[run.operation] || run.operation || run.name).appendTo($("<td>").appendTo(row));
				$("<span>").addClass(`indicator-pill ${color}`).text(label).appendTo($("<td>").appendTo(row));
				$("<td>").text(run.started_at ? frappe.datetime.str_to_user(run.started_at) : "—").appendTo(row);
			}
			table.prop("hidden", !message.runs.length);
			runMessage.prop("hidden", Boolean(message.runs.length))
				.text(message.runs.length ? "" : __("Nenhuma execução da Athena registrada."));
		} catch {
			actionButtons.prop("disabled", true);
			state.text(__("Não foi possível carregar a configuração da Athena."));
			table.prop("hidden", true);
			runMessage.prop("hidden", false).text(__("Não foi possível carregar as execuções. Use Atualizar para tentar de novo."));
		} finally {
			table.attr("aria-busy", "false");
			loading = false;
		}
	};

	main.on("click", "[data-course]", () => window.trivia_sync.openAthenaCourseBuilder({ onCreated: load }));
	main.on("click", "[data-batch]", async () => {
		await frappe.require("/assets/trivia_sync/js/athena_batch.js");
		window.trivia_sync.openAthenaBatchDialog({ limit: batchSize, onQueued: load });
	});
	page.set_secondary_action(__("Atualizar"), load, "refresh");
	wrapper.refreshAthena = load;
};

frappe.pages["trivia-athena"].on_page_show = (wrapper) => wrapper.refreshAthena();
