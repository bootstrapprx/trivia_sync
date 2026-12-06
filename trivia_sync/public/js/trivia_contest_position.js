(() => {
	const canOperateContest = () =>
		frappe.user.has_role("System Manager") ||
		frappe.user.has_role("Trivia Editor") ||
		frappe.user.has_role("Trivia Reviewer");

	// XSS-safe DOM builder: never uses innerHTML/outerHTML/insertAdjacentHTML
	const el = (tag, props = {}, children = []) => {
		const node = document.createElement(tag);
		Object.entries(props || {}).forEach(([k, v]) => {
			if (v === undefined || v === null) return;
			if (k === "className") {
				node.className = String(v);
			} else if (k === "text") {
				node.textContent = String(v);
			} else if (k === "style" && typeof v === "object") {
				Object.assign(node.style, v);
			} else if (k.startsWith("on") && typeof v === "function") {
				node.addEventListener(k.slice(2).toLowerCase(), v);
			} else if (typeof v === "boolean") {
				if (v) node.setAttribute(k, "");
				node[k] = v;
			} else {
				node.setAttribute(k, String(v));
			}
		});
		const list = Array.isArray(children) ? children : [children];
		list.forEach((child) => {
			if (child === undefined || child === null || child === false) return;
			if (child instanceof Node) {
				node.appendChild(child);
			} else {
				node.appendChild(document.createTextNode(String(child)));
			}
		});
		return node;
	};

	const badgeStyle = (kind) => {
		const base = {
			display: "inline-block",
			padding: "2px 8px",
			borderRadius: "10px",
			fontSize: "11px",
			fontWeight: "600",
			marginRight: "6px",
		};
		if (kind === "edital") return { ...base, backgroundColor: "#e6f4ea", color: "#137333" };
		if (kind === "historical_measured") return { ...base, backgroundColor: "#e8f0fe", color: "#1967d2" };
		if (kind === "normative_replacement") return { ...base, backgroundColor: "#fef7e0", color: "#b06000" };
		if (kind === "editorial_hypothesis") return { ...base, backgroundColor: "#fce8e6", color: "#c5221f" };
		return { ...base, backgroundColor: "#f1f3f4", color: "#3c4043" };
	};

	const provenanceLabel = (prov, ev) => {
		if (prov === "edital") return __("Edital [{0}]", [ev || "E3"]);
		if (prov === "normative_replacement") return __("Substituição Normativa [{0}]", [ev || "E2"]);
		if (prov === "editorial_hypothesis") return __("Hipótese Pré-Edital [E0]");
		return __("Histórico Medido [{0}]", [ev || "E1"]);
	};

	const openContestCockpit = (frm) => {
		let state = {
			activeTab: "matrix",
			cockpit: null,
			matrixDraft: null,
			questionDraft: null,
			simuladoDraft: null,
		};

		const dialog = new frappe.ui.Dialog({
			title: __("Athena · Central do Certame ({0})", [frm.doc.titulo || frm.doc.name]),
			size: "extra-large",
			fields: [{ fieldname: "cockpit_root", fieldtype: "HTML" }],
		});

		const rootWrapper = dialog.fields_dict.cockpit_root.$wrapper[0];

		const refreshCockpit = (afterLoad) => {
			frappe.call({
				method: "trivia_sync.api.get_athena_contest_cockpit",
				args: { concurso_cargo: frm.doc.name },
				freeze: true,
				freeze_message: __("Carregando Central do Certame..."),
			}).then(({ message }) => {
				state.cockpit = message || {};
				if (typeof afterLoad === "function") afterLoad();
				render();
			});
		};

		const loadDraftById = (draftName, targetKey) => {
			frappe.call({
				method: "trivia_sync.api.get_athena_contest_draft",
				args: { draft_name: draftName },
				freeze: true,
			}).then(({ message }) => {
				state[targetKey] = message || null;
				render();
			});
		};

		const renderHeader = () => {
			const c = state.cockpit || {};
			const summary = el(
				"div",
				{
					className: "mb-3 p-3 border rounded",
					style: { backgroundColor: "var(--control-bg, #f8f9fa)" },
				},
				[
					el("div", { className: "d-flex flex-wrap justify-content-between align-items-center", style: { gap: "8px" } }, [
						el("div", {}, [
							el("strong", { text: `${c.position_title || frm.doc.name}` }),
							el("span", {
								className: "text-muted ml-2",
								text: ` · ${c.orgao || __("Órgão não informado")} · ${c.banca || __("Banca a definir")}`,
							}),
						]),
						el("div", { className: "small text-muted" }, [
							el("span", { text: __("Tópicos ativos no cargo: {0} | ", [c.syllabus_topic_count || 0]) }),
							el("span", { text: __("Questões autorais aprovadas: {0} | ", [c.authorial_ready_count || 0]) }),
							el("span", { text: __("Versão da matriz: {0}", [c.syllabus_version || "—"]) }),
						]),
					]),
				]
			);

			const nav = el("div", { className: "btn-group mb-3" }, [
				["matrix", __("1. Matriz (Edital / Histórico)")],
				["courses", __("2. Trilha Modular de Cursos")],
				["assessments", __("3. Questões Inéditas & Simulados")],
			].map(([key, label]) =>
				el("button", {
					type: "button",
					className: `btn btn-sm ${state.activeTab === key ? "btn-primary" : "btn-default"}`,
					text: label,
					onClick: () => {
						state.activeTab = key;
						render();
					},
				})
			));

			return el("div", {}, [summary, nav]);
		};

		const renderMatrixTab = () => {
			const c = state.cockpit || {};
			const modeSelect = el("select", { className: "form-control input-xs mb-2" }, [
				["Published Notice", __("Edital Publicado (texto, PDF privado ou árvore QAPI)")],
				["Historical Extrapolation", __("Pré-Edital · Extrapolação pelo Histórico (coorte + substituição normativa)")],
				["Hybrid", __("Híbrido · Edital Publicado + Pesos de Incidência Histórica")],
			].map(([val, lbl]) => el("option", { value: val, text: lbl, selected: (c.planning_mode || "Published Notice") === val })));

			const noticeInput = el("textarea", {
				className: "form-control mb-2",
				rows: "4",
				placeholder: __("Cole aqui o conteúdo programático do edital (opcional se usar PDF privado, árvore QAPI ou modo Pré-Edital)..."),
			});
			const pdfInput = el("input", {
				type: "text",
				className: "form-control input-xs mb-2",
				placeholder: __("ID opcional de File PDF privado (/private/files/...)"),
			});
			const totalQInput = el("input", {
				type: "number",
				className: "form-control input-xs mb-2",
				value: "60",
				min: "10",
				max: "200",
			});

			const planBtn = el("button", {
				type: "button",
				className: "btn btn-sm btn-primary",
				text: __("Planejar / Extrapolar Matriz"),
				onClick: () => {
					frappe.call({
						method: "trivia_sync.api.plan_athena_contest_matrix",
						type: "POST",
						freeze: true,
						freeze_message: __("Athena está analisando o edital e o histórico de provas..."),
						args: {
							concurso_cargo: frm.doc.name,
							planning_mode: modeSelect.value,
							notice_text: noticeInput.value || "",
							notice_pdf_file: pdfInput.value.trim() || null,
							total_questions: Number(totalQInput.value || 60),
							include_ai: 1,
						},
					}).then(({ message }) => {
						state.matrixDraft = message;
						frappe.show_alert({ message: __("Rascunho de matriz gerado para revisão."), indicator: "green" });
						render();
					});
				},
			});

			const controlsBox = el("div", { className: "p-3 border rounded mb-3" }, [
				el("h6", { text: __("Gerar nova revisão de Matriz") }),
				el("label", { className: "small text-muted", text: __("Modo de planejamento") }),
				modeSelect,
				el("label", { className: "small text-muted", text: __("Texto do edital programático (Edital / Híbrido)") }),
				noticeInput,
				el("div", { className: "row" }, [
					el("div", { className: "col-sm-8" }, [
						el("label", { className: "small text-muted", text: __("Arquivo PDF privado (File ID, opcional)") }),
						pdfInput,
					]),
					el("div", { className: "col-sm-4" }, [
						el("label", { className: "small text-muted", text: __("Meta de questões na prova") }),
						totalQInput,
					]),
				]),
				planBtn,
			]);

			const activeMatrix = state.matrixDraft ? state.matrixDraft.data : c.matrix;
			if (!activeMatrix) {
				return el("div", {}, [
					controlsBox,
					el("p", { className: "text-muted small", text: __("Nenhuma matriz aplicada ainda neste cargo.") }),
				]);
			}

			const isDraft = Boolean(state.matrixDraft && state.matrixDraft.status === "Review");
			const prof = activeMatrix.exam_profile || {};

			const fmtSelect = el("select", { className: "form-control input-xs", disabled: !isDraft }, [
				"Multiple Choice 5 (A-E)",
				"Multiple Choice 4 (A-D)",
				"True/False (Certo/Errado)",
			].map((f) => el("option", { value: f, text: f, selected: prof.exam_format === f })));

			const durInput = el("input", {
				type: "number",
				className: "form-control input-xs",
				value: String(prof.exam_duration_minutes || 240),
				disabled: !isDraft,
			});
			const passInput = el("input", {
				type: "number",
				className: "form-control input-xs",
				value: String(prof.passing_percentage || 60),
				disabled: !isDraft,
			});
			const negCheck = el("input", {
				type: "checkbox",
				checked: Boolean(prof.enable_negative_marking),
				disabled: !isDraft,
			});

			const blocksContainer = el("div", { className: "mt-3" });
			(activeMatrix.blocks || []).forEach((block) => {
				const discNodes = (block.disciplines || []).map((disc) => {
					const topicRows = (disc.topics || []).map((top) => {
						const includeToggle = el("input", {
							type: "checkbox",
							checked: top.include !== false,
							disabled: !isDraft,
							onChange: (ev) => {
								top.include = Boolean(ev.target.checked);
							},
						});
						return el("div", { className: "d-flex flex-wrap align-items-center py-1 border-bottom small", style: { gap: "6px" } }, [
							includeToggle,
							el("span", { style: badgeStyle(top.provenance), text: provenanceLabel(top.provenance, top.evidence_level) }),
							el("strong", { text: top.title }),
							el("span", {
								className: "text-muted",
								text: ` · Banco oficial: ${top.bank_ready_count || 0} · Autoral: ${top.authorial_ready_count || 0}`,
							}),
							top.rationale ? el("div", { className: "text-muted w-100 pl-4", text: top.rationale }) : null,
						]);
					});
					return el("div", { className: "mb-2 p-2 border rounded" }, [
						el("div", { className: "d-flex justify-content-between align-items-center mb-1" }, [
							el("strong", { text: `${disc.title}` }),
							el("span", { className: "small text-muted", text: __("{0} questões previstas", [disc.question_count || 1]) }),
						]),
						...topicRows,
					]);
				});

				blocksContainer.appendChild(
					el("div", { className: "mb-3" }, [
						el("h6", { text: `${block.title} · ${__("Peso")} ${block.weight || 1}` }),
						...discNodes,
					])
				);
			});

			const actionBar = el("div", { className: "mt-2 d-flex", style: { gap: "8px" } });
			if (isDraft) {
				actionBar.appendChild(
					el("button", {
						type: "button",
						className: "btn btn-sm btn-success",
						text: __("Confirmar e Aplicar Matriz ao Cargo"),
						onClick: () => {
							const updatedProfile = {
								exam_format: fmtSelect.value,
								exam_duration_minutes: Number(durInput.value || 240),
								passing_percentage: Number(passInput.value || 60),
								enable_negative_marking: Boolean(negCheck.checked),
								marks_to_cut: negCheck.checked ? 1.0 : 0.0,
							};
							frappe.call({
								method: "trivia_sync.api.update_athena_contest_matrix_draft",
								type: "POST",
								freeze: true,
								args: {
									draft_name: state.matrixDraft.draft,
									revision: state.matrixDraft.revision,
									exam_profile: JSON.stringify(updatedProfile),
									blocks: JSON.stringify(activeMatrix.blocks),
								},
							}).then(({ message: updated }) => {
								state.matrixDraft = updated;
								return frappe.call({
									method: "trivia_sync.api.apply_athena_contest_matrix",
									type: "POST",
									freeze: true,
									freeze_message: __("Gravando árvore programática e perfil do cargo..."),
									args: {
										draft_name: updated.draft,
										revision: updated.revision,
									},
								});
							}).then(() => {
								state.matrixDraft = null;
								frappe.show_alert({ message: __("Matriz aplicada com sucesso ao Cargo!"), indicator: "green" });
								frm.reload_doc();
								refreshCockpit();
							});
						},
					})
				);
			}

			const matrixCard = el("div", { className: "p-3 border rounded" }, [
				el("div", { className: "d-flex justify-content-between align-items-center mb-2" }, [
					el("h6", {
						className: "mb-0",
						text: isDraft
							? __("Rascunho em Revisão ({0})", [state.matrixDraft.draft])
							: __("Matriz Ativa no Cargo ({0})", [activeMatrix.syllabus_version || activeMatrix.planning_mode]),
					}),
				]),
				el("div", { className: "row mb-2" }, [
					el("div", { className: "col-sm-4" }, [el("label", { className: "small text-muted", text: __("Formato") }), fmtSelect]),
					el("div", { className: "col-sm-3" }, [el("label", { className: "small text-muted", text: __("Duração (min)") }), durInput]),
					el("div", { className: "col-sm-3" }, [el("label", { className: "small text-muted", text: __("Mínimo (%)") }), passInput]),
					el("div", { className: "col-sm-2 pt-4" }, [
						el("label", { className: "small" }, [negCheck, ` ${__("Penalidade")}`]),
					]),
				]),
				blocksContainer,
				actionBar,
			]);

			return el("div", {}, [controlsBox, matrixCard]);
		};

		const renderCoursesTab = () => {
			const c = state.cockpit || {};
			const tracks = c.course_tracks || [];
			const levelSelect = el("select", { className: "form-control input-xs", style: { width: "180px", display: "inline-block" } }, [
				["mais", "mais · Reconhecer"],
				["180", "180 · Aplicar e justificar"],
				["360", "360 · Fundamentos e limites"],
			].map(([v, l]) => el("option", { value: v, text: l, selected: v === "180" })));

			const planTracksBtn = el("button", {
				type: "button",
				className: "btn btn-sm btn-primary ml-2",
				text: __("Planejar Trilha Modular (≤12 aulas/curso)"),
				onClick: () => {
					frappe.call({
						method: "trivia_sync.api.plan_athena_contest_course_tracks",
						type: "POST",
						freeze: true,
						freeze_message: __("Particionando matriz em cursos modulares..."),
						args: { concurso_cargo: frm.doc.name, default_level: levelSelect.value },
					}).then(() => {
						frappe.show_alert({ message: __("Trilha modular planejada."), indicator: "green" });
						refreshCockpit();
					});
				},
			});

			const topBar = el("div", { className: "p-3 border rounded mb-3 d-flex flex-wrap align-items-center" }, [
				el("span", { className: "small text-muted mr-2", text: __("Profundidade padrão:") }),
				levelSelect,
				planTracksBtn,
			]);

			if (!tracks.length) {
				return el("div", {}, [
					topBar,
					el("p", { className: "text-muted small", text: __("Aplique a matriz do cargo e clique em 'Planejar Trilha Modular' para estruturar os cursos por disciplina.") }),
				]);
			}

			const rows = tracks.map((trk) => {
				const trkLevel = el("select", { className: "form-control input-xs", style: { width: "110px" } }, [
					"mais",
					"180",
					"360",
				].map((lv) => el("option", { value: lv, text: lv, selected: (trk.level || "180") === lv })));

				return el("div", { className: "p-2 border rounded mb-2 d-flex flex-wrap justify-content-between align-items-center", style: { gap: "8px" } }, [
					el("div", {}, [
						el("strong", { text: `${trk.discipline}${trk.total_parts > 1 ? ` (Parte ${trk.part}/${trk.total_parts})` : ""}` }),
						el("div", {
							className: "small text-muted",
							text: __("{0} capítulo(s) · {1} aula(s) · Status: {2}", [trk.chapter_count, trk.lesson_count, trk.status || "Planned"]),
						}),
					]),
					el("div", { className: "d-flex align-items-center", style: { gap: "6px" } }, [
						trkLevel,
						el("button", {
							type: "button",
							className: "btn btn-xs btn-primary",
							text: __("Gerar Curso na Fila"),
							onClick: () => {
								frappe.call({
									method: "trivia_sync.api.launch_athena_contest_course_module",
									type: "POST",
									freeze: true,
									args: {
										concurso_cargo: frm.doc.name,
										track_id: trk.track_id,
										level: trkLevel.value,
										include_quiz: 1,
									},
								}).then(({ message }) => {
									frappe.show_alert({
										message: __("Curso enfileirado (Run {0}).", [message?.result?.run || "—"]),
										indicator: "green",
									});
									refreshCockpit();
								});
							},
						}),
						trk.lms_course
							? el("button", {
									type: "button",
									className: "btn btn-xs btn-default",
									text: __("Abrir Curso"),
									onClick: () => frappe.set_route("Form", "LMS Course", trk.lms_course),
							  })
							: null,
					]),
				]);
			});

			return el("div", {}, [topBar, ...rows]);
		};

		const renderAssessmentsTab = () => {
			const c = state.cockpit || {};
			// 1. Authorial Question Batch Box
			const qDepthSelect = el("select", { className: "form-control input-xs" }, [
				"mais",
				"180",
				"360",
			].map((lv) => el("option", { value: lv, text: lv, selected: lv === "180" })));

			const genBatchBtn = el("button", {
				type: "button",
				className: "btn btn-sm btn-primary mt-2",
				text: __("Gerar Lote Inédito Prioritário (Lacunas)"),
				onClick: () => {
					frappe.call({
						method: "trivia_sync.api.generate_athena_contest_questions",
						type: "POST",
						freeze: true,
						freeze_message: __("Athena está elaborando e verificando itens inéditos..."),
						args: {
							concurso_cargo: frm.doc.name,
							depth: qDepthSelect.value,
							purpose: "simulation",
						},
					}).then(({ message }) => {
						state.questionDraft = message;
						render();
					});
				},
			});

			const qReviewBox = el("div", { className: "mt-2" });
			if (state.questionDraft && state.questionDraft.data) {
				const qd = state.questionDraft;
				const items = qd.data.items || [];
				const decisionInputs = {};
				const sourceCheck = el("input", { type: "checkbox", checked: Boolean(qd.data.source_reviewed) });

				items.forEach((item) => {
					const decSelect = el("select", { className: "form-control input-xs", disabled: qd.status === "Materialized" }, [
						["Approved", __("Aprovar")],
						["Returned", __("Devolver")],
						["Rejected", __("Reprovar")],
					].map(([v, l]) =>
						el("option", {
							value: v,
							text: l,
							selected: (item.decision === "Pending" ? (item.verification === "passed" ? "Approved" : "Rejected") : item.decision) === v,
						})
					));
					const reasonInput = el("input", {
						type: "text",
						className: "form-control input-xs mt-1",
						placeholder: __("Motivo editorial (obrigatório ao devolver/reprovar)"),
						value: item.review_reason || "",
						disabled: qd.status === "Materialized",
					});
					decisionInputs[item.id] = { decSelect, reasonInput };

					qReviewBox.appendChild(
						el("div", { className: "p-2 border rounded mb-2 small" }, [
							el("div", { className: "d-flex justify-content-between" }, [
								el("strong", { text: `${item.id} · ${item.discipline} — ${item.topic_title}` }),
								el("span", {
									text: item.verification === "passed" ? __("Verificação: OK") : `${__("Bloqueado")}: ${item.verification_reason}`,
								}),
							]),
							el("p", { className: "mt-1 mb-1", text: item.stem }),
							el("ul", { className: "pl-3 mb-1" }, (item.options || []).map((opt, idx) =>
								el("li", { text: `${idx === item.key ? "[Gabarito] " : ""}${opt}` })
							)),
							decSelect,
							reasonInput,
						])
					);
				});

				if (qd.status !== "Materialized" && items.length) {
					qReviewBox.appendChild(
						el("div", { className: "mt-2" }, [
							el("label", { className: "small d-block" }, [
								sourceCheck,
								` ${__("Confirmo revisão docente do escopo, das fontes e da não atribuição a prova oficial.")}`,
							]),
							el("button", {
								type: "button",
								className: "btn btn-sm btn-success",
								text: __("Salvar Parecer e Publicar no Acervo do Cargo"),
								onClick: () => {
									const decisions = items.map((it) => ({
										id: it.id,
										decision: decisionInputs[it.id].decSelect.value,
										reason: decisionInputs[it.id].reasonInput.value,
									}));
									frappe.call({
										method: "trivia_sync.api.review_athena_contest_questions",
										type: "POST",
										freeze: true,
										args: {
											draft_name: qd.draft,
											revision: qd.revision,
											decisions: JSON.stringify(decisions),
											source_reviewed: sourceCheck.checked ? 1 : 0,
										},
									}).then(({ message: reviewed }) => {
										state.questionDraft = reviewed;
										return frappe.call({
											method: "trivia_sync.api.materialize_athena_contest_questions",
											type: "POST",
											freeze: true,
											args: { draft_name: reviewed.draft, revision: reviewed.revision },
										});
									}).then(({ message: mat }) => {
										state.questionDraft = mat;
										frappe.show_alert({
											message: __("{0} questão(ões) publicada(s) no Acervo Autoral do Cargo!", [
												(mat.data.materialized_questions || []).length,
											]),
											indicator: "green",
										});
										refreshCockpit();
									});
								},
							}),
						])
					);
				}
			}

			// 2. Simulado Builder Box
			const simTitle = el("input", {
				type: "text",
				className: "form-control input-xs mb-2",
				placeholder: __("Título do Simulado (opcional)"),
			});
			const simMode = el("select", { className: "form-control input-xs mb-2" }, [
				["hybrid", __("Híbrido (Banco Oficial + Inéditas Athena para lacunas)")],
				["bank", __("Somente Banco Real Oficial")],
				["authorial", __("100% Inédito Autoral Athena")],
			].map(([v, l]) => el("option", { value: v, text: l })));
			const simScale = el("input", {
				type: "number",
				className: "form-control input-xs mb-2",
				placeholder: __("Total de questões (vazio = usar total da matriz)"),
			});

			const previewSimBtn = el("button", {
				type: "button",
				className: "btn btn-sm btn-primary",
				text: __("1. Calcular Cobertura do Simulado"),
				onClick: () => {
					frappe.call({
						method: "trivia_sync.api.preview_athena_contest_simulado",
						type: "POST",
						freeze: true,
						args: {
							concurso_cargo: frm.doc.name,
							title: simTitle.value || "",
							mode: simMode.value,
							strict_format: 1,
							scale_total: simScale.value ? Number(simScale.value) : null,
						},
					}).then(({ message }) => {
						state.simuladoDraft = message;
						render();
					});
				},
			});

			const simPreviewBox = el("div", { className: "mt-2" });
			if (state.simuladoDraft && state.simuladoDraft.data) {
				const sd = state.simuladoDraft;
				const sdata = sd.data;
				simPreviewBox.appendChild(
					el("div", { className: "p-2 border rounded small" }, [
						el("strong", {
							text: __("{0} · Selecionadas: {1}/{2} · Faltantes: {3}", [
								sdata.quiz_title,
								sdata.total_selected,
								sdata.total_requested,
								sdata.total_missing,
							]),
						}),
						el("ul", { className: "pl-3 mt-1 mb-2" }, (sdata.sections || []).map((sec) =>
							el("li", {
								text: `${sec.discipline} (peso ${sec.weight_marks}): ${sec.selected_count}/${sec.requested} [Oficial: ${sec.official_count}, Autoral: ${sec.authorial_count}, Faltam: ${sec.missing}]`,
							})
						)),
						sdata.total_missing > 0 && sdata.mode !== "bank"
							? el("button", {
									type: "button",
									className: "btn btn-xs btn-warning mr-2",
									text: __("Gerar Lote Inédito para Cobrir Lacunas"),
									onClick: () => {
										frappe.call({
											method: "trivia_sync.api.create_athena_simulado_gap_batch",
											type: "POST",
											freeze: true,
											freeze_message: __("Gerando questões inéditas para as lacunas do simulado..."),
											args: { simulado_draft_name: sd.draft, depth: qDepthSelect.value },
										}).then(({ message: batch }) => {
											state.questionDraft = batch;
											frappe.show_alert({
												message: __("Lote complementar gerado acima! Revise e publique antes de gravar o simulado."),
												indicator: "orange",
											});
											render();
										});
									},
							  })
							: null,
						sdata.total_missing === 0 && !sd.quiz
							? el("button", {
									type: "button",
									className: "btn btn-xs btn-success mr-2",
									text: __("2. Gravar Simulado Completo (LMS Quiz)"),
									onClick: () => {
										frappe.call({
											method: "trivia_sync.api.build_athena_contest_simulado",
											type: "POST",
											freeze: true,
											args: { simulado_draft_name: sd.draft, revision: sd.revision },
										}).then(({ message: built }) => {
											state.simuladoDraft = built;
											frappe.show_alert({
												message: __("Simulado {0} criado com sucesso!", [built.quiz]),
												indicator: "green",
											});
											refreshCockpit();
										});
									},
							  })
							: null,
						sd.quiz
							? el("button", {
									type: "button",
									className: "btn btn-xs btn-default",
									text: __("Abrir LMS Quiz ({0})", [sd.quiz]),
									onClick: () => frappe.set_route("Form", "LMS Quiz", sd.quiz),
							  })
							: null,
					])
				);
			}

			// Recent drafts selector
			const recentList = (c.drafts || []).filter((d) => d.kind !== "Matrix").slice(0, 8);
			const historyBox = recentList.length
				? el("div", { className: "mt-3 p-2 border rounded small" }, [
						el("strong", { text: __("Rascunhos e Simulados recentes deste Cargo:") }),
						el("div", { className: "mt-1 d-flex flex-wrap", style: { gap: "6px" } }, recentList.map((d) =>
							el("button", {
								type: "button",
								className: "btn btn-xs btn-default",
								text: `${d.kind} · ${d.name.slice(0, 8)} (${d.status})`,
								onClick: () => loadDraftById(d.name, d.kind === "Questions" ? "questionDraft" : "simuladoDraft"),
							})
						)),
				  ])
				: null;

			return el("div", {}, [
				el("div", { className: "row" }, [
					el("div", { className: "col-md-6" }, [
						el("div", { className: "p-3 border rounded mb-3" }, [
							el("h6", { text: __("Engenharia de Questões Inéditas do Cargo") }),
							el("label", { className: "small text-muted", text: __("Profundidade Dioscuri") }),
							qDepthSelect,
							genBatchBtn,
							qReviewBox,
						]),
					]),
					el("div", { className: "col-md-6" }, [
						el("div", { className: "p-3 border rounded mb-3" }, [
							el("h6", { text: __("Montador de Simulado do Certame (LMS Quiz)") }),
							simTitle,
							simMode,
							simScale,
							previewSimBtn,
							simPreviewBox,
						]),
					]),
				]),
				historyBox,
			]);
		};

		const render = () => {
			rootWrapper.replaceChildren();
			const content =
				state.activeTab === "courses"
					? renderCoursesTab()
					: state.activeTab === "assessments"
					? renderAssessmentsTab()
					: renderMatrixTab();
			rootWrapper.appendChild(el("div", {}, [renderHeader(), content]));
		};

		dialog.show();
		refreshCockpit();
	};

	frappe.ui.form.on("Trivia Contest Position", {
		refresh(frm) {
			if (frm.is_new() || !canOperateContest()) return;
			frm.add_custom_button(
				__("Central Athena · Edital, Cursos e Simulados"),
				() => openContestCockpit(frm),
				__("Athena Certames")
			);
		},
	});
})();
