import globals from 'globals';

export default [
  { files: ['**/*.js'], languageOptions: { globals: { ...globals.browser, ...globals.nodeBuiltin } } },
  { files: ['**/*.cjs'], languageOptions: { globals: { ...globals.node, ...globals.browser } } },
  { rules: {
    'no-unused-vars': 'error',
    'no-undef': 'error',
    eqeqeq: ['error', 'always', { null: 'ignore' }],
    complexity: ['error', 12],
  } },
];
