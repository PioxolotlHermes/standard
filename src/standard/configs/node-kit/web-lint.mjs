// HTML/CSS runner of the standard node kit (ADR 0010): `node web-lint.mjs html|css <config.json>` in the repo root,
// repo-relative file names as a JSON list on stdin, one JSON list of {file, rule, line, message} on stdout.
// Only the shipped config counts, like ESLint's noInlineConfig (ADR 0007): no .htmlvalidate.json, .stylelintrc or
// ignore file of the repo is read, stylelint ignores its disable comments and html-validate directives are blanked.
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const [kind, configPath] = process.argv.slice(2);
const config = JSON.parse(readFileSync(configPath, 'utf8'));
const files = JSON.parse(readFileSync(0, 'utf8'));
const kit = dirname(fileURLToPath(import.meta.url));
const out = [];

async function lintHtml() {
	const { HtmlValidate, StaticConfigLoader } = await import('html-validate');
	const validator = new HtmlValidate(new StaticConfigLoader(config));
	for (const file of files) {
		// same length, so lines stay right: an html-validate directive comment becomes a plain one
		const text = readFileSync(file, 'utf8').replace(/(<!--\s*\[?)html-validate-/g, '$1html_validate_');
		const report = await validator.validateString(text, file);
		for (const result of report.results) {
			for (const m of result.messages) {
				out.push({ file, rule: m.ruleId, line: m.line, message: m.message });
			}
		}
	}
}

async function lintCss() {
	const stylelint = (await import('stylelint')).default;
	for (const file of files) {
		// code + codeFilename: no glob expansion of odd file names; a missing ignorePath = no ignore file at all
		const { results } = await stylelint.lint({
			code: readFileSync(file, 'utf8'),
			codeFilename: resolve(file),
			config,
			configBasedir: kit,
			ignorePath: [resolve(kit, '.no-ignore-file')],
			ignoreDisables: true,
		});
		for (const result of results) {
			for (const w of result.warnings) {
				out.push({ file, rule: w.rule, line: w.line, message: w.text });
			}
		}
	}
}

if (kind === 'html') {
	await lintHtml();
} else if (kind === 'css') {
	await lintCss();
} else {
	throw new Error(`unknown kind ${kind}`);
}
process.stdout.write(JSON.stringify(out));
