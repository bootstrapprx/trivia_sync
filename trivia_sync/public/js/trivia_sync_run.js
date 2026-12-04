(() => {
	const canManage = () =>
		frappe.user.has_role("System Manager") ||
		frappe.user.has_role("Trivia Editor") ||
		frappe.user.has_role("Trivia Reviewer") ||
		frappe.user.has_role("Trivia Integrator");

	frappe.ui.form.on("Trivia Sync Run", {
		refresh(frm) {
			const d = frm.doc;
			if (!d || frm.is_new() || !canManage()) return;

			const hasParams = Boolean(d.parameters_json && d.parameters_json.trim() !== "{}" && d.parameters_json.trim() !== "null");
			const courseNeedsEvidence = d.operation === "Create LMS Course" && d.status === "Blocked";
			const canResume = !courseNeedsEvidence &&
				["Failed", "Partial", "Blocked"].includes(d.status) &&
				(Boolean(d.resumable) || hasParams || Boolean(d.resume_operation));

			if (d.status === "Failed") {
				frm.dashboard.set_headline_alert(
					canResume
						? __("Falha operacional retomável · {0}", [
								d.checkpoint_summary || __("O trabalho parcial e os parâmetros estão preservados no banco e prontos para retomar."),
						  ])
						: __("Falha sem parâmetros salvos (execução anterior ao checkpoint durável)."),
					"orange"
				);
			} else if (d.status === "Error") {
				frm.dashboard.set_headline_alert(
					__("Erro irrecuperável · Os parâmetros ou premissas impedem a retomada direta. Verifique o Error Log abaixo."),
					"red"
				);
			} else if (courseNeedsEvidence) {
				frm.dashboard.set_headline_alert(
					__("Edite a ementa salva e pesquise novamente para resolver as lacunas de evidência."), "orange"
				);
			} else if (d.status === "Partial" || d.status === "Blocked") {
				frm.dashboard.set_headline_alert(
					__("Execução parcial/pausada · Você pode retomar exatamente do ponto salvo."),
					"orange"
				);
			}

			if (canResume) {
				const btn = frm.add_custom_button(__("↻ Retomar de onde parou"), () => {
					frappe.call({
						method: "trivia_sync.api.resume_run",
						args: { run_name: d.name },
						freeze: true,
						freeze_message: __("Retomando execução a partir do checkpoint salvo no banco..."),
					}).then(() => {
						frappe.show_alert({
							message: __("Execução retomada com sucesso!"),
							indicator: "green",
						});
						frm.reload_doc();
					});
				});
				btn.addClass("btn-primary");
			}

			if (d.operation === "Create LMS Course" && hasParams) {
				frm.add_custom_button(__("✎ Editar ementa salva no Construtor"), () => {
					window.trivia_sync?.reopenCourseRunInBuilder?.(d.name, () => frm.reload_doc());
				});
			}
		},
	});
})();
