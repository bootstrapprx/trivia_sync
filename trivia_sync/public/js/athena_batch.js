window.trivia_sync = window.trivia_sync || {};

window.trivia_sync.openAthenaBatchDialog = ({ limit, onQueued }) => {
	const dialog = new frappe.ui.Dialog({
		title: __("Enfileirar lote da Athena"),
		fields: [
			{
				fieldname: "mode",
				fieldtype: "Select",
				label: __("Escopo da análise"),
				options: [
					{ label: __("Análise completa"), value: "full" },
					{ label: __("Dificuldade"), value: "difficulty" },
					{ label: __("Explicações"), value: "explanations" },
					{ label: __("Páginas de conhecimento"), value: "knowledge" },
				],
				default: "full",
				reqd: 1,
			},
			{
				fieldname: "limit",
				fieldtype: "Int",
				label: __("Máximo de questões no lote (1–200)"),
				default: limit,
				reqd: 1,
			},
			{
				fieldname: "include_knowledge",
				fieldtype: "Check",
				label: __("Extrair e vincular páginas de conhecimento"),
				default: 1,
				depends_on: "eval:doc.mode=='full'",
			},
			{
				fieldname: "force",
				fieldtype: "Check",
				label: __("Reprocessar questões já analisadas"),
				default: 0,
			},
		],
		primary_action_label: __("Enfileirar lote"),
		async primary_action(values) {
			const { message } = await frappe.call({
				method: "trivia_sync.api.enqueue_ai_batch",
				btn: dialog.get_primary_btn(),
				args: {
					mode: values.mode,
					limit: values.limit,
					include_knowledge: values.include_knowledge ? 1 : 0,
					force: values.force ? 1 : 0,
				},
			});
			dialog.hide();
			frappe.show_alert({
				message: __("Lote da Athena enfileirado para até {0} questões.", [message.limit]),
				indicator: "green",
			});
			onQueued?.();
		},
	});
	dialog.show();
};
