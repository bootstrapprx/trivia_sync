(() => {
	const canManage = () =>
		frappe.user.has_role("System Manager") ||
		frappe.user.has_role("Trivia Editor") ||
		frappe.user.has_role("Trivia Reviewer") ||
		frappe.user.has_role("Trivia Integrator");

	frappe.ui.form.on("LMS Course", {
		refresh(frm) {
			if (frm.is_new() || !canManage()) return;
			if (!Number(frm.doc.published) && frm.has_perm("write") && [
				"System Manager", "Trivia Editor", "Trivia Reviewer",
			].some((role) => frappe.user.has_role(role))) {
				frm.add_custom_button(__("Athena · Engenharia de questões"), async () => {
					if (frm.is_dirty()) {
						frappe.msgprint(__("Salve o curso antes de abrir a avaliação."));
						return;
					}
					const courseName = frm.doc.name;
					await frappe.require("/assets/trivia_sync/js/question_engineering.js");
					const open = window.trivia_sync?.openAthenaAssessment;
					if (!open) {
						frappe.msgprint(__("Não foi possível carregar a engenharia de questões."));
						return;
					}
					await open(courseName, () => {
						if (frm.doc.name === courseName && !frm.is_dirty()) frm.reload_doc();
					});
				}, __("Trivia Concursos"));
			}
			if (frappe.user.has_role("System Manager") || frappe.user.has_role("Trivia Editor")) {
				frm.add_custom_button(__("Revisar vínculo do curso"), async () => {
					const { message } = await frappe.call({
						method: "trivia_sync.api.suggest_legacy_course_identity",
						args: { course_name: frm.doc.name },
					});
					const dialog = new frappe.ui.Dialog({
						title: __("Revisar vínculo do curso"),
						fields: [
							{ fieldname: "history", fieldtype: "Data", label: __("Execuções da Athena"), read_only: 1,
								default: message.runs.join(", ") || __("Sem execução identificada") },
							{ fieldname: "theme", fieldtype: "Link", label: __("Tema"), options: "Trivia Course Theme", default: message.theme },
							{ fieldname: "level", fieldtype: "Select", label: __("Profundidade"), options: "\nmais\n180\n360", default: message.level },
							{ fieldname: "methodology", fieldtype: "Link", label: __("Metodologia"), options: "Trivia Methodology",
								default: message.methodology, get_query: () => ({ filters: { activity_type: "Lesson" } }) },
						],
						primary_action_label: __("Confirmar e salvar"),
						async primary_action(values) {
							await frm.set_value({
								trivia_course_theme: values.theme || null,
								trivia_course_depth: values.level || null,
								trivia_course_methodology: values.methodology || null,
							});
							await frm.save();
							dialog.hide();
						},
					});
					dialog.show();
				}, __("Trivia Concursos"));
			}
			frm.add_custom_button(
				__("Athena · Gerar Capítulos"),
				() => {
					window.trivia_sync?.openAthenaCourseBuilder?.({
						targetCourse: frm.doc.name,
						onCreated: () => frm.reload_doc(),
					});
				},
				__("Trivia Concursos")
			);
		},
	});
})();
