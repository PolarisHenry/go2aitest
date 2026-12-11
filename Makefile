.PHONY: test eval demo check-js audit bootstrap help

PYTHON ?= python3

help:
	@echo "go2aitest targets:"
	@echo "  make test       Run Python unit tests (qa_checks)"
	@echo "  make eval       Run mutation-based test design benchmark"
	@echo "  make demo       Validate sample workflow, report, defect, and OPML"
	@echo "  make check-js   Check Node.js syntax for browser-turbo scripts"
	@echo "  make audit      Verify all quality checks end-to-end"
	@echo "  make bootstrap  Run workspace bootstrap check"

test:
	$(PYTHON) -m unittest discover -s tests/qa_checks -p 'test_*.py' -v

eval:
	$(PYTHON) tools/go2aitest.py eval --candidate evals/inventory_sync/baseline-design.json

demo:
	$(PYTHON) tools/go2aitest.py workflow --manifest examples/sample-workflow/workflow.json --stage design --json
	$(PYTHON) tools/go2aitest.py report-lint examples/sample-workflow/sample-report.md
	$(PYTHON) tools/go2aitest.py defect-lint validate-draft --desc-file examples/sample-workflow/sample-defect.md
	$(PYTHON) tools/go2aitest.py opml check examples/sample-workflow/sample-cases.opml

check-js:
	@for f in skills/browser-turbo/src/*.js skills/browser-turbo/bin/*.js skills/browser-turbo/bin/*.cjs; do \
		node --check "$$f" || exit 1; \
	done
	@echo "All browser-turbo JS files passed syntax check."

audit: test eval demo check-js

bootstrap:
	./scripts/bootstrap.sh
