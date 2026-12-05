(() => {
	const LETTERS = "ABCDEFGHIJ";
	const mathScriptUrl = "https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js";

	const svgIcon = (paths, extraClass = "") =>
		`<svg class="trivia-svg-icon ${extraClass}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths}</svg>`;

	const ICONS = {
		athenaOwl: svgIcon(
			`<path d="M5 4l3.5 3A7.5 7.5 0 0 1 12 6.2c1.25 0 2.45.28 3.5.8L19 4l-.8 4.4A7.2 7.2 0 0 1 19.5 12.5c0 4.2-3.2 7.5-7.5 7.5s-7.5-3.3-7.5-7.5c0-1.5.45-2.9 1.3-4.1L5 4z"/>
			<circle cx="9.2" cy="11.6" r="1.8"/>
			<circle cx="14.8" cy="11.6" r="1.8"/>
			<path d="M12 13.4l-1.1 1.6L12 16.5l1.1-1.5L12 13.4z"/>
			<path d="M8.5 19.2c1 .5 2.2.8 3.5.8s2.5-.3 3.5-.8"/>`,
			"trivia-icon-athena"
		),
		teacherPen: svgIcon(
			`<path d="M12 20h9"/>
			<path d="M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4 12.5-12.5z"/>`
		),
		debate: svgIcon(
			`<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
			<path d="M8 9h8"/>
			<path d="M8 13h5"/>`
		),
		star: svgIcon(
			`<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>`
		),
		listCheck: svgIcon(
			`<path d="M10 6h11"/>
			<path d="M10 12h11"/>
			<path d="M10 18h11"/>
			<path d="M3 6l1.5 1.5L7 5"/>
			<path d="M3 12l1.5 1.5L7 11"/>
			<path d="M3 18l1.5 1.5L7 17"/>`
		),
		bookOpen: svgIcon(
			`<path d="M2 4h6a4 4 0 0 1 4 4v12a3 3 0 0 0-3-3H2z"/>
			<path d="M22 4h-6a4 4 0 0 0-4 4v12a3 3 0 0 1 3-3h7z"/>`
		),
		graduationCap: svgIcon(
			`<path d="M22 10L12 5 2 10l10 5 10-5z"/>
			<path d="M6 12.5v4.5c0 1.7 2.7 3 6 3s6-1.3 6-3v-4.5"/>
			<path d="M22 10v6"/>`
		),
		tag: svgIcon(
			`<path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/>
			<circle cx="7" cy="7" r="1.2"/>`
		),
		wrench: svgIcon(
			`<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>`
		),
		keyCheck: svgIcon(
			`<circle cx="7.5" cy="15.5" r="4.5"/>
			<path d="M11 12l9-9"/>
			<path d="M18 5l2 2"/>
			<path d="M15 8l2 2"/>`
		),
		checkCircle: svgIcon(
			`<circle cx="12" cy="12" r="9"/>
			<path d="M8.5 12.5l2.3 2.3 4.7-5.3"/>`
		),
		edit: svgIcon(
			`<path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/>
			<path d="M18.5 2.5a2.12 2.12 0 1 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/>`
		),
		chevronDown: svgIcon(`<polyline points="6 9 12 15 18 9"/>`, "trivia-icon-chevron"),
		maximize: svgIcon(
			`<polyline points="15 3 21 3 21 9"/>
			<polyline points="9 21 3 21 3 15"/>
			<line x1="21" y1="3" x2="14" y2="10"/>
			<line x1="3" y1="21" x2="10" y2="14"/>`
		),
		minimize: svgIcon(
			`<polyline points="4 14 10 14 10 20"/>
			<polyline points="20 10 14 10 14 4"/>
			<line x1="14" y1="10" x2="21" y2="3"/>
			<line x1="3" y1="21" x2="10" y2="14"/>`
		),
		panelRight: svgIcon(
			`<rect x="3" y="3" width="18" height="18" rx="2"/>
			<line x1="15" y1="3" x2="15" y2="21"/>`
		),
		plusSquare: svgIcon(
			`<rect x="3" y="3" width="18" height="18" rx="2"/>
			<line x1="12" y1="8" x2="12" y2="16"/>
			<line x1="8" y1="12" x2="16" y2="12"/>`
		),
		bookmark: svgIcon(
			`<path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/>`
		),
		save: svgIcon(
			`<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/>
			<polyline points="17 21 17 13 7 13 7 21"/>
			<polyline points="7 3 7 8 15 8"/>`
		),
	};

	const CURRENCY_TEST_RE = /(?:US|U|R|C|A|NZ|HK|MX|AR|CL|CO|Cr|Cz|NCz)\$|\$(?=\s*\d)/;
	const CURRENCY_GLOBAL_RE = /((?:US|U|R|C|A|NZ|HK|MX|AR|CL|CO|Cr|Cz|NCz)\$|\$(?=\s*\d))/g;

	const protectCurrencySymbols = (el) => {
		if (!el || !document.createTreeWalker) return;
		const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, {
			acceptNode(node) {
				if (!node.nodeValue || !node.nodeValue.includes("$")) return NodeFilter.FILTER_REJECT;
				const parent = node.parentElement;
				if (!parent || parent.closest("script, style, textarea, pre, code, .trivia-no-math, mjx-container, [contenteditable='true']")) {
					return NodeFilter.FILTER_REJECT;
				}
				return CURRENCY_TEST_RE.test(node.nodeValue) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT;
			},
		});
		const textNodes = [];
		let cur;
		while ((cur = walker.nextNode())) textNodes.push(cur);
		textNodes.forEach((textNode) => {
			const text = textNode.nodeValue || "";
			const frag = document.createDocumentFragment();
			let last = 0;
			CURRENCY_GLOBAL_RE.lastIndex = 0;
			let match;
			while ((match = CURRENCY_GLOBAL_RE.exec(text)) !== null) {
				if (match.index > last) frag.appendChild(document.createTextNode(text.slice(last, match.index)));
				const span = document.createElement("span");
				span.className = "trivia-no-math";
				span.textContent = match[0];
				frag.appendChild(span);
				last = match.index + match[0].length;
			}
			if (last < text.length) frag.appendChild(document.createTextNode(text.slice(last)));
			textNode.parentNode?.replaceChild(frag, textNode);
		});
	};

	const ensureMathJax = () => {
		if (window.MathJax?.typesetPromise) return Promise.resolve(window.MathJax);
		window.MathJax = window.MathJax || {
			tex: {
				inlineMath: [["\\(", "\\)"], ["$", "$"]],
				displayMath: [["\\[", "\\]"], ["$$", "$$"]],
				processEscapes: true,
			},
			options: {
				ignoreHtmlClass: "trivia-no-math|tex2jax_ignore",
				skipHtmlTags: ["script", "noscript", "style", "textarea", "pre", "code"],
			},
		};
		return new Promise((resolve) => {
			if (document.querySelector(`script[src="${mathScriptUrl}"]`)) {
				const wait = setInterval(() => {
					if (window.MathJax?.typesetPromise) { clearInterval(wait); resolve(window.MathJax); }
				}, 100);
				return;
			}
			const script = document.createElement("script");
			script.src = mathScriptUrl;
			script.async = true;
			script.onload = () => resolve(window.MathJax);
			document.head.appendChild(script);
		});
	};

	const typesetSafe = (el) => {
		if (!el) return;
		protectCurrencySymbols(el);
		ensureMathJax().then((math) => math?.typesetPromise?.([el])).catch(() => {});
	};

	const safe = (value) => {
		const raw = String(value ?? "");
		return frappe.utils.sanitize_html ? frappe.utils.sanitize_html(raw) : raw;
	};
	const escapeAttr = (value) => frappe.utils.escape_html(String(value ?? ""));
	const stripEmbeds = (htmlStr) =>
		String(htmlStr ?? "")
			.replace(/<div class="trivia-deprecated-banner">[\s\S]*?<\/div>\s*/gi, "")
			.replace(/<div class="trivia-supporting-passage">[\s\S]*?<\/div>\s*<hr\s*\/?>\s*/gi, "")
			.replace(/<div class="trivia-knowledge-refs">[\s\S]*?<\/div>\s*$/gi, "")
			.trim();
	const stripDeepDive = (htmlStr) =>
		String(htmlStr ?? "")
			.replace(/\s*<details class="trivia-deep-dive">[\s\S]*?<\/details>\s*$/gi, "")
			.trim();
	const rich = (value) => {
		const raw = String(value ?? "").trim();
		if (!raw) return `<span class="text-muted">${__("Not provided")}</span>`;
		return safe(raw.includes("<") ? raw : raw.replace(/\r?\n/g, "<br>"));
	};

	const readOptions = (doc) => {
		const rows = [];
		for (let i = 1; i <= 10; i += 1) {
			const text = String(doc[`option_${i}`] || "").trim();
			if (!text) continue;
			rows.push({
				index: i,
				letter: LETTERS[i - 1],
				text,
				correct: Boolean(Number(doc[`is_correct_${i}`] || 0)),
				explanation: stripDeepDive(doc[`explanation_${i}`] || ""),
			});
		}
		return rows;
	};

	const TEACHER_TEMPLATES = [
		{
			id: "ponto-central",
			label: __("Ponto central"),
			html: "<h3>1. Ponto central</h3><p>Explique em 2–3 frases o núcleo cobrado pela questão e os dois filtros de leitura para resolver.</p>",
		},
		{
			id: "pegadinha",
			label: __("Pegadinha da banca"),
			html: "<h4>Pegadinha da banca</h4><ul><li><strong>O que a banca trocou:</strong> ...</li><li><strong>Como evitar:</strong> ...</li></ul>",
		},
		{
			id: "mapa-comparativo",
			label: __("Mapa comparativo (tabela)"),
			html: "<h4>Mapa comparativo</h4><table><thead><tr><th>Critério</th><th>Regra</th><th>Exceção</th></tr></thead><tbody><tr><td>...</td><td>...</td><td>...</td></tr></tbody></table>",
		},
		{
			id: "desafio-aluno",
			label: __("Desafio para o aluno (Athena)"),
			html: "<h4>Desafio de fixação</h4><p>Proponha uma pergunta rápida ou caso prático para o aluno responder abaixo e receber a correção da Athena.</p>",
		},
	];

	const TEACHER_CALLOUTS = [
		{
			id: "atencao",
			label: __("Atenção"),
			html: "<blockquote><p><strong>📌 Atenção:</strong> Destaque aqui um ponto crítico de prova.</p></blockquote><p><br></p>",
		},
		{
			id: "base-legal",
			label: __("Base legal"),
			html: "<blockquote><p><strong>⚖️ Base legal:</strong> Art. ... da Lei nº ...</p></blockquote><p><br></p>",
		},
		{
			id: "jurisprudencia",
			label: __("Jurisprudência"),
			html: "<blockquote><p><strong>🏛️ Jurisprudência:</strong> Entendimento consolidado do STF/STJ...</p></blockquote><p><br></p>",
		},
		{
			id: "dica",
			label: __("Dica de prova"),
			html: "<blockquote><p><strong>💡 Dica de prova:</strong> Atalho mental para identificar a resposta correta.</p></blockquote><p><br></p>",
		},
	];

	const countWordsAndReadTime = (html) => {
		const tmp = document.createElement("div");
		tmp.innerHTML = html || "";
		const text = (tmp.textContent || tmp.innerText || "").replace(/\s+/g, " ").trim();
		if (!text) return { words: 0, minutes: 0 };
		const words = text.split(" ").filter(Boolean).length;
		return { words, minutes: Math.max(1, Math.ceil(words / 180)) };
	};

	const insertTeacherSnippet = (frm, html) => {
		const field = frm.fields_dict.trivia_general_explanation;
		if (!field) return;
		const quill = field.quill;
		if (quill && quill.clipboard && typeof quill.clipboard.dangerouslyPasteHTML === "function") {
			quill.focus();
			const range = quill.getSelection(true);
			const index = range ? range.index : Math.max(0, quill.getLength() - 1);
			quill.clipboard.dangerouslyPasteHTML(index, html, "user");
			quill.setSelection(Math.min(quill.getLength() - 1, index + 1), 0, "silent");
			return;
		}
		const current = frm.doc.trivia_general_explanation || "";
		frm.set_value("trivia_general_explanation", `${current}${html}`);
	};

	const renderTeacherSidePane = (frm, sidePane) => {
		if (!sidePane || !sidePane.length) return;
		const d = frm.doc;
		const activeTab = sidePane.attr("data-active-tab") || "question";
		sidePane.find("[data-side-tab]").each((_, btn) => {
			const $btn = $(btn);
			$btn.toggleClass("is-active", $btn.attr("data-side-tab") === activeTab);
		});

		const body = sidePane.find(".trivia-teacher-side-body");
		if (activeTab === "preview") {
			const commentHtml = frm.doc.trivia_general_explanation || "";
			body.html(
				commentHtml
					? `<div class="trivia-teacher-preview-card">
						<div class="trivia-teacher-preview-badge">
							<span class="trivia-teacher-emblem">${ICONS.teacherPen}</span>
							<span>${__("Visão do Aluno · Comentário do Professor")}</span>
						</div>
						<div class="trivia-teacher-comment-surface trivia-rich-content">${rich(commentHtml)}</div>
					</div>`
					: `<div class="text-muted small p-3">${__("Escreva no editor ao lado para visualizar como o comentário aparecerá para o aluno.")}</div>`
			);
			typesetSafe(body[0]);
			return;
		}

		const optionItems = readOptions(d);
		const optionsHtml = optionItems.length
			? optionItems
				.map(
					(item) => `
					<div class="trivia-side-option ${item.correct ? "is-correct" : ""}">
						<div class="trivia-side-option-head">
							<span class="trivia-option-letter">${safe(item.letter)}</span>
							${item.correct ? `<span class="indicator-pill green">${__("Gabarito")}</span>` : ""}
						</div>
						<div class="trivia-rich-content">${rich(item.text)}</div>
					</div>`
				)
				.join("")
			: `<div class="text-muted small">${__("Sem alternativas cadastradas.")}</div>`;

		const cachedSupport = frm._trivia_supporting_text_cache;
		const supportHtml = d.trivia_texto_apoio
			? cachedSupport && cachedSupport.name === d.trivia_texto_apoio
				? `<div class="trivia-side-section">
					<div class="trivia-side-label">${__("Texto de apoio")}: ${safe(cachedSupport.titulo || cachedSupport.name)}</div>
					<div class="trivia-side-surface trivia-rich-content">${rich(cachedSupport.conteudo)}</div>
				</div>`
				: `<div class="trivia-side-section" data-side-support>
					<div class="trivia-side-label">${__("Texto de apoio")}</div>
					<div class="text-muted small">${__("Carregando...")}</div>
				</div>`
			: "";

		body.html(`
			<div class="trivia-side-section">
				<div class="trivia-side-label">${__("Enunciado")}</div>
				<div class="trivia-side-surface trivia-rich-content">${d.question ? rich(d.question) : `<span class="text-muted">${__("Sem enunciado.")}</span>`}</div>
			</div>
			${supportHtml}
			<div class="trivia-side-section">
				<div class="trivia-side-label">${__("Alternativas")}</div>
				<div class="trivia-side-options">${optionsHtml}</div>
			</div>
		`);
		typesetSafe(body[0]);

		if (d.trivia_texto_apoio && (!cachedSupport || cachedSupport.name !== d.trivia_texto_apoio)) {
			frappe.call({
				method: "trivia_sync.api.supporting_text_preview",
				args: { name: d.trivia_texto_apoio },
			}).then(({ message }) => {
				if (message) {
					frm._trivia_supporting_text_cache = { name: d.trivia_texto_apoio, ...message };
					if (sidePane.is(":visible") && sidePane.attr("data-active-tab") === "question") {
						renderTeacherSidePane(frm, sidePane);
					}
				}
			});
		}
	};

	const setupTeacherCommentEditor = (frm) => {
		const field = frm.fields_dict.trivia_general_explanation;
		const teacherWrapper = field?.$wrapper;
		if (!teacherWrapper || !teacherWrapper.length) return;

		const inputWrapper = teacherWrapper.find(".control-input-wrapper").first();
		const controlInput = inputWrapper.find(".control-input").first();
		if (!inputWrapper.length || !controlInput.length) return;

		teacherWrapper.addClass("trivia-teacher-fullview-host");

		if (!inputWrapper.find(".trivia-teacher-workspace").length) {
			const workspace = $(`<div class="trivia-teacher-workspace"></div>`);
			const editorPane = $(`<div class="trivia-teacher-editor-pane"></div>`);
			const sidePane = $(`
				<aside class="trivia-teacher-side-pane" data-active-tab="question">
					<div class="trivia-teacher-side-tabs">
						<button type="button" class="trivia-side-tab is-active" data-side-tab="question">${__("Questão")}</button>
						<button type="button" class="trivia-side-tab" data-side-tab="preview">${__("Preview do Aluno")}</button>
					</div>
					<div class="trivia-teacher-side-body"></div>
				</aside>
			`);
			controlInput.after(workspace);
			editorPane.append(controlInput);
			workspace.append(editorPane, sidePane);
		}

		if (!inputWrapper.find(".trivia-teacher-toolbar").length) {
			const templateItems = TEACHER_TEMPLATES.map(
				(t) => `<a class="dropdown-item" href="#" data-insert-template="${t.id}">${safe(t.label)}</a>`
			).join("");
			const calloutItems = TEACHER_CALLOUTS.map(
				(c) => `<a class="dropdown-item" href="#" data-insert-callout="${c.id}">${safe(c.label)}</a>`
			).join("");

			const toolbar = $(`
				<div class="trivia-teacher-toolbar">
					<div class="trivia-teacher-toolbar-left">
						<span class="trivia-teacher-fullview-title">
							<span class="trivia-teacher-emblem">${ICONS.teacherPen}</span>
							<span>${__("Comentário do Professor")}</span>
							<span class="text-muted small trivia-teacher-qcode" data-teacher-qcode></span>
						</span>
						<div class="btn-group">
							<button type="button" class="btn btn-default btn-xs trivia-icon-btn" data-toggle="dropdown" aria-haspopup="true" aria-expanded="false">
								${ICONS.plusSquare}<span>${__("Inserir bloco")}</span>${ICONS.chevronDown}
							</button>
							<div class="dropdown-menu">${templateItems}</div>
						</div>
						<div class="btn-group">
							<button type="button" class="btn btn-default btn-xs trivia-icon-btn" data-toggle="dropdown" aria-haspopup="true" aria-expanded="false">
								${ICONS.bookmark}<span>${__("Callout")}</span>${ICONS.chevronDown}
							</button>
							<div class="dropdown-menu">${calloutItems}</div>
						</div>
						<span class="trivia-teacher-wordcount text-muted small" data-teacher-wordcount></span>
					</div>
					<div class="trivia-teacher-toolbar-right">
						<button type="button" class="btn btn-default btn-xs trivia-icon-btn trivia-only-fullview" data-action="toggle-side-pane" title="${__("Alternar painel de apoio")}">
							${ICONS.panelRight}<span>${__("Painel")}</span>
						</button>
						<button type="button" class="btn btn-primary btn-xs trivia-icon-btn trivia-only-fullview" data-action="save-fullview" title="${__("Salvar (Ctrl+S)")}">
							${ICONS.save}<span>${__("Salvar")}</span>
						</button>
						<button type="button" class="btn btn-default btn-xs trivia-icon-btn" data-action="toggle-fullview">
							<span class="trivia-fullview-enter">${ICONS.maximize}</span>
							<span class="trivia-fullview-exit">${ICONS.minimize}</span>
							<span data-fullview-label>${__("Tela cheia")}</span>
						</button>
					</div>
				</div>
			`);
			inputWrapper.prepend(toolbar);
		}

		const updateWordCount = () => {
			const html = field.quill ? field.quill.root.innerHTML : frm.doc.trivia_general_explanation || "";
			const { words, minutes } = countWordsAndReadTime(html);
			const label = words
				? `${words} ${words === 1 ? __("palavra") : __("palavras")} · ~${minutes} min`
				: __("0 palavras");
			teacherWrapper.find("[data-teacher-wordcount]").text(label);
		};

		const setFullView = (enabled) => {
			const isOn = Boolean(enabled);
			teacherWrapper.toggleClass("is-fullview", isOn);
			$("body").toggleClass("trivia-teacher-fullview-open", isOn);
			teacherWrapper.find("[data-fullview-label]").text(isOn ? __("Sair (Esc)") : __("Tela cheia"));
			if (isOn) {
				teacherWrapper.find("[data-teacher-qcode]").text(frm.doc.trivia_qcode || frm.doc.name || "");
				renderTeacherSidePane(frm, teacherWrapper.find(".trivia-teacher-side-pane"));
				if (field.quill) field.quill.focus();
			}
		};

		teacherWrapper.find("[data-teacher-qcode]").text(frm.doc.trivia_qcode || frm.doc.name || "");
		updateWordCount();
		if (teacherWrapper.hasClass("is-fullview")) {
			renderTeacherSidePane(frm, teacherWrapper.find(".trivia-teacher-side-pane"));
		}

		if (teacherWrapper.data("triviaTeacherBound")) return;
		teacherWrapper.data("triviaTeacherBound", true);

		let previewTimer = null;
		const scheduleRefresh = () => {
			updateWordCount();
			if (!teacherWrapper.hasClass("is-fullview")) return;
			const sidePane = teacherWrapper.find(".trivia-teacher-side-pane");
			if (sidePane.attr("data-active-tab") !== "preview") return;
			clearTimeout(previewTimer);
			previewTimer = setTimeout(() => {
				if (field.quill) {
					frm.doc.trivia_general_explanation = field.quill.root.innerHTML;
				}
				renderTeacherSidePane(frm, sidePane);
			}, 180);
		};

		teacherWrapper.on("input keyup", ".ql-editor", scheduleRefresh);

		teacherWrapper.on("click", "[data-action='toggle-fullview']", (e) => {
			e.preventDefault();
			setFullView(!teacherWrapper.hasClass("is-fullview"));
		});

		teacherWrapper.on("click", "[data-action='toggle-side-pane']", (e) => {
			e.preventDefault();
			teacherWrapper.find(".trivia-teacher-workspace").toggleClass("is-side-hidden");
		});

		teacherWrapper.on("click", "[data-action='save-fullview']", (e) => {
			e.preventDefault();
			if (field.quill && typeof field.parse === "function") {
				frm.set_value("trivia_general_explanation", field.quill.root.innerHTML);
			}
			frm.save();
		});

		teacherWrapper.on("click", "[data-side-tab]", (e) => {
			e.preventDefault();
			const tab = $(e.currentTarget).attr("data-side-tab");
			const sidePane = teacherWrapper.find(".trivia-teacher-side-pane");
			sidePane.attr("data-active-tab", tab);
			if (field.quill && tab === "preview") {
				frm.doc.trivia_general_explanation = field.quill.root.innerHTML;
			}
			renderTeacherSidePane(frm, sidePane);
		});

		teacherWrapper.on("click", "[data-insert-template]", (e) => {
			e.preventDefault();
			const id = $(e.currentTarget).attr("data-insert-template");
			const item = TEACHER_TEMPLATES.find((t) => t.id === id);
			if (item) {
				insertTeacherSnippet(frm, item.html);
				scheduleRefresh();
			}
		});

		teacherWrapper.on("click", "[data-insert-callout]", (e) => {
			e.preventDefault();
			const id = $(e.currentTarget).attr("data-insert-callout");
			const item = TEACHER_CALLOUTS.find((c) => c.id === id);
			if (item) {
				insertTeacherSnippet(frm, item.html);
				scheduleRefresh();
			}
		});

		const ns = `.triviaTeacher_${frm.doctype}_${frm.docname || "new"}`;
		$(document).off(`keydown${ns}`).on(`keydown${ns}`, (e) => {
			if (!teacherWrapper.hasClass("is-fullview") || !teacherWrapper.is(":visible")) return;
			if (e.key === "Escape") {
				if ($(".modal.show, .modal.in").length) return;
				e.preventDefault();
				setFullView(false);
				return;
			}
			if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
				e.preventDefault();
				if (field.quill) {
					frm.set_value("trivia_general_explanation", field.quill.root.innerHTML);
				}
				frm.save();
			}
		});
	};

	const styleCommentSections = (frm) => {
		const teacherWrapper = frm.fields_dict.trivia_general_explanation?.$wrapper;
		if (teacherWrapper) {
			teacherWrapper.closest(".form-section").addClass("trivia-teacher-section-card");
			setupTeacherCommentEditor(frm);
		}
		const aiWrapper = frm.fields_dict.trivia_ai_comment?.$wrapper;
		if (aiWrapper) {
			aiWrapper.closest(".form-section").addClass("trivia-ai-section-card");
		}
	};

	const renderCockpit = (frm) => {
		styleCommentSections(frm);
		const field = frm.fields_dict.question?.$wrapper;
		if (!field) return;
		let root = frm.$wrapper.find(".trivia-question-cockpit");
		if (!root.length) {
			root = $("<section class='trivia-question-cockpit frappe-card'></section>");
			field.after(root);
		}
		const d = frm.doc;
		if (d.type && d.type !== "Choices") {
			root.empty().hide();
			return;
		}
		root.show();

		const optionItems = readOptions(d);
		const missingLetters = optionItems.filter((item) => !item.explanation).map((item) => item.letter);
		const explainedCount = optionItems.length - missingLetters.length;

		const optionRows = optionItems.map((item) => {
			const hasText = Boolean(item.explanation);
			const label = item.correct
				? __("Why this answer is correct")
				: __("Why this alternative is wrong (do not reveal the correct answer)");
			const placeholder = item.correct
				? __("Explain why this alternative satisfies the question...")
				: __("Explain the flaw in this alternative without giving away the answer key...");
			return `
				<div class="trivia-option-card ${item.correct ? "is-correct" : ""} ${hasText ? "" : "is-missing-explanation"}" data-option-card="${item.index}">
					<div class="trivia-option-top">
						<span class="trivia-option-letter">${safe(item.letter)}</span>
						<div class="trivia-option-content">${rich(item.text)}</div>
						<div class="trivia-option-badges">
							${item.correct ? `<span class="indicator-pill green">${__("Answer key")}</span>` : ""}
							<span class="indicator-pill ${hasText ? "green" : "orange"}" data-option-pill="${item.index}">${hasText ? __("Explained") : __("Explanation missing")}</span>
						</div>
					</div>
					<div class="trivia-option-explanation-wrap" style="display:block;width:100%;">
						<div class="trivia-option-explanation-label">${label}</div>
						<textarea
							rows="2"
							class="form-control trivia-option-explanation-input"
							style="display:block;width:100%;"
							data-explanation-index="${item.index}"
							data-explanation-letter="${escapeAttr(item.letter)}"
							placeholder="${escapeAttr(placeholder)}"
						>${escapeAttr(item.explanation)}</textarea>
					</div>
				</div>`;
		}).join("") || `<p class="text-muted">${__("Fill Option 1, Option 2... below to preview and explain alternatives.")}</p>`;

		const toStars = (value) => {
			const n = Number(value || 0);
			if (n <= 0) return 0;
			return n <= 1 ? Math.round(n * 5) : Math.min(5, Math.round(n));
		};
		const starValue = toStars(d.trivia_editorial_difficulty || d.trivia_ai_difficulty_stars || 0);
		const stars = "★".repeat(Math.max(0, Math.min(5, starValue))) + "☆".repeat(Math.max(0, 5 - starValue));

		let aiTopics = [];
		try {
			const parsedTopics = typeof d.trivia_ai_topics === "string" ? JSON.parse(d.trivia_ai_topics || "[]") : d.trivia_ai_topics || [];
			if (Array.isArray(parsedTopics)) aiTopics = parsedTopics.filter(Boolean);
		} catch (error) {
			aiTopics = [];
		}

		const hasAiEnrichment = Boolean(
			d.trivia_ai_enriched_at ||
			d.trivia_ai_difficulty_stars ||
			d.trivia_ai_learning_objective ||
			d.trivia_ai_difficulty_reason ||
			d.trivia_ai_comment
		);
		const aiCommentHtml = d.trivia_ai_comment
			? `<div class="trivia-ai-comment-block">
				<div class="trivia-ai-comment-label">${__("Comentário da Athena")}</div>
				<div class="trivia-ai-comment-surface trivia-rich-content">${rich(d.trivia_ai_comment)}</div>
			</div>`
			: "";
		const aiSummaryHtml = hasAiEnrichment
			? `<div class="trivia-cockpit-block trivia-ai-block">
				<div class="trivia-cockpit-block-head">
					<h4 class="trivia-heading-with-icon"><span class="trivia-athena-emblem">${ICONS.athenaOwl}</span><span>${__("Análise pedagógica da Athena")}</span></h4>
					<div class="trivia-cockpit-actions-group">
						<span class="indicator-pill blue">${__("Athena")}</span>
						<span class="text-muted small">${safe(d.trivia_ai_model || "")}${d.trivia_ai_difficulty_label ? ` · ${safe(d.trivia_ai_difficulty_label)}` : ""}</span>
					</div>
				</div>
				<div class="trivia-question-surface trivia-ai-summary">
					${d.trivia_ai_learning_objective ? `<div class="trivia-ai-row"><strong>${__("Objetivo de aprendizagem")}:</strong> ${safe(d.trivia_ai_learning_objective)}</div>` : ""}
					${d.trivia_ai_difficulty_reason ? `<div class="trivia-ai-row"><strong>${__("Justificativa da dificuldade")}:</strong> ${safe(d.trivia_ai_difficulty_reason)}</div>` : ""}
					${aiCommentHtml}
					${aiTopics.length ? `<div class="trivia-ai-topics">${aiTopics.map((topic) => `<span class="trivia-ai-topic-tag">${safe(topic)}</span>`).join("")}</div>` : ""}
				</div>
			</div>`
			: "";
		const teacherCommentHtml = d.trivia_general_explanation
			? `<div class="trivia-cockpit-block trivia-teacher-comment-block">
				<div class="trivia-cockpit-block-head">
					<h4 class="trivia-heading-with-icon"><span class="trivia-teacher-emblem">${ICONS.teacherPen}</span><span>${__("Comentário do Professor")}</span></h4>
					<span class="indicator-pill green">${__("Exclusivo do Professor · Isolado da Athena")}</span>
				</div>
				<div class="trivia-question-surface trivia-teacher-comment-surface trivia-rich-content">${rich(d.trivia_general_explanation)}</div>
			</div>`
			: "";

		const status = d.trivia_status || "In Preparation";
		const statusColor = status === "Ready" ? "green" : "orange";
		const coveragePillColor = optionItems.length >= 2 && !missingLetters.length ? "green" : "orange";
		const coverageLabel = optionItems.length
			? (missingLetters.length
				? __("{0}/{1} explanations · missing: {2}", [explainedCount, optionItems.length, missingLetters.join(", ")])
				: __("{0}/{1} explanations complete", [explainedCount, optionItems.length]))
			: __("No alternatives");

		const deprecatedBannerHtml = d.trivia_deprecated
			? `<div class="trivia-deprecated-banner">
				<strong>${__("Questão depreciada · estudo opcional (não obrigatória)")}</strong>
				${d.trivia_deprecated_law && d.trivia_replacement_law
					? `<span>${__("Baseada em")} <em>${safe(d.trivia_deprecated_law)}</em> → ${__("substituída por")} <em>${safe(d.trivia_replacement_law)}</em>.</span>`
					: (d.trivia_deprecated_law ? `<span>${__("Norma revogada")}: <em>${safe(d.trivia_deprecated_law)}</em>.</span>` : "")}
				${d.trivia_deprecation_note ? `<span>${safe(d.trivia_deprecation_note)}</span>` : ""}
			</div>`
			: "";

		root.html(`
			<div class="trivia-cockpit-header">
				<div>
					<div class="text-muted small">${__("LMS QUESTION COCKPIT")}</div>
					<h3>${safe(d.trivia_qcode || d.name || __("New Question"))}</h3>
				</div>
				<div class="trivia-cockpit-status">
					<span class="indicator-pill ${statusColor}">${safe(status)}</span>
					${d.trivia_deprecated ? `<span class="indicator-pill orange">${__("Depreciada · Estudo opcional")}</span>` : ""}
					${d.trivia_answer_key_pending ? `<span class="indicator-pill orange">${__("Answer key pending")}</span>` : ""}
					<span class="indicator-pill ${coveragePillColor}" data-coverage-pill>${safe(coverageLabel)}</span>
				</div>
			</div>
			${deprecatedBannerHtml}
			<div class="trivia-cockpit-meta">
				<span>${safe(d.trivia_banca || "—")}</span>
				<span>${safe(d.trivia_materia || "—")}</span>
				<span>${safe(d.trivia_assunto || "—")}</span>
				<span>${safe(d.trivia_ano || "—")}</span>
				<span>${optionItems.length} ${__("alternatives")}</span>
				<span class="trivia-stars">${stars}</span>
			</div>
			<div class="trivia-cockpit-block" data-supporting-text-block>
				<div class="trivia-cockpit-block-head">
					<h4>${__("Supporting text")}</h4>
					<div class="trivia-cockpit-actions-group">
						${d.trivia_texto_apoio
							? `<a class="btn btn-xs btn-default" data-action="supporting-text">${__("Open / edit")}</a>`
							: (!frm.is_new() ? `<button class="btn btn-xs btn-default" data-action="create-supporting-text">${__("+ Create & link supporting text")}</button>` : "")}
					</div>
				</div>
				<div class="trivia-question-surface trivia-supporting-text-body" data-supporting-text-body>
					${d.trivia_texto_apoio
						? `<span class="text-muted">${__("Loading supporting text")} (${safe(d.trivia_texto_apoio)})...</span>`
						: `<span class="text-muted">${__("No supporting text linked. Select one in the Supporting text field or create a new reusable passage.")}</span>`}
				</div>
			</div>
			<div class="trivia-cockpit-block">
				<div class="trivia-cockpit-block-head"><h4>${__("Question preview")}</h4></div>
				<div class="trivia-question-surface trivia-rich-content">${rich(stripEmbeds(d.question))}</div>
			</div>
			<div class="trivia-cockpit-block">
				<div class="trivia-cockpit-block-head">
					<h4>${__("Alternatives & per-option explanations")}</h4>
					<span class="text-muted small">${__("Supports 2 to 10 options. Wrong options explain the error without revealing the answer key.")}</span>
				</div>
				<div class="trivia-options-list">${optionRows}</div>
			</div>
			${aiSummaryHtml}
			<div class="trivia-cockpit-block" data-knowledge-block style="display:none;">
				<div class="trivia-cockpit-block-head">
					<h4>${__("Linked knowledge pages (concepts & sub-concepts)")}</h4>
					<span class="text-muted small">${__("Click to open the concept page in Desk")}</span>
				</div>
				<div class="trivia-ai-topics" data-knowledge-chips></div>
			</div>
			${teacherCommentHtml}
			<div class="trivia-cockpit-actions">
				<div class="trivia-cockpit-actions-group" data-tools></div>
				<div class="trivia-cockpit-actions-group" data-actions></div>
			</div>`);

		root.find("[data-explanation-index]").on("input change", (ev) => {
			const el = ev.currentTarget;
			const idx = Number(el.getAttribute("data-explanation-index"));
			const val = (el.value || "").trim();
			frm._trivia_syncing_explanations = true;
			frm.set_value(`explanation_${idx}`, val);
			frm._trivia_syncing_explanations = false;

			const card = root.find(`[data-option-card="${idx}"]`);
			const pill = root.find(`[data-option-pill="${idx}"]`);
			card.toggleClass("is-missing-explanation", !val);
			pill.toggleClass("green", Boolean(val)).toggleClass("orange", !val).text(val ? __("Explained") : __("Explanation missing"));

			const stillMissing = [];
			root.find("[data-explanation-index]").each((_, node) => {
				if (!(node.value || "").trim()) stillMissing.push(node.getAttribute("data-explanation-letter"));
			});
			const done = optionItems.length - stillMissing.length;
			root.find("[data-coverage-pill]")
				.toggleClass("green", optionItems.length >= 2 && !stillMissing.length)
				.toggleClass("orange", stillMissing.length > 0)
				.text(
					stillMissing.length
						? __("{0}/{1} explanations · missing: {2}", [done, optionItems.length, stillMissing.join(", ")])
						: __("{0}/{1} explanations complete", [done, optionItems.length])
				);
		});

		const tools = root.find("[data-tools]");
		const actions = root.find("[data-actions]");
		const call = (method, args, message) =>
			frappe.call({ method, args, freeze: true, freeze_message: __("Processing...") }).then(({ message: result }) => {
				if (result?.grounded_review) {
					showGroundedReview(result);
					return;
				}
				const limitation = result?.evidence_limitations;
				frappe.show_alert({ message: limitation ? safe(limitation) : message, indicator: limitation ? "orange" : "green" });
				frm.reload_doc();
			});

		if (!frm.is_new()) {
			tools.append(
				`<button type="button" class="btn btn-primary btn-sm trivia-icon-btn" data-cockpit="enrich-all" title="${escapeAttr(__("Executa dificuldade, tópicos, explicações, comentário e conhecimento com a Athena"))}">${ICONS.athenaOwl}<span>${__("Athena · Analisar tudo")}</span></button>`
				+ `<span class="small text-muted ml-2" data-athena-live-status style="display:none;"></span>`
				+ `<button type="button" class="btn btn-default btn-sm" data-cockpit="grounded-review" style="display:none;">${__("Ver revisão jurídica")}</button>`
			);
			tools.append(
				`<button type="button" class="btn btn-default btn-sm trivia-icon-btn" data-cockpit="review-debate" title="${escapeAttr(__("Contestar gabarito ou explicações em debate com a Athena"))}">${ICONS.debate}<span>${__("Réplica")}</span></button>`
			);

			const menuItems = [
				`<li><a class="dropdown-item trivia-menu-item" href="#" data-cockpit="build-course">${ICONS.graduationCap}<span>${__("Criar curso a partir desta questão")}</span></a></li>`,
				`<li class="dropdown-divider"></li>`,
				`<li><a class="dropdown-item trivia-menu-item" href="#" data-cockpit="classify-difficulty">${ICONS.star}<span>${__("Classificar dificuldade")}</span></a></li>`,
				`<li><a class="dropdown-item trivia-menu-item" href="#" data-cockpit="draft-explanations">${ICONS.listCheck}<span>${__("Explicar alternativas")}</span></a></li>`,
				`<li><a class="dropdown-item trivia-menu-item" href="#" data-cockpit="extract-knowledge">${ICONS.bookOpen}<span>${__("Extrair conhecimento")}</span></a></li>`,
			];
			if (aiTopics.length) {
				menuItems.push(`<li><a class="dropdown-item trivia-menu-item" href="#" data-cockpit="apply-topics">${ICONS.tag}<span>${__("Aplicar tópicos sugeridos")}</span></a></li>`);
			}
			if (d.trivia_raw_payload) {
				menuItems.push(`<li class="dropdown-divider"></li>`);
				menuItems.push(`<li><a class="dropdown-item trivia-menu-item" href="#" data-cockpit="reformat">${ICONS.wrench}<span>${__("Reparar formatação QAPI")}</span></a></li>`);
			}

			tools.append(`
				<div class="btn-group trivia-athena-dropdown">
					<button type="button" class="btn btn-default btn-sm trivia-icon-btn" data-toggle="dropdown" aria-haspopup="true" aria-expanded="false">
						<span>${__("Mais ações da Athena")}</span>
						${ICONS.chevronDown}
					</button>
					<ul class="dropdown-menu trivia-athena-menu">${menuItems.join("")}</ul>
				</div>
			`);

			if (d.trivia_answer_key_pending) {
				actions.append(
					`<button type="button" class="btn btn-default btn-sm trivia-icon-btn" data-cockpit="confirm-key">${ICONS.keyCheck}<span>${__("Confirmar gabarito")}</span></button>`
				);
			}
			if (status !== "Ready") {
				actions.append(
					`<button type="button" class="btn btn-primary btn-sm trivia-icon-btn" data-cockpit="mark-ready">${ICONS.checkCircle}<span>${__("Marcar como Pronta")}</span></button>`
				);
			} else {
				actions.append(
					`<button type="button" class="btn btn-default btn-sm trivia-icon-btn" data-cockpit="mark-prep">${ICONS.edit}<span>${__("Em preparação")}</span></button>`
				);
			}

			frappe.call({
				method: "trivia_sync.api.question_knowledge_pages",
				args: { question_name: d.name },
			}).then(({ message }) => {
				const pages = message || [];
				if (!pages.length) return;
				const block = root.find("[data-knowledge-block]").show();
				block.find("[data-knowledge-chips]").html(
					pages.map((p) => {
						const pillColor = p.status === "Published" ? "green" : p.status === "Archived" ? "red" : "orange";
						return `<a class="trivia-knowledge-chip" href="/app/trivia-knowledge-page/${encodeURIComponent(p.name)}" title="${escapeAttr(p.summary || p.title)}">
							<span>${safe(p.title)}</span>
							<span class="indicator-pill ${pillColor}">${safe(p.status)}</span>
						</a>`;
					}).join("")
				);
			});
		}

		const renderAthenaReview = (message, isDebate) => {
			const outcome = message.review_outcome || (message.agrees_with_reviewer ? "accepted" : "not_accepted");
			const outcomeLabels = {
				accepted: __("Argumento aceito"),
				review_ready: __("Proposta jurídica pronta"),
				partially_accepted: __("Argumento parcialmente aceito"),
				not_accepted: __("Argumento não aceito"),
				needs_evidence: __("Evidências insuficientes"),
			};
			const verdictColor = ["accepted", "review_ready"].includes(outcome) ? "green" : "orange";
			const verdictLabel = outcomeLabels[outcome] || __("Revisão concluída");
			const recommendedOptions = message.recommended_correct_options || [];
			const canApply = message.grounded_review
				? Boolean(message.proposal_id)
				: outcome !== "needs_evidence" && recommendedOptions.length > 0;
			const currentOptions = message.current_correct_options || [];
			const title = isDebate ? __("Tréplica da Athena") : __("Revisão jurídica da Athena");
			const dates = (message.reference_dates || []).filter(Boolean);
			const judgments = (message.assertion_judgments || []).map((item) =>
				`<li>${safe(item.item)} · ${item.verdict === "true" ? __("Verdadeira") : __("Falsa")} · ${safe(item.source_ids?.join(", "))}${item.justification ? `<div>${safe(item.justification)}</div>` : ""}</li>`
			).join("");
			const citations = (message.evidence || []).map((source) => {
				const heading = safe([source.id, source.title, source.locator].filter(Boolean).join(" · "));
				const link = typeof source.url === "string" && source.url.startsWith("https://")
					? `<a href="${escapeAttr(source.url)}" target="_blank" rel="noopener noreferrer">${__("Abrir publicação oficial")}</a>`
					: "";
				return `<details class="mb-2"><summary>${heading}</summary>
					<p class="text-muted mb-1">${safe([source.jurisdiction, source.reference_date, source.edition].filter(Boolean).join(" · "))}</p>
					<p style="white-space:pre-wrap;">${safe(source.text)}</p>${link}
				</details>`;
			}).join("");
			const concepts = (message.knowledge_concepts || []).map((concept) =>
				`<details class="mb-2"><summary>${safe(concept.title)}</summary>
					<p>${safe(concept.summary)}</p><p style="white-space:pre-wrap;">${safe(concept.explanation)}</p>
				</details>`
			).join("");
			const claims = (message.legal_claims || []).map((claim) => (
				`<li class="mb-1">${safe(claim.claim)} · ${safe(claim.source_id)}<blockquote class="mb-1">${safe(claim.quote)}</blockquote></li>`
			)).join("");
			const expRows = Object.entries(message.option_explanations || {})
				.map(([letter, text]) => {
			const isCorr = recommendedOptions.includes(letter);
			return `<li class="mb-1"><strong>${safe(letter)}</strong> ${isCorr ? `<span class="indicator-pill green">${__("Correta")}</span>` : ""}: ${safe(text)}</li>`;
				})
				.join("");
			return `
				<div class="frappe-card p-3 mt-2">
			<div class="d-flex justify-content-between align-items-center mb-2">
				<strong class="trivia-heading-with-icon"><span class="trivia-athena-emblem">${ICONS.athenaOwl}</span><span>${title} (${safe(message.model || "")})</span></strong>
				<span class="indicator-pill ${verdictColor}">${verdictLabel}</span>
			</div>
			<div class="mb-3" style="white-space:pre-wrap;">${safe(message.ai_reply)}</div>
			<div class="mb-2">
				<div class="mb-1"><strong>${__("Gabarito atual")}:</strong> ${safe(currentOptions.join(", ") || __("Pendente"))}</div>
						<strong>${__("Gabarito recomendado")}:</strong>
				${canApply ? `<span class="indicator-pill blue">${safe(recommendedOptions.join(", "))}</span>` : `<span class="indicator-pill orange">${__("Não recomendado — requer evidências adicionais")}</span>`}
				${message.difficulty_stars ? `<span class="text-muted small ml-2">${safe(message.difficulty_label)} (${message.difficulty_stars}★)</span>` : ""}
			</div>
			<div class="mb-2"><strong>${__("Base de evidências")}:</strong> ${safe(message.evidence_summary || __("Não informada"))}</div>
			<div class="mb-3"><strong>${__("Limitações / evidências faltantes")}:</strong> ${safe(message.evidence_limitations || __("Não informadas"))}</div>
					${message.is_specific_only ? `<p><strong>${__("Questão específica de órgão ou cargo")}</strong> ${safe(message.specific_reason)}</p>` : ""}
					${message.learning_objective ? `<p><strong>${__("Objetivo de aprendizagem")}:</strong> ${safe(message.learning_objective)}</p>` : ""}
					${message.topics?.length ? `<p><strong>${__("Tópicos")}:</strong> ${safe(message.topics.join(", "))}</p>` : ""}
					${concepts ? `<div class="mb-3"><strong>${__("Conceitos propostos")}</strong>${concepts}</div>` : ""}
					${message.knowledge_limitation ? `<p>${safe(message.knowledge_limitation)}</p>` : ""}
					${dates.length ? `<p><strong>${__("Datas de referência")}:</strong> ${safe(dates.join(" · "))}</p>` : ""}
					${judgments ? `<div><strong>${__("Julgamento individual")}</strong><ul class="mt-1 pl-3">${judgments}</ul></div>` : ""}
					${citations ? `<div class="mb-3"><strong>${__("Fontes oficiais e trechos")}</strong>${citations}</div>` : ""}
					${claims ? `<details class="mb-3"><summary>${__("Afirmações verificadas e citações")}</summary><ul class="mt-1 pl-3">${claims}</ul></details>` : ""}
					${expRows ? `<div class="small"><strong>${__("Explicações sugeridas por alternativa")}:</strong><ul class="mt-1 pl-3">${expRows}</ul></div>` : ""}
			<div class="mt-3">
				${canApply ? `<button type="button" class="btn btn-primary btn-sm trivia-icon-btn" data-action="apply-ai-review">${ICONS.checkCircle}<span>${__("Aplicar revisão da Athena na questão")}</span></button>` : ""}
						${!canApply && !isDebate ? `<button type="button" class="btn btn-default btn-sm" data-action="complement-review">${__("Complementar fontes na Réplica")}</button>` : ""}
				${isDebate ? `<span class="text-muted small ml-2">${__("Ou escreva outra réplica acima para continuar o debate.")}</span>` : ""}
			</div>
				</div>
			`;
		};

		const applyAthenaReview = (dialog, review) => {
			if (frm.is_dirty()) {
				frappe.msgprint(__("Salve as edições da questão antes de aplicar a revisão."));
				return;
			}
			const args = review.grounded_review ? { proposal_id: review.proposal_id } : {
				correct_options: JSON.stringify(review.recommended_correct_options || []),
				option_explanations: JSON.stringify(review.option_explanations || {}),
				difficulty_stars: review.difficulty_stars,
				difficulty_label: review.difficulty_label,
				reason: review.reason,
				model: review.model,
			};
			frappe.call({
				method: "trivia_sync.api.apply_question_ai_review",
				freeze: true,
				freeze_message: __("Aplicando revisão aprovada..."),
				args: { ...args, question_name: d.name },
			}).then(() => {
				dialog.hide();
				frappe.show_alert({ message: __("Gabarito e explicações atualizados a partir da revisão com a Athena."), indicator: "green" });
				frm.reload_doc();
			});
		};

		const showGroundedReview = (proposal) => {
			const dialog = new frappe.ui.Dialog({
				title: __("Athena · Revisão jurídica"),
				size: "extra-large",
				fields: [{ fieldname: "review", fieldtype: "HTML" }],
			});
			dialog.fields_dict.review.$wrapper.html(renderAthenaReview(proposal, false));
			dialog.$wrapper.on("click", '[data-action="apply-ai-review"]', () => applyAthenaReview(dialog, proposal));
			dialog.$wrapper.on("click", '[data-action="complement-review"]', () => {
				dialog.hide();
				tools.find('[data-cockpit="review-debate"]').trigger("click");
			});
			dialog.show();
		};

		const enrichAllBtn = tools.find('[data-cockpit="enrich-all"]');
		const liveStatusEl = tools.find('[data-athena-live-status]');
		const groundedReviewBtn = tools.find('[data-cockpit="grounded-review"]');
		let groundedProposal;
		groundedReviewBtn.on("click", () => {
			if (groundedProposal) showGroundedReview(groundedProposal);
		});
		const applyLiveState = (state) => {
			if (!state || state.question_name !== d.name || state.status === "idle") return;
			if (state.status === "queued" || state.status === "running") {
				enrichAllBtn.prop("disabled", true);
				liveStatusEl.text(state.message || __("Athena analisando em segundo plano...")).show();
				if (state.reload && frm._athenaLastStage !== state.stage) {
					frm._athenaLastStage = state.stage;
					frm.reload_doc();
				}
				return;
			}
			if (state.status === "review" && !state.proposal) return;
			if (frm._athenaPollTimer) {
				clearInterval(frm._athenaPollTimer);
				frm._athenaPollTimer = null;
			}
			enrichAllBtn.prop("disabled", false);
			liveStatusEl.hide().text("");
			if (state.status === "review") {
				groundedProposal = state.proposal;
				groundedReviewBtn.show();
				if (frm._athenaOpenProposal) {
					frm._athenaOpenProposal = false;
					showGroundedReview(groundedProposal);
				}
			} else if (state.status === "done") {
				frm._athenaOpenProposal = false;
				if (state.explanations_skipped_pending_key) {
					frappe.show_alert({
						message: __("Dificuldade, tópicos e conhecimento atualizados pela Athena. Explicações por alternativa foram puladas porque o gabarito está pendente."),
						indicator: "orange",
					});
				} else if (state.evidence_limitations) {
					frappe.show_alert({ message: safe(state.evidence_limitations), indicator: "orange" });
				} else {
					frappe.show_alert({ message: state.message || __("Análise completa da Athena concluída."), indicator: "green" });
				}
				frm.reload_doc();
			} else if (state.status === "error") {
				frm._athenaOpenProposal = false;
				frappe.show_alert({
					message: safe(state.message || state.error || __("Erro na análise da Athena.")),
					indicator: "red",
				});
			}
		};

		if (!frm._athenaRealtimeBound) {
			frm._athenaRealtimeBound = true;
			frappe.realtime.on("trivia_athena_progress", (state) => {
				if (frm.doc?.name && state?.question_name === frm.doc.name) {
					applyLiveState(state);
				}
			});
		}

		const startAthenaPolling = () => {
			if (frm._athenaPollTimer) clearInterval(frm._athenaPollTimer);
			frm._athenaPollTimer = setInterval(() => {
				if (!frm.doc?.name || frm.doc.name !== d.name) {
					clearInterval(frm._athenaPollTimer);
					frm._athenaPollTimer = null;
					return;
				}
				frappe.call({
					method: "trivia_sync.api.question_athena_status",
					args: { question_name: d.name },
					silent: true,
				}).then(({ message }) => applyLiveState(message));
			}, 3000);
		};

		frappe.call({
			method: "trivia_sync.api.question_athena_status",
			args: { question_name: d.name },
			silent: true,
		}).then(({ message }) => {
			if (!message) return;
			if (message.status === "review") applyLiveState(message);
			if (message.status === "queued" || message.status === "running") {
				applyLiveState(message);
				startAthenaPolling();
			}
		});

		enrichAllBtn.on("click", () => {
			frm._athenaLastStage = 0;
			frm._athenaOpenProposal = true;
			enrichAllBtn.prop("disabled", true);
			liveStatusEl.text(__("Athena · Etapa 1/2 enfileirada...")).show();
			frappe.call({
				method: "trivia_sync.api.enrich_question_all",
				args: { question_name: d.name },
			}).then(({ message }) => {
				if (message?.status === "queued") {
					frappe.show_alert({
						message: message.mode === "grounded_review"
							? __("Athena iniciou a pesquisa jurídica em segundo plano.")
							: __("Athena iniciou a análise em etapas consecutivas (1/2 e 2/2). Você pode continuar trabalhando."),
						indicator: "blue",
					});
					startAthenaPolling();
					return;
				}
				enrichAllBtn.prop("disabled", false);
				liveStatusEl.hide().text("");
				frm._athenaOpenProposal = false;
				if (message?.grounded_review) {
					showGroundedReview(message);
					return;
				}
				if (message?.explanations_skipped_pending_key) {
					frappe.show_alert({
						message: __("Dificuldade, tópicos e conhecimento atualizados pela Athena. Explicações por alternativa foram puladas porque o gabarito está pendente."),
						indicator: "orange",
					});
				} else if (message?.evidence_limitations) {
					frappe.show_alert({ message: safe(message.evidence_limitations), indicator: "orange" });
				} else {
					frappe.show_alert({ message: __("Análise completa da Athena concluída."), indicator: "green" });
				}
				frm.reload_doc();
			}).catch(() => {
				frm._athenaOpenProposal = false;
				enrichAllBtn.prop("disabled", false);
				liveStatusEl.hide().text("");
			});
		});
		tools.find('[data-cockpit="review-debate"]').on("click", async () => {
			const { message: legalResearch } = await frappe.call({
				method: "trivia_sync.api.athena_course_research_enabled",
				silent: true,
			});
			const availableLetters = optionItems.map((item) => item.letter);
			const history = [];
			let lastReview = null;
			let debatePoll;

			const dialog = new frappe.ui.Dialog({
				title: __("Athena · Réplica & Tréplica ({0})", [d.trivia_qcode || d.name]),
				size: "extra-large",
				fields: [
					{
						fieldname: "intro",
						fieldtype: "HTML",
						options: `<div class="trivia-athena-dialog-intro">
							<span class="trivia-athena-emblem">${ICONS.athenaOwl}</span>
							<div class="text-muted small">${__("Conteste a análise ou o gabarito da Athena com seu argumento técnico/jurídico. A Athena avaliará de forma imparcial, responderá com sua tréplica e só atualizará a questão se você clicar em Aplicar.")}</div>
						</div>`,
					},
					{
						fieldname: "proposed_correct",
						fieldtype: "Select",
						label: __("Gabarito proposto (opcional)"),
						options: ["", ...availableLetters].join("\n"),
					},
					{
						fieldname: "include_general_comment",
						fieldtype: "Check",
						label: __("Incluir Comentário do Professor como referência para a Athena"),
						default: 1,
					},
					{
						fieldname: "feedback",
						fieldtype: "Small Text",
						label: __("Sua argumentação / Réplica"),
						reqd: 1,
						description: __("Explique por que o gabarito ou a explicação atual está incorreto (ex.: cite o artigo, norma ou raciocínio)."),
					},
					...(legalResearch ? [
						{ fieldname: "legal_sources_section", fieldtype: "Section Break", label: __("Pesquisa jurídica"), collapsible: 1 },
						{
							fieldname: "jurisdiction", fieldtype: "Select", label: __("Jurisdição"), default: "auto",
							options: [
								{ value: "auto", label: __("Automática") },
								{ value: "federal", label: __("Federal") },
								{ value: "amazonas", label: __("Amazonas") },
								{ value: "manaus", label: __("Manaus") },
								{ value: "outra", label: __("Outra") },
							],
						},
						{ fieldname: "reference_date", fieldtype: "Date", label: __("Data de referência da prova") },
						{ fieldname: "comparison_date", fieldtype: "Date", label: __("Data para comparar a redação") },
						{
							fieldname: "manual_sources", fieldtype: "Table", label: __("Fontes oficiais complementares"),
							description: __("Identifique a edição oficial e confirme sua vigência na data informada. Para redações históricas, transcreva o trecho ou selecione o PDF privado."),
							fields: [
								{ fieldname: "url", fieldtype: "Data", label: __("URL oficial"), in_list_view: 1, reqd: 1 },
								{ fieldname: "locator", fieldtype: "Data", label: __("Artigo ou página"), in_list_view: 1, reqd: 1 },
								{
									fieldname: "reference_date", fieldtype: "Data", label: __("Data ou ano da redação"), in_list_view: 1,
									description: __("Use AAAA-MM-DD ou AAAA quando a redação for comprovável para o ano inteiro."),
								},
								{ fieldname: "title", fieldtype: "Data", label: __("Título e identificação da norma") },
								{ fieldname: "edition", fieldtype: "Data", label: __("Edição ou período de vigência"), reqd: 1 },
								{ fieldname: "attested", fieldtype: "Check", label: __("Conferi a publicação oficial e sua vigência nesta data") },
								{ fieldname: "text", fieldtype: "Small Text", label: __("Trecho conferido na publicação") },
								{ fieldname: "file", fieldtype: "Link", options: "File", label: __("PDF privado em Arquivos") },
							],
						},
						{ fieldname: "review_section", fieldtype: "Section Break" },
					] : []),
					{
						fieldname: "debate_html",
						fieldtype: "HTML",
						options: `<div class="text-muted small mt-2">${__("Envie sua réplica para ver a tréplica da Athena e as correções sugeridas antes de aplicar qualquer alteração.")}</div>`,
					},
				],
				primary_action_label: __("Enviar réplica para Athena"),
				primary_action(values) {
					const feedbackText = (values.feedback || "").trim();
					if (!feedbackText) {
						frappe.msgprint(__("Escreva sua argumentação / réplica primeiro."));
						return;
					}
					const submit = dialog.get_primary_btn();
					const output = dialog.fields_dict.debate_html.$wrapper;
					submit.prop("disabled", true);
					lastReview = null;
					output.text(__("Athena está reavaliando sua argumentação..."));
					const showReview = (message) => {
						submit.prop("disabled", false);
						if (!message) return;
						lastReview = message;
						history.push({ role: "user", content: feedbackText });
						history.push({ role: "assistant", content: message.ai_reply || "" });
						if (message.review_outcome !== "needs_evidence") dialog.set_value("feedback", "");
						output.html(renderAthenaReview(message, true));
					};
					const onFailure = (message) => {
						submit.prop("disabled", false);
						output.text(message || __("A revisão jurídica foi interrompida. Envie a réplica novamente."));
					};
					const pollReview = (requestId) => {
						debatePoll = setTimeout(() => {
							frappe.call({
								method: "trivia_sync.api.question_athena_status",
								args: { question_name: d.name, review_request_id: requestId },
								silent: true,
							}).then(({ message }) => {
								if (!dialog.$wrapper.is(":visible")) return;
								if (message?.status === "done") showReview(message.proposal);
								else if (["queued", "running"].includes(message?.status)) pollReview(requestId);
								else onFailure(message?.message);
							}).catch(() => onFailure());
						}, 3000);
					};
					frappe.call({
						method: "trivia_sync.api.review_question_with_feedback",
						freeze: true,
						freeze_message: __("Athena está reavaliando sua argumentação..."),
						args: {
							question_name: d.name,
							feedback: feedbackText,
							proposed_correct: values.proposed_correct || null,
							history: JSON.stringify(history),
							include_general_comment: values.include_general_comment ? 1 : 0,
							jurisdiction: values.jurisdiction,
							reference_date: values.reference_date,
							comparison_date: values.comparison_date,
							manual_sources: JSON.stringify(values.manual_sources || []),
						},
					}).then(({ message }) => {
						if (message?.review_request_id) {
							output.text(__("Athena está pesquisando e verificando as fontes oficiais."));
							pollReview(message.review_request_id);
						} else {
							showReview(message);
						}
					}).catch(() => onFailure());
				},
			});

			dialog.$wrapper.on("hidden.bs.modal", () => clearTimeout(debatePoll));
			dialog.$wrapper.on("click", '[data-action="apply-ai-review"]', () => {
				if (lastReview) applyAthenaReview(dialog, lastReview);
			});

			dialog.show();
		});
		tools.find('[data-cockpit="build-course"]').on("click", (ev) => {
			ev.preventDefault();
			window.trivia_sync?.openAthenaCourseBuilder?.({
				seedQuestion: d.name,
			});
		});
		tools.find('[data-cockpit="classify-difficulty"]').on("click", (ev) => {
			ev.preventDefault();
			call("trivia_sync.api.enrich_question_difficulty", { question_name: d.name }, __("Dificuldade, objetivo e tópicos atualizados pela Athena."));
		});
		tools.find('[data-cockpit="draft-explanations"]').on("click", (ev) => {
			ev.preventDefault();
			call("trivia_sync.api.draft_question_option_explanations", { question_name: d.name }, __("Explicações por alternativa geradas pela Athena."));
		});
		tools.find('[data-cockpit="extract-knowledge"]').on("click", (ev) => {
			ev.preventDefault();
			call("trivia_sync.api.extract_question_knowledge", { question_name: d.name }, __("Páginas de conhecimento extraídas e vinculadas pela Athena."));
		});
		tools.find('[data-cockpit="apply-topics"]').on("click", (ev) => {
			ev.preventDefault();
			call("trivia_sync.api.apply_question_ai_topics", { question_name: d.name }, __("Tópicos da Athena vinculados aos catálogos, edital e Tags."));
		});
		tools.find('[data-cockpit="reformat"]').on("click", (ev) => {
			ev.preventDefault();
			call("trivia_sync.api.repair_qapi_question", { question_name: d.name }, __("Formatação rica reprocessada a partir do payload QAPI."));
		});
		actions.find('[data-cockpit="confirm-key"]').on("click", () => {
			call("trivia_sync.api.confirm_question_answer_key", { question_name: d.name }, __("Gabarito confirmado."));
		});
		actions.find('[data-cockpit="mark-ready"]').on("click", () => {
			call("trivia_sync.api.update_lms_question_status", { question_name: d.name, status: "Ready" }, __("Questão marcada como Pronta."));
		});
		actions.find('[data-cockpit="mark-prep"]').on("click", () => {
			call("trivia_sync.api.update_lms_question_status", { question_name: d.name, status: "In Preparation" }, __("Questão movida para Em preparação."));
		});

		root.find('[data-action="supporting-text"]').on("click", () => frappe.set_route("Form", "Trivia Supporting Text", d.trivia_texto_apoio));
		root.find('[data-action="create-supporting-text"]').on("click", () => {
			const dialog = new frappe.ui.Dialog({
				title: __("Create & Link Supporting Text"),
				fields: [
					{ fieldname: "titulo", fieldtype: "Data", label: __("Title"), reqd: 1 },
					{ fieldname: "conteudo", fieldtype: "Text Editor", label: __("Passage content"), reqd: 1 },
				],
				primary_action_label: __("Create & Link"),
				primary_action(values) {
					dialog.hide();
					call(
						"trivia_sync.api.create_and_link_supporting_text",
						{ question_name: d.name, titulo: values.titulo, conteudo: values.conteudo },
						__("Supporting text created and linked.")
					);
				},
			});
			dialog.show();
		});

		if (d.trivia_texto_apoio) {
			frappe.call({
				method: "trivia_sync.api.supporting_text_preview",
				args: { name: d.trivia_texto_apoio },
			}).then(({ message }) => {
				const container = root.find("[data-supporting-text-body]");
				if (!message) {
					container.html(`<span class="text-muted">${__("Linked supporting text not found")}: ${safe(d.trivia_texto_apoio)}</span>`);
					return;
				}
				frm._trivia_supporting_text_cache = { name: d.trivia_texto_apoio, ...message };
				container.html(`
					<div class="trivia-supporting-text-title"><strong>${safe(message.titulo || message.name)}</strong></div>
					<div class="trivia-rich-content">${rich(message.conteudo)}</div>
				`);
				typesetSafe(container[0]);
			});
		}

		typesetSafe(root[0]);
	};

	const handlers = {
		refresh(frm) { renderCockpit(frm); },
		question(frm) { renderCockpit(frm); },
		type(frm) { renderCockpit(frm); },
		trivia_texto_apoio(frm) { renderCockpit(frm); },
		trivia_general_explanation(frm) { renderCockpit(frm); },
		trivia_ai_comment(frm) { renderCockpit(frm); },
		trivia_deprecated(frm) { renderCockpit(frm); },
		trivia_deprecated_law(frm) { renderCockpit(frm); },
		trivia_replacement_law(frm) { renderCockpit(frm); },
		trivia_deprecation_note(frm) { renderCockpit(frm); },
	};
	for (let i = 1; i <= 10; i += 1) {
		handlers[`option_${i}`] = (frm) => renderCockpit(frm);
		handlers[`is_correct_${i}`] = (frm) => renderCockpit(frm);
		handlers[`explanation_${i}`] = (frm) => {
			if (!frm._trivia_syncing_explanations) renderCockpit(frm);
		};
	}
	frappe.ui.form.on("LMS Question", handlers);
})();
