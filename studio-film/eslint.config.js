export default [{ ignores: ['dist/**', 'node_modules/**'] }, {
  files: ['**/*.js'],
  rules: { 'no-unused-vars': 'error', 'no-undef': 'error', 'eqeqeq': 'error' },
  languageOptions: { globals: { document: 'readonly', URL: 'readonly' } }
}];
