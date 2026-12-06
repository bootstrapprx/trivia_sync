app_name = "trivia_sync"
app_title = "Trivia Concursos"
app_publisher = "Trivia Concursos"
app_description = "Plataforma e ferramentas editoriais de concursos públicos para Trivia Concursos."
app_email = "dev@trivia360.app"
app_license = "MIT"
app_logo_url = "/assets/trivia_sync/images/whitelabel/trivia-shield-64.png"
required_apps = ["lms"]

add_to_apps_screen = [
	{
		"name": "trivia_sync",
		"logo": "/assets/trivia_sync/images/whitelabel/trivia-shield-192.png",
		"title": "Gestão de Concursos",
		"route": "/app/concursos",
		"has_permission": "trivia_sync.api.has_app_permission",
	}
]

fixtures = [
	{"dt": "Role", "filters": [["role_name", "in", ["Trivia Editor", "Trivia Reviewer", "Trivia Integrator"]]]},
	{
		"dt": "Custom Field",
		"filters": [
			[
				"name",
				"in",
				[
					"LMS Question-trivia_title",
					"LMS Question-trivia_section",
					"LMS Question-trivia_status",
					"LMS Question-trivia_answer_key_pending",
					"LMS Question-trivia_deprecated",
					"LMS Question-trivia_deprecated_law",
					"LMS Question-trivia_replacement_law",
					"LMS Question-trivia_deprecation_note",
					"LMS Question-trivia_source_type",
					"LMS Question-trivia_assessment_quiz",
					"LMS Question-trivia_qcode",
					"LMS Question-trivia_source_key",
					"LMS Question-trivia_texto_apoio",
					"LMS Question-trivia_col_break_1",
					"LMS Question-trivia_banca",
					"LMS Question-trivia_orgao",
					"LMS Question-trivia_specific_only",
					"LMS Question-trivia_cargo",
					"LMS Question-trivia_ano",
					"LMS Question-trivia_materia",
					"LMS Question-trivia_assunto",
					"LMS Question-trivia_links_section",
					"LMS Question-trivia_subject_link",
					"LMS Question-trivia_topic_link",
					"LMS Question-trivia_concurso",
					"LMS Question-trivia_concurso_cargo",
					"LMS Question-trivia_links_col_break",
					"LMS Question-trivia_syllabus_topics",
					"LMS Question-trivia_knowledge_pages",
					"LMS Question-trivia_teacher_comment_section",
					"LMS Question-trivia_general_explanation",
					"LMS Question-trivia_ai_section",
					"LMS Question-trivia_editorial_difficulty",
					"LMS Question-trivia_ai_difficulty_stars",
					"LMS Question-trivia_ai_difficulty_label",
					"LMS Question-trivia_ai_difficulty_reason",
					"LMS Question-trivia_ai_learning_objective",
					"LMS Question-trivia_ai_comment",
					"LMS Question-trivia_ai_topics",
					"LMS Question-trivia_ai_model",
					"LMS Question-trivia_ai_enriched_at",
					"LMS Question-trivia_athena_evidence",
					"LMS Question-trivia_detected_option_count",
					"LMS Question-trivia_source_url",
					"LMS Question-trivia_source_license",
					"LMS Question-trivia_source_attribution",
					"LMS Question-trivia_source_authors",
					"LMS Question-trivia_sync_hash",
					"LMS Question-trivia_raw_payload",
					"LMS Course-trivia_course_theme",
					"LMS Course-trivia_course_depth",
					"LMS Course-trivia_course_methodology",
					"LMS Course-trivia_revised_verification",
					"LMS Course-trivia_course_theme_title",
					"LMS Course-trivia_course_slot",
					"Course Lesson-trivia_athena_evidence",
					"LMS Quiz-trivia_assessment_course",
				],
			]
		],
	},
	{
		"dt": "Property Setter",
		"filters": [
			[
				"name",
				"in",
				[
					"LMS Question-main-title_field",
					"LMS Question-main-show_title_field_in_link",
					"LMS Question-question-in_list_view",
				],
			]
		],
	},
]

after_install = [
	"trivia_sync.patches.v0_6.seed_course_methodologies.execute",
	"trivia_sync.whitelabel.ensure_whitelabel_on_migrate",
	"trivia_sync.integrations.ai_enricher.ensure_codex_cli_after_migrate",
]

after_migrate = [
	"trivia_sync.patches.v0_6.migrate_to_lms_native.ensure_lms_native_clean",
	"trivia_sync.whitelabel.ensure_whitelabel_on_migrate",
	"trivia_sync.integrations.ai_enricher.ensure_codex_cli_after_migrate",
]

boot_session = "trivia_sync.whitelabel.boot_session"
update_website_context = ["trivia_sync.whitelabel.update_website_context"]
after_request = ["trivia_sync.whitelabel.after_request"]

override_whitelisted_methods = {
	"frappe.apps.get_apps": "trivia_sync.whitelabel.get_apps",
	"lms.lms.api.get_branding": "trivia_sync.whitelabel.get_branding",
	"lms.lms.doctype.lms_quiz.lms_quiz.check_answer": "trivia_sync.integrations.assessment_scope.check_answer",
	"lms.lms.doctype.lms_quiz.lms_quiz.get_question_bank": "trivia_sync.integrations.assessment_scope.get_question_bank",
}

permission_query_conditions = {
	"LMS Question": "trivia_sync.integrations.assessment_scope.shared_question_query_condition",
}

has_permission = {
	"LMS Question": "trivia_sync.integrations.assessment_scope.scoped_question_has_permission",
}

scheduler_events = {
	"daily_long": ["trivia_sync.scheduler.run_lms_sync_daily"],
	"hourly_long": [
		"trivia_sync.scheduler.run_qapi_sync_if_enabled",
		"trivia_sync.scheduler.run_lms_sync_if_enabled",
	],
}
doc_events = {
	"LMS Course": {
		"validate": [
			"trivia_sync.integrations.course_identity.validate_course_identity",
			"trivia_sync.integrations.assessment_scope.validate_outline_scope",
			"trivia_sync.integrations.question_engineering.validate_assessment_publication",
		],
		"before_rename": "trivia_sync.integrations.assessment_scope.validate_scope_merge",
	},
	"LMS Question": {
		"before_validate": [
			"trivia_sync.integrations.assessment_scope.validate_question_scope",
			"trivia_sync.integrations.lms_questions.sync_lms_question_title",
		],
		"before_rename": "trivia_sync.integrations.assessment_scope.validate_scope_merge",
		"on_update": [
			"trivia_sync.integrations.lms_questions.sync_deprecated_quiz_marks",
			"trivia_sync.integrations.learning_content.invalidate_stale_materials_for_question",
		],
	},
	"LMS Quiz": {"validate": "trivia_sync.integrations.assessment_scope.validate_quiz_scope"},
	"LMS Quiz Question": {
		"validate": "trivia_sync.integrations.assessment_scope.validate_quiz_question_row",
		"on_trash": "trivia_sync.integrations.assessment_scope.validate_quiz_question_delete",
	},
	"LMS Quiz Submission": {
		"validate": "trivia_sync.integrations.question_engineering.validate_assessment_submission",
	},
	"Course Lesson": {"validate": [
		"trivia_sync.integrations.assessment_scope.validate_lesson_scope",
		"trivia_sync.integrations.question_engineering.validate_assessment_lesson",
	]},
	"Course Chapter": {"validate": "trivia_sync.integrations.assessment_scope.validate_outline_scope"},
	"Chapter Reference": {"validate": "trivia_sync.integrations.assessment_scope.validate_outline_scope"},
	"Lesson Reference": {"validate": "trivia_sync.integrations.assessment_scope.validate_outline_scope"},
	"LMS Batch": {"validate": "trivia_sync.integrations.assessment_scope.validate_batch_scope"},
	"LMS Lesson Assessment": {"validate": "trivia_sync.integrations.assessment_scope.validate_quiz_placement_row"},
	"LMS Assessment": {"validate": "trivia_sync.integrations.assessment_scope.validate_quiz_placement_row"},
	"LMS Batch Timetable": {"validate": "trivia_sync.integrations.assessment_scope.validate_quiz_placement_row"},
	"Trivia Methodology": {"on_update": "trivia_sync.integrations.learning_content.invalidate_stale_materials_for_methodology"},
}
doctype_js = {
	"Trivia Sync Settings": "public/js/trivia_sync_settings.js",
	"LMS Question": "public/js/lms_question.js",
	"LMS Quiz": "public/js/lms_quiz.js",
	"LMS Course": "public/js/lms_course.js",
	"Course Lesson": "public/js/course_lesson.js",
	"Trivia Study Guide Recipe": "public/js/trivia_study_guide_recipe.js",
	"Trivia Contest": "public/js/trivia_contest.js",
	"Trivia Contest Position": "public/js/trivia_contest_position.js",
	"Trivia Knowledge Page": "public/js/trivia_knowledge_page.js",
	"Trivia Sync Run": "public/js/trivia_sync_run.js",
}
doctype_list_js = {
	"LMS Question": "public/js/lms_question_list.js",
	"LMS Quiz": "public/js/lms_quiz_list.js",
	"LMS Course": "public/js/lms_course_list.js",
}
page_js = {"trivia-sync-onboarding": "public/js/trivia_sync_onboarding.js"}
app_include_js = [
	"/assets/trivia_sync/js/lms_whitelabel.js?v=1",
	"/assets/trivia_sync/js/math_renderer.js?v=2",
	"/assets/trivia_sync/js/exam_importer.js",
	"/assets/trivia_sync/js/course_builder.js?v=6",
]
web_include_js = [
	"/assets/trivia_sync/js/lms_whitelabel.js?v=1",
	"/assets/trivia_sync/js/math_renderer.js?v=2",
]
web_include_css = [
	"/assets/trivia_sync/css/lms_whitelabel.css?v=1",
	"/assets/trivia_sync/css/trivia_question.css?v=12",
]
app_include_css = [
	"/assets/trivia_sync/css/lms_whitelabel.css?v=1",
	"/assets/trivia_sync/css/trivia_sync_onboarding.css",
	"/assets/trivia_sync/css/trivia_sync_dashboard.css?v=2",
	"/assets/trivia_sync/css/trivia_question.css?v=12",
]
