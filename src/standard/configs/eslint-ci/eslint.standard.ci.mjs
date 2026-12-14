// R3/R4 measurement of JS/TS/Svelte outside every [front] dirs entry (ADR 0007). `standard check` installs this kit
// (npm ci) and runs ESLint on the files it lists, with the repo's effective limits in STANDARD_FUNCTION_LINES and
// STANDARD_COMPLEXITY.
// Measures only: no style or correctness rules, and inline `eslint-disable` comments are ignored (exceptions live in
// standard.toml [[exceptions]], like every other rule).
import tsParser from '@typescript-eslint/parser';
import svelteParser from 'svelte-eslint-parser';

function limit(name) {
	const value = Number(process.env[name]);
	if (!Number.isInteger(value) || value < 1) throw new Error(`${name} must be a positive integer`);
	return value;
}
const PHYSICAL = { skipBlankLines: false, skipComments: false };
// same test globs as the shipped front configs: describe blocks are long by nature
const TESTS = ['**/*.test.*', '**/*.spec.*', 'tests/**', 'e2e*/**'];

export default [
	{ linterOptions: { noInlineConfig: true, reportUnusedDisableDirectives: 'off', reportUnusedInlineConfigs: 'off' } },
	{
		files: ['**/*.js', '**/*.jsx', '**/*.mjs', '**/*.cjs'],
		languageOptions: { ecmaVersion: 'latest', sourceType: 'module', parserOptions: { ecmaFeatures: { jsx: true } } }
	},
	{ files: ['**/*.cjs'], languageOptions: { sourceType: 'commonjs' } },
	{ files: ['**/*.ts', '**/*.tsx', '**/*.mts', '**/*.cts'], languageOptions: { parser: tsParser } },
	{ files: ['**/*.svelte'], languageOptions: { parser: svelteParser, parserOptions: { parser: tsParser } } },
	{
		files: ['**/*'],
		rules: {
			'max-lines-per-function': ['error', { max: limit('STANDARD_FUNCTION_LINES'), ...PHYSICAL }],
			complexity: ['error', limit('STANDARD_COMPLEXITY')]
		}
	},
	{ files: TESTS, rules: { 'max-lines-per-function': 'off' } }
];
